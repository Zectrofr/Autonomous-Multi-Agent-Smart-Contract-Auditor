"""P5.1 selection: choose which scanned corpus contracts get a generated recipe.

Candidates are the scanned contracts of the TRAIN and VALIDATION splits (from the corpus scan results plus the
split assignment in each result row) that carry a reentrancy or access-control finding the generator can target.
The TEST split is excluded entirely (no test-family leakage into training). Each candidate is ranked by the
promoted C1 model (triage.model_registry promoted C1); a contract's score is the best C1 score over its eligible
findings, and which finding produced it is recorded.

Detector / SWC -> property-family map (explicit; verification.generate.category_for):
  reentrancy       : reentrancy-eth, reentrancy-no-eth, reentrancy-benign, reentrancy-events,
                     reentrancy-unlimited-gas, reentrancy-balance ; SWC-107
  access-control   : arbitrary-send[-eth], suicidal, unprotected-upgrade, protected-vars, tx-origin,
                     controlled-delegatecall ; SWC-105 / SWC-106 / SWC-112 / SWC-115
Anything else is not a candidate.

Budget BUDGET (default 150): the top TOP_FRACTION (80 %) by rank are taken (stratum "rank", selection
probability 1.0); a further EXPLORE_FRACTION (20 %) are drawn uniformly at random, seeded, from the remaining
candidates (stratum "exploration", probability k/N over that remainder). If there are fewer candidates than the
budget, all are taken and the summary says so. Every candidate is logged (selection.jsonl): rank, score, the
best finding, selected, stratum, selection_probability, policy_version, seed and model_id. The summary also
records the candidate count by split and, when a generator dry run is requested, the generator skip reasons
counted per reason.

    python -m pipeline.select_generated --run-id ID [--budget 150] [--seed 7]
        [--results C:/MajorProject/corpus/scan/results.jsonl] [--models-root DIR]
        [--dry-run-generate N] [--dry-run-minutes 30] [--artifacts-root DIR]
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from verification.generate import category_for
from verification.recipe import REPO_ROOT

POLICY_VERSION = "generated-selection-v1"
BUDGET = 150
TOP_FRACTION = 0.8
EXPLORE_FRACTION = 0.2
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
        self.note = ("C1 scored from the corpus Finding record (rule_id, category, solc, line span); detector "
                     "impact / confidence are not in results.jsonl, so they are encoded absent (-1), a documented "
                     "approximation used only for ranking")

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
    """Scanned candidates in the given splits with at least one eligible finding."""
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
                   "compiler": rec.get("compiler"), "findings_count": rec.get("findings_count") or 0,
                   "eligible": elig}


def collect_and_score(results_path: Path, scorer: C1Scorer, splits=TRAIN_SPLITS,
                      log=lambda *_: None) -> List[Dict[str, Any]]:
    candidates = []
    n = 0
    for c in iter_candidates(results_path, splits):
        findings = [f for f, _ in c["eligible"]]
        cats = [cat for _, cat in c["eligible"]]
        scores = scorer.score_rows(findings, c["compiler"], c["findings_count"])
        best = max(range(len(scores)), key=lambda i: scores[i]) if scores else 0
        candidates.append({
            "source_id": c["source_id"], "split": c["split"], "family_id": c["family_id"],
            "compiler": c["compiler"], "category": cats[best], "score": scores[best] if scores else 0.0,
            "best_finding_id": findings[best]["finding_id"], "n_eligible": len(findings)})
        n += 1
        if n % 5000 == 0:
            log(f"  scored {n} candidates ...")
    return candidates


# ------------------------------------------------------------------ budget / strata
def select(candidates: List[Dict[str, Any]], budget: int = BUDGET, top_fraction: float = TOP_FRACTION,
           seed: int = DEFAULT_SEED, model_id: str = "") -> Dict[str, Any]:
    ordered = sorted(candidates, key=lambda c: (-c["score"], c["source_id"]))
    for i, c in enumerate(ordered, start=1):
        c["rank"] = i
    n = len(ordered)
    took_all = n <= budget
    n_rank = min(int(round(budget * top_fraction)), n) if not took_all else n
    rank_picks = ordered[:n_rank]
    rest = ordered[n_rank:]
    n_explore = 0 if took_all else min(budget - n_rank, len(rest))
    rng = random.Random(seed)
    explore_idx = set(rng.sample(range(len(rest)), n_explore)) if n_explore else set()
    rows = []
    for c in rank_picks:
        rows.append({**c, "selected": True, "stratum": "rank", "selection_probability": 1.0})
    for i, c in enumerate(rest):
        if i in explore_idx:
            rows.append({**c, "selected": True, "stratum": "exploration",
                         "selection_probability": (n_explore / len(rest)) if rest else 0.0})
        else:
            rows.append({**c, "selected": False, "stratum": "not_selected", "selection_probability": 0.0})
    for r in rows:
        r.update(policy_version=POLICY_VERSION, seed=seed, model_id=model_id)
    rows.sort(key=lambda r: r["rank"])
    selected = [r for r in rows if r["selected"]]
    summary = {
        "policy_version": POLICY_VERSION, "budget": budget, "top_fraction": top_fraction,
        "explore_fraction": round(1 - top_fraction, 4), "seed": seed, "model_id": model_id,
        "candidates": n, "took_all": took_all, "selected": len(selected),
        "rank_picks": len(rank_picks), "exploration_picks": n_explore,
        "by_split": dict(sorted(Counter(c["split"] for c in candidates).items())),
        "selected_by_split": dict(sorted(Counter(r["split"] for r in selected).items())),
        "selected_by_category": dict(sorted(Counter(r["category"] for r in selected).items())),
        "note": ("fewer candidates than the budget: all taken" if took_all
                 else f"top {n_rank} by rank + {n_explore} uniform-random exploration (seed {seed})"),
    }
    return {"rows": rows, "summary": summary}


def write_snapshot(run_id: str, result: Dict[str, Any], scorer_note: str, results_path: Path,
                   artifacts_root: Path, dry_run: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    out = Path(artifacts_root) / run_id / "selection"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "selection.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for r in result["rows"]:
            fh.write(json.dumps(r, sort_keys=True) + "\n")
    summary = {"schema": "amasca.generated-selection/v1", "run_id": run_id, "written_at": _now(),
               "results_path": str(results_path), "scorer_note": scorer_note,
               **result["summary"]}
    if dry_run is not None:
        summary["generator_dry_run"] = dry_run
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


# ------------------------------------------------------------------ generator dry run
def dry_run_generate(selected_rows: List[Dict[str, Any]], results_path: Path, *, limit: int,
                     minutes: float, out_root: Optional[Path] = None, log=lambda *_: None) -> Dict[str, Any]:
    """Attempt generation over the selected candidates (up to `limit`, capped at `minutes`), recording the
    machine-readable skip reason per candidate. No agent runs; the generator compiles + legitimate-checks only."""
    from verification import generate as G
    from data.p4_corpus import read_text
    # map source_id -> record (findings + raw path) for the selected ids, in one streaming pass
    want = {r["source_id"]: r for r in selected_rows[:limit]}
    records: Dict[str, Dict[str, Any]] = {}
    with open(results_path, encoding="utf-8") as fh:
        for line in fh:
            for sid in list(want):
                if sid in line:
                    rec = json.loads(line)
                    if rec.get("source_id") in want:
                        records[rec["source_id"]] = rec
                    break
    # the raw source text per source_id from the corpus index
    import gzip
    index = {}
    with open(CORPUS / "index.jsonl", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith('{"source_id": "'):
                sid = line[15:35].split('"', 1)[0]
                if sid in want:
                    index[sid] = json.loads(line)
    out_root = out_root or (G.GENERATED_DIR / "dryrun")
    reasons: Counter = Counter()
    attempted = 0
    generated = 0
    deadline = time.monotonic() + minutes * 60
    for sid, row in want.items():
        if time.monotonic() > deadline:
            break
        rec = records.get(sid)
        idx = index.get(sid)
        if rec is None or idx is None:
            reasons["SOURCE_NOT_FOUND"] += 1
            attempted += 1
            continue
        try:
            text = read_text(CORPUS, idx["raw_paths"][0])
        except Exception as exc:  # noqa: BLE001
            reasons["SOURCE_READ_ERROR"] += 1
            attempted += 1
            continue
        elig = eligible_findings(rec)
        finding = next((f for f, c in elig if c == row["category"]), elig[0][0] if elig else None)
        loc = (finding or {}).get("location") or {}
        fn = (loc.get("function") or "").split("(")[0].split(".")[-1]
        contract = (loc.get("function") or "").split(".")[0] if "." in (loc.get("function") or "") else None
        attempted += 1
        if not fn or not contract:
            reasons["FLAGGED_FUNCTION_NOT_FOUND"] += 1
            continue
        try:
            G.generate(text, row["category"], fn, contract, source_id=sid, split=row["split"],
                       finding_ids=[finding["finding_id"]], scan_compiler=rec.get("compiler"),
                       pragma=idx.get("pragma"), out_root=out_root)
            generated += 1
            reasons["GENERATED"] += 1
        except G.GeneratorSkip as exc:
            reasons[exc.code] += 1
        except Exception as exc:  # noqa: BLE001
            reasons["GENERATOR_ERROR"] += 1
    return {"attempted": attempted, "generated": generated, "limit": limit, "minutes_cap": minutes,
            "skip_reasons": dict(sorted(reasons.items())), "out_root": str(out_root)}


def run(run_id: str, *, results_path: Path = SCAN_RESULTS, models_root: Path = MAIN_MODELS,
        budget: int = BUDGET, seed: int = DEFAULT_SEED, artifacts_root: Optional[Path] = None,
        dry_run_generate_n: int = 0, dry_run_minutes: float = 30.0, log=print) -> Dict[str, Any]:
    from verification.attempt import DEFAULT_ARTIFACTS
    artifacts_root = artifacts_root or DEFAULT_ARTIFACTS
    scorer = C1Scorer(models_root / "registry.json")
    log(f"scoring candidates from {results_path} with {scorer.model_id} (registry entry {scorer.registry_seq})")
    candidates = collect_and_score(results_path, scorer, log=log)
    log(f"{len(candidates)} candidates; selecting budget {budget}, seed {seed}")
    result = select(candidates, budget=budget, seed=seed, model_id=scorer.model_id)
    dry = None
    if dry_run_generate_n:
        log(f"generator dry run over up to {dry_run_generate_n} selected candidates (cap {dry_run_minutes} min)")
        dry = dry_run_generate([r for r in result["rows"] if r["selected"]], results_path,
                               limit=dry_run_generate_n, minutes=dry_run_minutes, log=log)
    return write_snapshot(run_id, result, scorer.note, results_path, artifacts_root, dry)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m pipeline.select_generated", description=__doc__.splitlines()[0])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--results", type=Path, default=SCAN_RESULTS)
    ap.add_argument("--models-root", type=Path, default=MAIN_MODELS)
    ap.add_argument("--budget", type=int, default=BUDGET)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--artifacts-root", type=Path, default=None)
    ap.add_argument("--dry-run-generate", type=int, default=0, help="attempt generation over N selected candidates")
    ap.add_argument("--dry-run-minutes", type=float, default=30.0)
    a = ap.parse_args(argv)
    summary = run(a.run_id, results_path=a.results, models_root=a.models_root, budget=a.budget, seed=a.seed,
                  artifacts_root=a.artifacts_root, dry_run_generate_n=a.dry_run_generate,
                  dry_run_minutes=a.dry_run_minutes)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
