"""P5.1 selection: choose which scanned corpus contracts get a generated recipe.

Three stages (policy generated-selection-v2):

(a) STATIC FILLABILITY over every candidate. Candidates are the scanned TRAIN and VALIDATION contracts (the TEST
    split is excluded entirely) with at least one reentrancy / access-control finding. For each candidate the
    build copy the scan compiled (corpus text + recorded preprocessing, sha-checked against the scan record's
    build_sha256) is checked by verification.generate.static_check: source-parsed ABI, the generator's own slot
    inference, constructor defaults and the control patch - no compiler, no chain. The scan compiler must also be
    an official solc release (pinnable through verification.solc_fetch). Result: the fillable set F, with skip
    counts per reason. If the stage cannot finish within the time cap it stops deterministically (all validation
    first, then train in a seeded order) and records how many were checked.
(b) RANKING of F only, by the promoted C1 model. A contract's score is the best C1 score over its FILLABLE eligible
    findings; which finding is recorded. Budget BUDGET (150): top TOP_FRACTION (80 % = 120) by rank (stratum
    "rank", probability 1.0) + the remaining 30 uniformly at random, seeded, from F minus the rank picks (stratum
    "exploration", probability exactly 30 / (|F| - 120)). Fewer than the budget in F: all taken, said so.
(c) FULL GENERATION of the selected targets (verification.generate.generate: compile with the scan's own pinned
    compiler and EVM target, control patch, anvil legitimate check on original and control). A selected target
    that fails here is recorded as skipped with its reason and KEEPS its logged selection (no silent replacement).
    Replacements are only drawn when explicitly requested (--replacements K), as a separate "replacement"
    stratum: uniform, seeded (seed+1), from F minus everything already selected, probability K / |remaining|.

Detector / SWC -> property-family map (explicit; verification.generate.category_for):
  reentrancy       : reentrancy-eth, reentrancy-no-eth, reentrancy-benign, reentrancy-events,
                     reentrancy-unlimited-gas, reentrancy-balance ; SWC-107
  access-control   : arbitrary-send[-eth], suicidal, unprotected-upgrade, protected-vars, tx-origin,
                     controlled-delegatecall ; SWC-105 / SWC-106 / SWC-112 / SWC-115

Outputs under artifacts/<run_id>/selection/: static.jsonl (stage a, one row per candidate), selection.jsonl
(stage b+c, one row per F member: rank, score, best finding, selected, stratum, selection_probability,
policy_version, seed, model_id, and for selected rows the stage-c outcome), summary.json.

    python -m pipeline.select_generated --run-id ID [--budget 150] [--seed 7] [--static-minutes 60]
        [--generate] [--replacements K] [--artifacts-root DIR] [--workers N]
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import random
import sys
import time
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from verification.generate import category_for
from verification.recipe import REPO_ROOT

POLICY_VERSION = "generated-selection-v2"
BUDGET = 150
TOP_FRACTION = 0.8
DEFAULT_SEED = 7
CORPUS = Path("C:/MajorProject/corpus")
SCAN_RESULTS = CORPUS / "scan" / "results.jsonl"
MAIN_MODELS = Path("C:/MajorProject/AMASCA/artifacts/models")
TRAIN_SPLITS = ("train", "validation")


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ C1 scorer
class C1Scorer:
    """The promoted C1 model, loaded from the registry, scoring corpus Finding records."""

    note = ("C1 scored from the corpus Finding record (rule_id, category, solc, line span); detector impact / "
            "confidence are not in results.jsonl, so they are encoded absent (-1), a documented approximation "
            "used only for ranking")

    def __init__(self, registry: Path):
        from triage import model_registry
        from triage.features import FindingEncoder
        from xgboost import XGBClassifier
        entry = model_registry.promoted_c1(registry)
        if entry is None:
            raise RuntimeError(f"no promoted C1 model in {registry}")
        manifest = json.loads(Path(entry["manifest"]).read_text(encoding="utf-8"))
        pm = manifest["pipeline_model"]
        enc = FindingEncoder(pm["encoder"]["min_count"], pm["encoder"]["max_vocab"])
        enc.rules, enc.categories = list(pm["encoder"]["rules"]), list(pm["encoder"]["categories"])
        self.enc = enc
        self.model = XGBClassifier()
        self.model.load_model(pm["path"])
        self.model_id = entry["model_id"]
        self.registry_seq = entry["seq"]

    def score_rows(self, findings: List[Dict[str, Any]], solc: Optional[str], n_findings: int) -> List[float]:
        import numpy as np
        stats = {"sources": 1, "findings": n_findings}
        rows = [self.enc.transform(f, {"impact": None, "confidence": None, "solc_version": solc,
                                       "source_lines": None, "function_visibility": None}, stats)
                for f in findings]
        if not rows:
            return []
        return [float(p) for p in self.model.predict_proba(np.array(rows, dtype=float))[:, 1]]


# ------------------------------------------------------------------ candidates
def eligible_findings(record: Dict[str, Any]) -> List[Tuple[Dict[str, Any], str]]:
    """(finding, category) pairs for the reentrancy / access-control findings of a scan record."""
    out = []
    for f in record.get("findings", []):
        cat = None
        for sc in f.get("scanner", []):
            cat = category_for(sc.get("rule_id"), f.get("category"))
            if cat:
                break
        if cat:
            out.append((f, cat))
    return out


def iter_candidates(results_path: Path, splits=TRAIN_SPLITS) -> Iterable[Dict[str, Any]]:
    """Scanned candidates in the given splits with at least one eligible finding (only the fields used later)."""
    with open(results_path, encoding="utf-8") as fh:
        for line in fh:
            if '"scanned"' not in line:
                continue
            rec = json.loads(line)
            if rec.get("status") != "scanned" or rec.get("split") not in splits:
                continue
            elig = eligible_findings(rec)
            if not elig:
                continue
            yield {"source_id": rec["source_id"], "split": rec["split"], "family_id": rec.get("family_id"),
                   "compiler": rec.get("compiler"), "evm": (rec.get("compile") or {}).get("evm"),
                   "preprocessing": rec.get("preprocessing"), "import_status": rec.get("import_status"),
                   "build_sha256": rec.get("build_sha256"), "findings_count": rec.get("findings_count") or 0,
                   "eligible": [{"finding": f, "category": c} for f, c in elig]}


def _qualified(finding: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    q = ((finding.get("location") or {}).get("function") or "")
    if "." not in q:
        return None, None
    contract, rest = q.split(".", 1)
    return contract, rest.split("(")[0]


# ------------------------------------------------------------------ stage (a): static fillability
_ZIPS: Dict[str, zipfile.ZipFile] = {}


def _read_raw(corpus: Path, raw_path: str) -> str:
    if "!" in raw_path:
        z, member = raw_path.split("!", 1)
        zf = _ZIPS.get(z)
        if zf is None:
            zf = _ZIPS[z] = zipfile.ZipFile(corpus / "raw" / z)
        return zf.read(member).decode("utf-8", "replace")
    from data.p4_corpus import read_text
    return read_text(corpus, raw_path)


def build_copy(corpus: Path, cand: Dict[str, Any], raw_path: str) -> str:
    """The exact text the scan compiled: corpus text + recorded preprocessing, sha-checked."""
    from data.p4_corpus import sha256_text
    from data.p4_libs import preprocess_map
    from verification.generate import GeneratorSkip
    text = _read_raw(corpus, raw_path)
    build, _ = preprocess_map(text, cand.get("preprocessing"))
    if cand.get("build_sha256") and sha256_text(build) != cand["build_sha256"]:
        raise GeneratorSkip("SOURCE_MISMATCH", "build copy sha256 differs from the scan record")
    return build


def static_one(cand: Dict[str, Any], raw_path: Optional[str], corpus: Path,
               official: Optional[set]) -> Dict[str, Any]:
    """Stage (a) for one candidate: the fillable eligible findings, or the skip reason."""
    from verification.generate import GeneratorSkip, static_check
    row = {"source_id": cand["source_id"], "split": cand["split"], "compiler": cand["compiler"],
           "fillable": False, "reason": None, "fillable_findings": [], "finding_reasons": {}}
    try:
        if raw_path is None:
            raise GeneratorSkip("SOURCE_NOT_IN_INDEX", "no corpus index row")
        if cand.get("import_status") == "resolvable":
            raise GeneratorSkip("IMPORTS_NEED_LIBRARIES", "scan built it with library imports (multi-file)")
        if official is not None and cand.get("compiler") not in official:
            raise GeneratorSkip("SOLC_NOT_OFFICIAL", f"{cand.get('compiler')} not in the official solc lists")
        text = build_copy(corpus, cand, raw_path)
    except GeneratorSkip as exc:
        row["reason"] = exc.code
        return row
    except Exception as exc:  # noqa: BLE001 - recorded, never a negative
        row["reason"] = "SOURCE_READ_ERROR"
        row["detail"] = f"{type(exc).__name__}: {str(exc)[:160]}"
        return row
    seen = set()
    for i, e in enumerate(cand["eligible"]):
        contract, fn = _qualified(e["finding"])
        key = (contract, fn, e["category"])
        if key in seen:
            continue
        seen.add(key)
        if not contract or not fn:
            row["finding_reasons"][str(i)] = "FLAGGED_FUNCTION_NOT_FOUND"
            continue
        try:
            static_check(text, e["category"], fn, contract)
            row["fillable_findings"].append(i)
        except GeneratorSkip as exc:
            row["finding_reasons"][str(i)] = exc.code
        except Exception as exc:  # noqa: BLE001
            row["finding_reasons"][str(i)] = "STATIC_PARSE_FAILED"
    if row["fillable_findings"]:
        row["fillable"] = True
    else:
        # the candidate's reason is the reason of its first eligible finding (deterministic)
        row["reason"] = next(iter(row["finding_reasons"].values()), "NO_ELIGIBLE_FINDING")
    return row


def _static_chunk(args) -> List[Dict[str, Any]]:
    chunk, corpus, official = args
    return [static_one(c, rp, Path(corpus), official) for c, rp in chunk]


def official_versions() -> Optional[set]:
    """Versions present in both official solc lists (host + linux); None when the lists cannot be fetched."""
    try:
        from verification.solc_fetch import HOST_PLATFORM, _builds
        return set(_builds("linux-amd64")) & set(_builds(HOST_PLATFORM))
    except Exception:  # noqa: BLE001 - offline: the check is skipped and that is recorded
        return None


def static_stage(cands: List[Dict[str, Any]], corpus: Path, *, minutes: float, seed: int, workers: int,
                 log=print) -> Dict[str, Any]:
    """Run stage (a) over all candidates; deterministic order (validation first, then train seeded)."""
    raw = {}
    want = {c["source_id"] for c in cands}
    with open(corpus / "index.jsonl", encoding="utf-8") as fh:
        for line in fh:
            sid = line[15:35].split('"', 1)[0] if line.startswith('{"source_id": "') else None
            if sid in want:
                raw[sid] = json.loads(line)["raw_paths"][0]
    val = [c for c in cands if c["split"] == "validation"]
    tr = [c for c in cands if c["split"] != "validation"]
    random.Random(seed).shuffle(tr)
    order = sorted(val, key=lambda c: c["source_id"]) + tr
    official = official_versions()
    t0 = time.monotonic()
    deadline = t0 + minutes * 60
    rows: List[Dict[str, Any]] = []
    chunk = 250
    items = [(c, raw.get(c["source_id"])) for c in order]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        pending = []
        i = 0
        while i < len(items) or pending:
            while i < len(items) and len(pending) < workers * 2 and time.monotonic() < deadline:
                pending.append(ex.submit(_static_chunk, (items[i:i + chunk], str(corpus), official)))
                i += chunk
            if not pending:
                break
            rows.extend(pending.pop(0).result())
            if len(rows) % 5000 < chunk:
                log(f"  static: {len(rows)}/{len(items)} checked, {sum(r['fillable'] for r in rows)} fillable "
                    f"({time.monotonic() - t0:.0f} s)")
    elapsed = time.monotonic() - t0
    checked = {r["source_id"] for r in rows}
    capped = len(checked) < len(items)
    return {"rows": rows, "elapsed_s": round(elapsed, 1), "checked": len(rows), "candidates": len(items),
            "capped": capped, "minutes_cap": minutes, "official_list_checked": official is not None,
            "order": "validation (by source_id) then train (shuffled, seed %d)" % seed}


# ------------------------------------------------------------------ stage (b): ranking + budget
def select(candidates: List[Dict[str, Any]], budget: int = BUDGET, top_fraction: float = TOP_FRACTION,
           seed: int = DEFAULT_SEED, model_id: str = "") -> Dict[str, Any]:
    ordered = sorted(candidates, key=lambda c: (-c["score"], c["source_id"]))
    for i, c in enumerate(ordered, start=1):
        c["rank"] = i
    n = len(ordered)
    took_all = n <= budget
    n_rank = n if took_all else min(int(round(budget * top_fraction)), n)
    rank_picks = ordered[:n_rank]
    rest = ordered[n_rank:]
    n_explore = 0 if took_all else min(budget - n_rank, len(rest))
    explore_idx = set(random.Random(seed).sample(range(len(rest)), n_explore)) if n_explore else set()
    p_explore = (n_explore / len(rest)) if rest else 0.0
    rows = []
    for c in rank_picks:
        rows.append({**c, "selected": True, "stratum": "rank", "selection_probability": 1.0})
    for i, c in enumerate(rest):
        if i in explore_idx:
            rows.append({**c, "selected": True, "stratum": "exploration", "selection_probability": p_explore})
        else:
            rows.append({**c, "selected": False, "stratum": "not_selected", "selection_probability": 0.0})
    for r in rows:
        r.update(policy_version=POLICY_VERSION, seed=seed, model_id=model_id)
    rows.sort(key=lambda r: r["rank"])
    selected = [r for r in rows if r["selected"]]
    summary = {
        "policy_version": POLICY_VERSION, "budget": budget, "top_fraction": top_fraction, "seed": seed,
        "model_id": model_id, "fillable": n, "took_all": took_all, "selected": len(selected),
        "rank_picks": len(rank_picks), "exploration_picks": n_explore,
        "exploration_probability": p_explore,
        "exploration_probability_formula": f"{n_explore}/({n}-{n_rank})" if not took_all else None,
        "selected_by_split": dict(sorted(Counter(r["split"] for r in selected).items())),
        "selected_by_category": dict(sorted(Counter(r["category"] for r in selected).items())),
        "note": ("fewer fillable candidates than the budget: all taken" if took_all
                 else f"top {n_rank} by rank + {n_explore} uniform-random exploration (seed {seed})"),
    }
    return {"rows": rows, "summary": summary}


def draw_replacements(rows: List[Dict[str, Any]], k: int, seed: int) -> Dict[str, Any]:
    """Separate replacement stratum: uniform, seeded, from F minus everything already selected."""
    pool = [r for r in rows if not r["selected"]]
    k = min(k, len(pool))
    p = (k / len(pool)) if pool else 0.0
    picks = random.Random(seed).sample(range(len(pool)), k) if k else []
    for i in picks:
        pool[i].update(selected=True, stratum="replacement", selection_probability=p, replacement_seed=seed)
    return {"replacements": k, "replacement_probability": p, "replacement_seed": seed,
            "replacement_formula": f"{k}/{len(pool)}"}


# ------------------------------------------------------------------ stage (c): full generation
def full_one(row: Dict[str, Any], cand: Dict[str, Any], raw_path: str, corpus: Path, out_root: Path) -> Dict[str, Any]:
    from verification import generate as G
    e = cand["eligible"][row["best_eligible_index"]]
    contract, fn = _qualified(e["finding"])
    out = {"stage_c": None, "stage_c_detail": None}
    try:
        text = build_copy(corpus, cand, raw_path)
        fids = sorted({x["finding"]["finding_id"] for x in cand["eligible"] if x["category"] == e["category"]})
        res = G.generate(text, e["category"], fn, contract, source_id=cand["source_id"], split=cand["split"],
                         finding_ids=fids, scan_compiler=cand["compiler"], evm_version=cand.get("evm"),
                         corpus_family_id=cand.get("family_id"), out_root=out_root)
        out.update(stage_c="GENERATED", gen_id=res.gen_id, changed_lines=res.changed_lines,
                   recipe=str(res.recipe_path))
    except G.GeneratorSkip as exc:
        out.update(stage_c=exc.code, stage_c_detail=exc.detail[:300])
        if exc.code == "COMPILE_FAILED":
            out["compile_failure_kind"] = G.compile_failure_kind(exc.detail)
    except Exception as exc:  # noqa: BLE001 - recorded, never a negative
        out.update(stage_c="GENERATOR_ERROR", stage_c_detail=f"{type(exc).__name__}: {str(exc)[:300]}")
    return out


def run(run_id: str, *, results_path: Path = SCAN_RESULTS, corpus: Path = CORPUS, models_root: Path = MAIN_MODELS,
        budget: int = BUDGET, seed: int = DEFAULT_SEED, artifacts_root: Optional[Path] = None,
        static_minutes: float = 60.0, workers: int = 6, do_generate: bool = False, replacements: int = 0,
        gen_out: Optional[Path] = None, log=print) -> Dict[str, Any]:
    from verification.attempt import DEFAULT_ARTIFACTS
    from verification.generate import GENERATED_DIR
    out = Path(artifacts_root or DEFAULT_ARTIFACTS) / run_id / "selection"
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    cands = list(iter_candidates(results_path))
    by_id = {c["source_id"]: c for c in cands}
    log(f"{len(cands)} candidates (scanned train+validation with an eligible finding), {time.monotonic() - t0:.0f} s")

    st = static_stage(cands, corpus, minutes=static_minutes, seed=seed, workers=workers, log=log)
    with (out / "static.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for r in st["rows"]:
            fh.write(json.dumps(r, sort_keys=True) + "\n")
    static_reasons = Counter(r["reason"] for r in st["rows"] if not r["fillable"])
    F = [r for r in st["rows"] if r["fillable"]]
    log(f"stage a: {st['checked']}/{st['candidates']} checked in {st['elapsed_s']} s; |F| = {len(F)}")

    scorer = C1Scorer(models_root / "registry.json")
    scored = []
    for r in F:
        c = by_id[r["source_id"]]
        fs = [c["eligible"][i]["finding"] for i in r["fillable_findings"]]
        sc = scorer.score_rows(fs, c["compiler"], c["findings_count"])
        b = max(range(len(sc)), key=lambda i: sc[i])
        bi = r["fillable_findings"][b]
        scored.append({"source_id": c["source_id"], "split": c["split"], "family_id": c["family_id"],
                       "compiler": c["compiler"], "category": c["eligible"][bi]["category"], "score": sc[b],
                       "best_finding_id": c["eligible"][bi]["finding"]["finding_id"],
                       "best_eligible_index": bi, "n_fillable_findings": len(fs)})
    sel = select(scored, budget=budget, seed=seed, model_id=scorer.model_id)
    summary: Dict[str, Any] = {
        "schema": "amasca.generated-selection/v2", "run_id": run_id, "written_at": _now(),
        "results_path": str(results_path), "scorer_note": C1Scorer.note,
        "candidates": len(cands),
        "candidates_by_split": dict(sorted(Counter(c["split"] for c in cands).items())),
        "stage_a": {k: st[k] for k in ("checked", "candidates", "elapsed_s", "capped", "minutes_cap",
                                       "official_list_checked", "order")},
        "stage_a_fillable": len(F),
        "stage_a_fillable_by_split": dict(sorted(Counter(r["split"] for r in F).items())),
        "stage_a_skip_reasons": dict(sorted(static_reasons.items())),
        "selected_compilers": dict(sorted(Counter(r["compiler"] for r in sel["rows"] if r["selected"]).items())),
        **sel["summary"],
    }

    if do_generate:
        from data.p4_corpus import load_index  # noqa: F401 - only for the raw path lookup below
        raw = {}
        want = {r["source_id"] for r in sel["rows"] if r["selected"]}
        with open(corpus / "index.jsonl", encoding="utf-8") as fh:
            for line in fh:
                sid = line[15:35].split('"', 1)[0] if line.startswith('{"source_id": "') else None
                if sid in want:
                    raw[sid] = json.loads(line)["raw_paths"][0]
        gen_root = gen_out or GENERATED_DIR
        t1 = time.monotonic()

        progress = out / "stage_c.progress.jsonl"     # resumable: a killed run keeps its finished rows
        done = {}
        if progress.is_file():
            for ln in progress.read_text(encoding="utf-8").splitlines():
                if ln.strip():
                    d = json.loads(ln)
                    done[d["source_id"]] = d["result"]

        def _gen(rows):
            for r in rows:
                if r["source_id"] in done:
                    r.update(done[r["source_id"]])
                    continue
                res = full_one(r, by_id[r["source_id"]], raw.get(r["source_id"]), corpus, gen_root)
                r.update(res)
                with progress.open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps({"source_id": r["source_id"], "result": res}, sort_keys=True) + "\n")
                log(f"  stage c {r['rank']:>6} {r['source_id']} {r['stage_c']}")
        _gen([r for r in sel["rows"] if r["selected"]])
        stage_c = Counter(r["stage_c"] for r in sel["rows"] if r["selected"])
        summary["stage_c"] = {"attempted": sum(stage_c.values()), "generated_and_legitimate": stage_c.get("GENERATED", 0),
                              "outcomes": dict(sorted(stage_c.items())),
                              "compile_failure_kinds": dict(sorted(Counter(
                                  r.get("compile_failure_kind") for r in sel["rows"]
                                  if r.get("stage_c") == "COMPILE_FAILED").items())),
                              "elapsed_s": round(time.monotonic() - t1, 1), "out_root": str(gen_root)}
        if replacements:
            rep = draw_replacements(sel["rows"], replacements, seed + 1)
            want = {r["source_id"] for r in sel["rows"] if r.get("stratum") == "replacement"}
            with open(corpus / "index.jsonl", encoding="utf-8") as fh:
                for line in fh:
                    sid = line[15:35].split('"', 1)[0] if line.startswith('{"source_id": "') else None
                    if sid in want:
                        raw[sid] = json.loads(line)["raw_paths"][0]
            _gen([r for r in sel["rows"] if r.get("stratum") == "replacement"])
            rc = Counter(r["stage_c"] for r in sel["rows"] if r.get("stratum") == "replacement")
            summary["replacement"] = {**rep, "outcomes": dict(sorted(rc.items())),
                                      "generated_and_legitimate": rc.get("GENERATED", 0)}

    with (out / "selection.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for r in sel["rows"]:
            fh.write(json.dumps(r, sort_keys=True) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m pipeline.select_generated", description=__doc__.splitlines()[0])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--results", type=Path, default=SCAN_RESULTS)
    ap.add_argument("--corpus", type=Path, default=CORPUS)
    ap.add_argument("--models-root", type=Path, default=MAIN_MODELS)
    ap.add_argument("--budget", type=int, default=BUDGET)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--artifacts-root", type=Path, default=None)
    ap.add_argument("--static-minutes", type=float, default=60.0)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--generate", action="store_true", help="stage c: full generation of the selected targets")
    ap.add_argument("--replacements", type=int, default=0)
    ap.add_argument("--gen-out", type=Path, default=None)
    a = ap.parse_args(argv)
    summary = run(a.run_id, results_path=a.results, corpus=a.corpus, models_root=a.models_root, budget=a.budget,
                  seed=a.seed, artifacts_root=a.artifacts_root, static_minutes=a.static_minutes,
                  workers=a.workers, do_generate=a.generate, replacements=a.replacements, gen_out=a.gen_out)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
