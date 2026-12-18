"""P6.2 / P7.2 frozen four-arm runner over the paired clean / transformed cases.

    python -m pipeline.arms freeze [--write]          build the freeze record from the live state (print; --write saves it)
    python -m pipeline.arms check                     compare the live state with experiments/p6.2/freeze.json
    python -m pipeline.arms scan     --run-id ID      scanner + C1 / severity scores per frozen target (no LLM)
    python -m pipeline.arms plan     --run-id ID      candidate pool, arm orderings, execution keys, GPU projection
    python -m pipeline.arms execute  --run-id ID      run every pending (execution key, seed) through pipeline.run
    python -m pipeline.arms records  --run-id ID      raw per-attempt records (records/*.jsonl) from the run outputs
    python -m pipeline.arms replay   --run-id ID      P7.2: two fresh route B replays of every CONFIRMED attempt
    python -m pipeline.arms all      --run-id ID      check, scan, plan, execute, records, replay (resumable)

Arms (guide, evaluation protocol): A scan only (prediction), B scan + C1 (prediction), C scan + execution with
scanner-severity ordering (plus a seeded random-ordering control), D scan + C1 + execution. All arms use the same
candidate pool: the Slither findings of the frozen targets (recipe-declared seed findings are NOT candidates, so
a scanner miss stays a scanner miss). A finding is executable when its category equals its target's property
category (join by source sha256 + category, as in pipeline.run). Execution results are shared between arms: one
execution key = (target, finding); every executable key runs once per frozen seed, and each arm reads the results
of the keys its own ordering selects within its budget. Nothing an arm did not select is counted for it.

Every stage is resumable; a crash or a missing output is recorded as unknown, never as a negative.
The tables are built by scripts/regenerate_tables.py from records/*.jsonl only.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import math
import random
import statistics
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from evidence.canonical import canonical_sha256, write_canonical
from verification.recipe import REPO_ROOT

FREEZE_PATH = REPO_ROOT / "experiments" / "p6.2" / "freeze.json"
FREEZE_DOC = REPO_ROOT / "docs" / "member1" / "p6.2-freeze.md"
FREEZE_SCHEMA = "amasca.p6.2-freeze/v1"
RUNNER_VERSION = "p6.2-arms-v1"
PROMPT_FILES = ("agent/bounded.py", "agent/prompts.py", "agent/providers.py")
STRATA = {"clean": "case", "transformed": "variant"}
GPU_LIMIT_S = 8 * 3600


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _sha_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _rel(p: Path) -> str:
    try:
        return Path(p).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return Path(p).as_posix()


def target_name(t) -> str:
    from pipeline.batch import target_name as tn
    return tn(t)


def base_case(case_id: str) -> str:
    return case_id.split("~")[0].rsplit(".", 1)[0]


def variant_id(case_id: str) -> Optional[str]:
    return case_id.split("~")[1].rsplit(".", 1)[0] if "~" in case_id else None


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    p = Path(path)
    if not p.is_file():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in rows),
                    encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- freeze record ----------
def frozen_targets(targets=None):
    """The frozen target list: every accepted base case and accepted (pinned) variant, both sides."""
    from agent.targets import load_targets
    tg = targets if targets is not None else load_targets(include_variants=True)
    out = [t for t in tg if t.kind in ("case", "variant") and t.reviewed]
    out.sort(key=lambda t: (0 if t.kind == "case" else 1, t.case_id))
    return out


def ollama_digest(model: str, url: str = "http://127.0.0.1:11434") -> Optional[str]:
    import urllib.request
    try:
        with urllib.request.urlopen(url + "/api/tags", timeout=5) as r:
            for m in json.load(r).get("models", []):
                if m.get("name") == model:
                    return m.get("digest")
    except OSError:
        return None
    return None


def live_state(targets=None, model: str = "qwen2.5-coder:14b", digest_fn=ollama_digest) -> Dict[str, Any]:
    from agent.scan import scanner_record
    from triage import model_registry
    from verification.attempt import DEFAULT_ARTIFACTS
    tl = frozen_targets(targets)
    reg = DEFAULT_ARTIFACTS / "models" / "registry.json"
    c1 = model_registry.promoted_c1(reg) if reg.is_file() else None
    c1_file = None
    if c1 is not None:
        pm = c1.get("pipeline_model") or {}
        c1_file = {k: pm.get(k) for k in ("path", "sha256") if k in pm} or None
    try:
        scanner = scanner_record()
    except Exception as exc:  # noqa: BLE001 - recorded
        scanner = {"error": f"{type(exc).__name__}: {exc}"}
    return {
        "lock_sha256": _sha_file(REPO_ROOT / "verification" / "trusted_set.lock.json"),
        "prompt_files": {p: _sha_file(REPO_ROOT / p) for p in PROMPT_FILES},
        "generation_model": {"provider": "ollama", "name": model, "digest": digest_fn(model)},
        "ranker_c1": None if c1 is None else {"registry_model_id": c1["model_id"], "entry_sha256": c1["entry_sha256"],
                                               "pipeline_model": c1_file},
        "scanner": {k: scanner.get(k) for k in ("mode", "image", "image_id", "version") if k in scanner},
        "targets": [{"target": target_name(t), "case_id": t.case_id, "kind": t.kind, "side": t.variant,
                     "base_case": base_case(t.case_id), "variant": variant_id(t.case_id),
                     "family_id": t.family_id, "category": t.category, "property_id": t.property_id,
                     "review_status": t.review_status, "source": _rel(t.source_path), "source_sha256": t.source_id,
                     "recipe": _rel(t.recipe_path), "recipe_sha256": _sha_file(t.recipe_path), "solc": t.solc}
                    for t in tl],
    }


def build_freeze(state: Dict[str, Any]) -> Dict[str, Any]:
    n_faulty = Counter(x["kind"] for x in state["targets"] if x["side"] == "faulty")
    return {
        "schema": FREEZE_SCHEMA, "freeze_id": "p6.2-freeze-v1", "runner": RUNNER_VERSION,
        "frozen_at": _now(),
        "arms": {
            "A": "scan only: a target is predicted positive when Slither reports a finding of the target's property "
                 "category (any impact / confidence); no execution",
            "B": "scan + C1: a target is predicted positive when the C1 ordering selects it within the budget K; "
                 "no execution",
            "C": "scan + execution, scanner-severity ordering (impact*10 + confidence); control: uniform random "
                 "orderings (seeded permutations, expected values)",
            "D": "scan + C1 + execution: same executor, budget and seeds as C, C1 ordering",
        },
        "candidate_pool": "Slither findings of the frozen targets (container Slither, pinned solc); recipe-declared "
                          "seed findings are excluded; executable = finding category equals the target's property "
                          "category (source sha256 + category join); one job per target per arm",
        "strata": {"clean": "base cases (kind case)", "transformed": "pinned paired variants (kind variant)"},
        "budget_k": {s: math.ceil(n_faulty[k] / 2) for s, k in STRATA.items()},
        "budget_k_rule": "primary K per stratum = ceil(faulty targets in the stratum / 2) jobs; yield is also "
                         "reported for every K from 1 to the number of executable targets (shared execution)",
        "per_job_budget": {"max_tries": 3, "time_s": 180.0, "max_tokens": 24000, "max_tokens_per_call": 2048},
        "seeds": [7, 2, 3],
        "random_control": {"permutations": 1000, "seed": 20261218},
        "isolation": "container",
        "labels": "oracle labels per target: faulty side POSITIVE (the reference trigger violates the property under "
                  "the trusted oracle; case AUTO_VALIDATED), patched side NEGATIVE within the case's property scope "
                  "(the reference trigger does not violate); hidden reference triggers are never in the prompt",
        "subset_rule": "projected GPU time = executable keys x seeds x median recorded per-target time of batch "
                       "batch-20261217c (same model, budgets, container mode). If it exceeds 8 h, run the "
                       "pre-registered subset: all frozen targets (all cases with pinned variants), seed 7 only",
        "stage_losses": "per faulty target: confirmed | scanner miss | scan unknown | rank exclusion | generation "
                        "failure (UNCONFIRMED / NO_VIOLATION_ESTABLISHED or POLICY_REJECTED) | verifier failure "
                        "(UNCONFIRMED / EVIDENCE_CONTRADICTION or EVIDENCE_INCOMPLETE) | execution unknown (any other "
                        "null verdict, crash or missing output); in = sum of the columns",
        "metrics": "prediction: TP / FP / FN / TN, precision, recall (target level, Wilson 95 % intervals); execution: "
                   "distinct confirmed faulty targets per budget, recall of known triggerable targets, confirmation "
                   "precision, fresh-replay rate, unknowns, tokens, wall time; clean minus transformed by family",
        "dedup": "one defect per target (base case side or variant side); several findings on one target count once",
        "state": state,
    }


def freeze_hash(freeze: Dict[str, Any]) -> str:
    return canonical_sha256(freeze)


def check_freeze(freeze: Dict[str, Any], state: Dict[str, Any]) -> List[str]:
    frozen = freeze["state"]
    problems = []
    for k in ("lock_sha256", "prompt_files", "ranker_c1", "scanner"):
        if frozen.get(k) != state.get(k):
            problems.append(f"{k} differs from the freeze record: frozen {frozen.get(k)} live {state.get(k)}")
    fm, lm = frozen["generation_model"], state["generation_model"]
    if fm["name"] != lm["name"] or fm["digest"] != lm["digest"]:
        problems.append(f"generation model differs: frozen {fm} live {lm}")
    ft = {x["target"]: x for x in frozen["targets"]}
    lt = {x["target"]: x for x in state["targets"]}
    if set(ft) != set(lt):
        problems.append(f"target list differs: missing {sorted(set(ft) - set(lt))} extra {sorted(set(lt) - set(ft))}")
    for n in sorted(set(ft) & set(lt)):
        for k in ("source_sha256", "recipe_sha256", "review_status", "category"):
            if ft[n].get(k) != lt[n].get(k):
                problems.append(f"{n}: {k} differs from the freeze record")
    return problems


def render_freeze_md(fr: Dict[str, Any]) -> str:
    st = fr["state"]
    L = ["# P6.2 / P7.2 freeze record", "",
         f"Machine-readable record: `experiments/p6.2/freeze.json`, canonical sha256 **`{freeze_hash(fr)}`** "
         f"(`evidence.canonical.canonical_sha256`). Frozen at {fr['frozen_at']} before any matrix run. This file is "
         "rendered from the JSON by `python -m pipeline.arms freeze --write`; `python -m pipeline.arms check` refuses "
         "to run when the live state differs.", "",
         "## Arms", ""] + [f"- **{k}**: {v}" for k, v in fr["arms"].items()] + [
         "", "## Pairing and pool", "",
         f"- Strata: clean = {fr['strata']['clean']}; transformed = {fr['strata']['transformed']}. Each variant is "
         "paired with its base case (same base case id, same side).",
         f"- Candidate pool: {fr['candidate_pool']}.",
         f"- Labels: {fr['labels']}.",
         f"- Dedup: {fr['dedup']}.", "",
         "## Budgets, tries, seeds", "",
         f"- Per job: {json.dumps(fr['per_job_budget'], sort_keys=True)}; isolation {fr['isolation']}.",
         f"- Primary budget K (jobs per arm per stratum): {json.dumps(fr['budget_k'], sort_keys=True)}; rule: {fr['budget_k_rule']}.",
         f"- Seeds: {fr['seeds']}. Random-ordering control: {json.dumps(fr['random_control'], sort_keys=True)}.",
         f"- Subset rule (pre-registered): {fr['subset_rule']}.", "",
         "## Models, prompts, scanner, toolchain lock", "",
         f"- Generation model: {st['generation_model']['provider']} `{st['generation_model']['name']}` digest "
         f"`{st['generation_model']['digest']}`.",
         f"- C1 ranker (registry): `{json.dumps(st['ranker_c1'], sort_keys=True)}`.",
         f"- Scanner: `{json.dumps(st['scanner'], sort_keys=True)}`.",
         f"- Prompt / provider files: " + ", ".join(f"`{k}` `{v}`" for k, v in sorted(st['prompt_files'].items())) + ".",
         f"- Toolchain / trusted-set lock `verification/trusted_set.lock.json` sha256 `{st['lock_sha256']}`.", "",
         "## Measures", "",
         f"- Stage losses: {fr['stage_losses']}.", f"- Metrics: {fr['metrics']}.", "",
         f"## Case and variant list ({len(st['targets'])} targets)", "",
         "| target | kind | side | family | category | review | source sha256 | recipe sha256 |", "|---|---|---|---|---|---|---|---|"]
    L += [f"| {x['target']} | {x['kind']} | {x['side']} | {x['family_id']} | {x['category']} | {x['review_status']} | "
          f"`{x['source_sha256'][:16]}` | `{x['recipe_sha256'][:16]}` |" for x in st["targets"]]
    L += ["", "Full hashes are in the JSON record."]
    return "\n".join(L) + "\n"


def load_freeze(path: Path = FREEZE_PATH) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- scan ----------------------
def scan_target(t, out_dir: Path, stages=None) -> Dict[str, Any]:
    """Slither findings plus C1 and severity scores of one target; never raises (errors are recorded)."""
    from pipeline.stages import RealStages
    out_dir.mkdir(parents=True, exist_ok=True)
    rec: Dict[str, Any] = {"target": target_name(t), "case_id": t.case_id, "started_at": _now()}
    t0 = time.perf_counter()
    try:
        st = stages or RealStages(ranker="c1")
        scan = st.scan(t.source_path, t.solc, out_dir, [])
        rec.update(status=scan["status"], error=scan.get("error"), scanner=scan.get("scanner"))
        shared, internal = scan["shared"], scan["internal"]
        meta = {f["finding_id"]: {"impact": f["scanner"].get("impact") or "",
                                  "confidence": f["scanner"].get("confidence") or "", "solc_version": t.solc}
                for f in internal}
        scores: Dict[str, Dict[str, float]] = {}
        models: Dict[str, Any] = {}
        if shared:
            feats = st.features(shared, meta)
            for name in ("c1", "severity"):
                st.ranker = name
                info, sc = st.rank(shared, meta, feats)
                scores[name] = {k: float(v) for k, v in sc.items()}
                models[name] = {k: info.get(k) for k in ("kind", "model_id") if k in info}
            st.ranker = "c1"
        rec.update(shared=shared, internal=internal, scores=scores, rankers=models)
    except Exception as exc:  # noqa: BLE001 - unknown, never zero findings
        rec.update(status="failed", error=f"{type(exc).__name__}: {str(exc)[:1500]}",
                   traceback=traceback.format_exc()[-2000:], shared=[], internal=[], scores={})
    rec["ms"] = int((time.perf_counter() - t0) * 1000)
    rec["finished_at"] = _now()
    write_canonical(out_dir / "scan.json", rec)
    return rec


def scan_all(run_dir: Path, freeze: Dict[str, Any], targets, stages_factory=None, log=print) -> Dict[str, Any]:
    by_name = {target_name(t): t for t in targets}
    out = {}
    for x in freeze["state"]["targets"]:
        n = x["target"]
        p = run_dir / "scan" / n / "scan.json"
        if p.is_file() and json.loads(p.read_text(encoding="utf-8")).get("status") in ("findings", "zero_findings"):
            out[n] = json.loads(p.read_text(encoding="utf-8"))
            continue
        log(f"[scan] {n}")
        out[n] = scan_target(by_name[n], run_dir / "scan" / n, stages_factory() if stages_factory else None)
        log(f"[scan] {n}: {out[n]['status']} ({len(out[n].get('shared') or [])} findings, {out[n]['ms']} ms)")
    return out


# ---------------------------------------------------------------- plan ----------------------
def pool_rows(freeze: Dict[str, Any], scans: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    for x in freeze["state"]["targets"]:
        s = scans.get(x["target"]) or {}
        for f in s.get("shared") or []:
            rows.append({"target": x["target"], "finding_id": f["finding_id"], "category": f["category"],
                         "rule_id": f["scanner"][0]["rule_id"], "kind": x["kind"], "side": x["side"],
                         "executable": f["category"] == x["category"],
                         "c1": (s.get("scores") or {}).get("c1", {}).get(f["finding_id"]),
                         "severity": (s.get("scores") or {}).get("severity", {}).get(f["finding_id"])})
    return rows


def ordering(rows: List[Dict[str, Any]], key: Optional[str], rng: Optional[random.Random] = None) -> List[Dict[str, Any]]:
    base = sorted(rows, key=lambda r: (r["target"], r["finding_id"]))
    if key is None:
        rng.shuffle(base)
        return base
    return sorted(base, key=lambda r: -(r[key] if r[key] is not None else float("-inf")))


def select(order: List[Dict[str, Any]], k: Optional[int]) -> List[Tuple[str, str]]:
    """Walk the ordering; one job per target (its best-ordered executable finding) until k jobs."""
    taken: Dict[str, str] = {}
    for r in order:
        if not r["executable"] or r["target"] in taken:
            continue
        if k is not None and len(taken) >= k:
            break
        taken[r["target"]] = r["finding_id"]
    return list(taken.items())


def median_target_ms(batch_dir: Path) -> Optional[float]:
    p = Path(batch_dir) / "batch-summary.json"
    if not p.is_file():
        return None
    ms = [e["ms"] for e in json.loads(p.read_text(encoding="utf-8")).get("entries", [])
          if isinstance(e.get("ms"), int) and e.get("status") == "exported"]
    return float(statistics.median(ms)) if ms else None


def make_plan(freeze: Dict[str, Any], scans: Dict[str, Dict[str, Any]], median_ms: Optional[float]) -> Dict[str, Any]:
    rows = pool_rows(freeze, scans)
    keys = sorted({(r["target"], r["finding_id"]) for r in rows if r["executable"]})
    seeds = list(freeze["seeds"])
    proj = None if median_ms is None else len(keys) * len(seeds) * median_ms / 1000.0
    subset = proj is not None and proj > GPU_LIMIT_S
    if subset:
        seeds = seeds[:1]
    return {"runner": RUNNER_VERSION, "freeze_sha256": freeze_hash(freeze), "made_at": _now(),
            "pool": rows, "execution_keys": [{"target": a, "finding_id": b} for a, b in keys],
            "seeds": seeds, "matrix": "subset (pre-registered: all targets, seed 7)" if subset else "full",
            "projection": {"keys": len(keys), "seeds_frozen": len(freeze["seeds"]), "median_target_ms": median_ms,
                           "median_source": "batch-20261217c batch-summary.json entries (exported)",
                           "projected_gpu_s_full": proj, "limit_s": GPU_LIMIT_S,
                           "projected_gpu_s_run": None if median_ms is None else len(keys) * len(seeds) * median_ms / 1000.0}}


def projection_table(plan: Dict[str, Any]) -> str:
    p = plan["projection"]
    pool = plan["pool"]
    lines = ["| stratum | targets with findings | findings | executable findings | executable targets |",
             "|---|---|---|---|---|"]
    for s, k in STRATA.items():
        rs = [r for r in pool if r["kind"] == k]
        ex = [r for r in rs if r["executable"]]
        lines.append(f"| {s} | {len({r['target'] for r in rs})} | {len(rs)} | {len(ex)} | {len({r['target'] for r in ex})} |")
    med = "n/a" if p["median_target_ms"] is None else f"{p['median_target_ms'] / 1000:.1f} s"

    def h(sec):
        return "n/a" if sec is None else f"{sec / 3600:.2f} h"
    lines += ["", "| execution keys | seeds (frozen) | median per target | projected (full) | limit | matrix | projected (run) |",
              "|---|---|---|---|---|---|---|",
              f"| {p['keys']} | {p['seeds_frozen']} | {med} | {h(p['projected_gpu_s_full'])} | {h(p['limit_s'])} | "
              f"{plan['matrix']} | {h(p['projected_gpu_s_run'])} |"]
    return "\n".join(lines)


# ---------------------------------------------------------------- execute -------------------
class FixedStages:
    """pipeline.run stages for one execution key: the recorded scan restricted to the one selected finding,
    a fixed one-finding ranking; everything after selection (agent, verifier, evidence, export) is the real one."""

    def __init__(self, scan_rec: Dict[str, Any], finding_id: str, real=None):
        from pipeline.stages import RealStages
        self.real = real or RealStages(ranker="c1")
        self.scan_rec = scan_rec
        self.fid = finding_id

    def scan(self, contract, solc, run_dir, seed_targets):
        shared = [f for f in self.scan_rec["shared"] if f["finding_id"] == self.fid]
        internal = [f for f in self.scan_rec["internal"] if f["finding_id"] == self.fid]
        return {"status": "findings", "error": None, "scanner": self.scan_rec.get("scanner"), "solc": solc,
                "internal": internal, "shared": shared}

    def features(self, shared, meta):
        return self.real.features(shared, meta)

    def rank(self, shared, meta, feats):
        return ({"kind": "p6.2-arm-selection", "model_id": "p6.2:arm-selection (scores recorded in plan.json)",
                 "note": "selected by the frozen arm orderings (pipeline.arms plan); this run executes one key"},
                {f["finding_id"]: 1.0 for f in shared})

    def __getattr__(self, name):   # warmup, run_job, untested, evidence, export: the real stages
        return getattr(self.real, name)


def exec_name(target: str, finding_id: str, seed: int) -> str:
    return f"{target}__{finding_id}__s{seed}"


def execute_all(run_dir: Path, freeze: Dict[str, Any], plan: Dict[str, Any], targets, *, provider_factory,
                run_fn=None, stages_factory=None, limit: Optional[int] = None, log=print) -> Dict[str, Any]:
    from pipeline.batch import has_export, _move_aside
    if run_fn is None:
        from pipeline.run import run as run_fn   # noqa: N806
    by_name = {target_name(t): t for t in targets}
    exec_dir = run_dir / "exec"
    exec_dir.mkdir(parents=True, exist_ok=True)
    jobs = [{"name": exec_name(k["target"], k["finding_id"], s), "target": k["target"], "finding_id": k["finding_id"],
             "seed": s} for s in plan["seeds"] for k in plan["execution_keys"]]
    write_canonical(run_dir / "jobs.json", {"freeze_sha256": plan["freeze_sha256"], "jobs": jobs})
    prog_path = run_dir / "progress.json"
    prog = json.loads(prog_path.read_text(encoding="utf-8")) if prog_path.is_file() else {"entries": {}}
    budget = {k: freeze["per_job_budget"][k] for k in ("max_tries", "time_s", "max_tokens", "max_tokens_per_call")}
    ran = 0
    providers: Dict[int, Any] = {}

    def save(**kw):
        prog.update(kw, updated_at=_now(), total=len(jobs),
                    done=sum(1 for j in jobs if prog["entries"].get(j["name"], {}).get("status") in ("exported", "no_export", "crashed")))
        write_canonical(prog_path, prog)

    for j in jobs:
        d = exec_dir / j["name"]
        if has_export(d):
            prog["entries"].setdefault(j["name"], {"status": "exported"})
            continue
        if limit is not None and ran >= limit:
            break
        e = {"status": "running", "started_at": _now()}
        if d.exists():
            e["moved_aside"] = _move_aside(d).name
        prog["entries"][j["name"]] = e
        save(current=j["name"])
        scan_rec = json.loads((run_dir / "scan" / j["target"] / "scan.json").read_text(encoding="utf-8"))
        log(f"[exec] {j['name']} ...")
        t0 = time.perf_counter()
        ran += 1
        try:
            if j["seed"] not in providers:
                providers[j["seed"]] = provider_factory(j["seed"])
            stages = FixedStages(scan_rec, j["finding_id"], stages_factory() if stages_factory else None)
            run_fn(by_name[j["target"]].source_path, run_id=j["name"], top_k=1, provider=providers[j["seed"]],
                   stages=stages, artifacts_root=exec_dir, budget=budget, targets=targets, generate=False)
            e["status"] = "exported" if has_export(d) else "no_export"
        except Exception as exc:  # noqa: BLE001 - unknown, never a negative
            e.update(status="crashed", error=f"{type(exc).__name__}: {str(exc)[:1500]}")
        e["ms"] = int((time.perf_counter() - t0) * 1000)
        e["finished_at"] = _now()
        save(current=None)
        log(f"[exec] {j['name']}: {e['status']} ({e['ms']} ms)")
    save(current=None)
    return prog


# ---------------------------------------------------------------- records -------------------
GEN_FAIL = {"NO_VIOLATION_ESTABLISHED"}
VER_FAIL = {"EVIDENCE_CONTRADICTION", "EVIDENCE_INCOMPLETE"}


def exec_class(outcome: Optional[Dict[str, Any]]) -> str:
    if not outcome:
        return "exec_unknown"
    v, rc = outcome.get("verdict"), outcome.get("reason_code")
    if v == "CONFIRMED":
        return "confirmed"
    if v == "UNCONFIRMED" and rc in GEN_FAIL:
        return "generation_failure"
    if v == "UNCONFIRMED" and rc in VER_FAIL:
        return "verifier_failure"
    if v is None and rc == "POLICY_REJECTED":
        return "generation_failure"
    return "exec_unknown"


def build_records(run_dir: Path, freeze: Dict[str, Any], plan: Dict[str, Any]) -> Dict[str, int]:
    """records/targets.jsonl, records/pool.jsonl, records/attempts.jsonl: the raw inputs of every table."""
    rec_dir = run_dir / "records"
    trows = []
    for x in freeze["state"]["targets"]:
        p = run_dir / "scan" / x["target"] / "scan.json"
        s = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"status": "missing"}
        trows.append({**{k: x[k] for k in ("target", "case_id", "kind", "side", "base_case", "variant", "family_id",
                                            "category", "source_sha256")},
                      "scan_status": s.get("status"), "findings": len(s.get("shared") or []),
                      "executable_findings": sum(1 for f in s.get("shared") or [] if f["category"] == x["category"])})
    arows = []
    for j in json.loads((run_dir / "jobs.json").read_text(encoding="utf-8"))["jobs"]:
        d = run_dir / "exec" / j["name"]
        row = {**j, "status": "missing", "verdict": None, "reason_code": None, "execution_status": None,
               "attempt_id": None, "attempt_ids": [], "result_path": None, "tries": None, "tokens": None,
               "wall_time_ms": None, "verifier_ms": None}
        sp = d / "pipeline" / "summary.json"
        if sp.is_file():
            summ = json.loads(sp.read_text(encoding="utf-8"))
            jr = [r for r in summ.get("rows", []) if r.get("decision") == "job" and r.get("finding_id") == j["finding_id"]]
            if jr:
                o = jr[0].get("outcome") or {}
                res = jr[0].get("resources") or {}
                row.update(status="exported" if (d / "export" / "attempts.jsonl").is_file() else "no_export",
                           verdict=o.get("verdict"), reason_code=o.get("reason_code"),
                           execution_status=o.get("execution_status"), attempt_id=o.get("attempt_id"),
                           attempt_ids=o.get("attempt_ids") or [], result_path=o.get("result_path"),
                           tries=res.get("tries"), wall_time_ms=res.get("wall_time_ms"),
                           verifier_ms=res.get("verifier_ms"),
                           tokens=(res.get("prompt_tokens") or 0) + (res.get("completion_tokens") or 0))
        row["class"] = exec_class(row if row["status"] != "missing" else None)
        arows.append(row)
    write_jsonl(rec_dir / "targets.jsonl", trows)
    write_jsonl(rec_dir / "pool.jsonl", plan["pool"])
    write_jsonl(rec_dir / "attempts.jsonl", arows)
    write_canonical(rec_dir / "meta.json", {"freeze_sha256": plan["freeze_sha256"], "seeds": plan["seeds"],
                                            "matrix": plan["matrix"], "budget_k": freeze["budget_k"],
                                            "random_control": freeze["random_control"], "runner": RUNNER_VERSION})
    return {"targets": len(trows), "pool": len(plan["pool"]), "attempts": len(arows)}


# ---------------------------------------------------------------- P7.2 fresh replay ----------
def fresh_replay(run_dir: Path, replays: int = 2, replay_fn=None, log=print) -> List[Dict[str, Any]]:
    """Two fresh route B replays of every CONFIRMED attempt; digests compared with each other and with the
    attempt's recorded replays. A mismatch is reported, never dropped."""
    from verification.proposal import load_proposal
    from verification.recipe import load_recipe
    if replay_fn is None:
        from verification.replay import run_once as replay_fn   # noqa: N806
    out_path = run_dir / "records" / "fresh_replay.jsonl"
    done = {r["attempt_id"]: r for r in read_jsonl(out_path)}
    rows = []
    for a in read_jsonl(run_dir / "records" / "attempts.jsonl"):
        if a["verdict"] != "CONFIRMED":
            continue
        if a["attempt_id"] in done and done[a["attempt_id"]].get("status") == "replayed":
            rows.append(done[a["attempt_id"]])
            continue
        adir = REPO_ROOT / Path(a["result_path"]).parent
        man = json.loads((adir / "manifest.json").read_text(encoding="utf-8"))
        rc = json.loads((adir / "replay_comparison.json").read_text(encoding="utf-8"))
        row = {"name": a["name"], "attempt_id": a["attempt_id"], "recorded_digests": rc.get("observation_digests"),
               "fresh_digests": [], "fresh_violated": [], "status": "failed"}
        try:
            parts = str(man.get("replay_command") or "").split()
            recipe_rel = parts[parts.index("--recipe") + 1] if "--recipe" in parts else None
            recipe = load_recipe(REPO_ROOT / recipe_rel) if recipe_rel else None
            if recipe is None:
                from agent.targets import load_targets
                t = next(t for t in load_targets(include_variants=True) if target_name(t) == a["target"])
                recipe = load_recipe(t.recipe_path)
            prop = load_proposal(next((adir / "inputs" / "proposal").glob("*.json")))
            fdir = run_dir / "fresh-replay" / a["name"]
            if fdir.exists():
                from pipeline.batch import _move_aside
                _move_aside(fdir)
            for n in range(1, replays + 1):
                r = replay_fn(recipe, prop, fdir / f"run-{n}", n)
                row["fresh_digests"].append(r["observation_digest"])
                row["fresh_violated"].append(r["violated"])
            rec = set(row["recorded_digests"] or [])
            row["fresh_match_each_other"] = len(set(row["fresh_digests"])) == 1
            row["fresh_match_recorded"] = set(row["fresh_digests"]) == rec and len(rec) == 1
            row["status"] = "replayed"
        except Exception as exc:  # noqa: BLE001 - reported, never dropped
            row["error"] = f"{type(exc).__name__}: {str(exc)[:1500]}"
        row["matched"] = bool(row.get("fresh_match_each_other") and row.get("fresh_match_recorded")
                              and all(row["fresh_violated"]))
        log(f"[replay] {a['name']}: {row['status']} matched={row['matched']}")
        rows.append(row)
        write_jsonl(out_path, rows + [r for k, r in done.items() if k not in {x['attempt_id'] for x in rows}])
    write_jsonl(out_path, rows)
    return rows


# ---------------------------------------------------------------- CLI -----------------------
def _run_dir(run_id: str, root: Optional[Path]) -> Path:
    from verification.attempt import DEFAULT_ARTIFACTS
    return Path(root or DEFAULT_ARTIFACTS) / run_id


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m pipeline.arms", description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["freeze", "check", "scan", "plan", "execute", "records", "replay", "all"])
    ap.add_argument("--run-id")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--artifacts-root", type=Path, default=None)
    ap.add_argument("--median-from", type=Path, default=None,
                    help="batch dir for the per-target median (default artifacts/batch-20261217c)")
    ap.add_argument("--yes", action="store_true", help="execute without waiting after the projection")
    a = ap.parse_args(argv)
    from agent.targets import load_targets
    targets = load_targets(include_variants=True)
    if a.cmd == "freeze":
        fr = build_freeze(live_state(targets))
        print(json.dumps({"freeze_sha256": freeze_hash(fr), "targets": len(fr["state"]["targets"]),
                          "budget_k": fr["budget_k"], "model": fr["state"]["generation_model"]}, indent=2))
        if a.write:
            write_canonical(FREEZE_PATH, fr)
            FREEZE_DOC.write_text(render_freeze_md(fr), encoding="utf-8", newline="\n")
            print(f"written {_rel(FREEZE_PATH)} and {_rel(FREEZE_DOC)}")
        return 0
    freeze = load_freeze()
    problems = check_freeze(freeze, live_state(targets))
    if a.cmd == "check" or problems:
        print(json.dumps({"freeze_sha256": freeze_hash(freeze), "problems": problems}, indent=2))
        if problems:
            print("REFUSED: the live state differs from the freeze record")
            return 2
        if a.cmd == "check":
            return 0
    if not a.run_id:
        ap.error("--run-id is required")
    run_dir = _run_dir(a.run_id, a.artifacts_root)
    run_dir.mkdir(parents=True, exist_ok=True)
    marker = run_dir / "freeze.sha256"
    if marker.is_file() and marker.read_text().strip() != freeze_hash(freeze):
        print("REFUSED: this run id was started under another freeze record")
        return 2
    marker.write_text(freeze_hash(freeze) + "\n", encoding="utf-8")
    if a.cmd in ("scan", "all"):
        scan_all(run_dir, freeze, targets)
    if a.cmd in ("plan", "all", "execute") and not (run_dir / "plan.json").is_file():
        scans = {x["target"]: json.loads((run_dir / "scan" / x["target"] / "scan.json").read_text(encoding="utf-8"))
                 for x in freeze["state"]["targets"] if (run_dir / "scan" / x["target"] / "scan.json").is_file()}
        missing = [x["target"] for x in freeze["state"]["targets"] if x["target"] not in scans]
        if missing:
            print(f"scan missing for {missing}; run `scan` first")
            return 1
        from verification.attempt import DEFAULT_ARTIFACTS
        med = median_target_ms(a.median_from or DEFAULT_ARTIFACTS / "batch-20261217c")
        plan = make_plan(freeze, scans, med)
        write_canonical(run_dir / "plan.json", plan)
        (run_dir / "projection.md").write_text(projection_table(plan) + "\n", encoding="utf-8", newline="\n")
    plan = json.loads((run_dir / "plan.json").read_text(encoding="utf-8")) if (run_dir / "plan.json").is_file() else None
    if a.cmd == "plan":
        print(projection_table(plan))
        return 0
    if a.cmd in ("execute", "all"):
        print(projection_table(plan))
        from agent.providers import make_provider
        model = freeze["state"]["generation_model"]["name"]
        execute_all(run_dir, freeze, plan, targets, provider_factory=lambda s: make_provider("ollama", model, seed=s),
                    limit=a.limit)
    if a.cmd in ("records", "all", "execute"):
        if (run_dir / "jobs.json").is_file():
            print(json.dumps(build_records(run_dir, freeze, plan)))
    if a.cmd in ("replay", "all"):
        rows = fresh_replay(run_dir)
        print(json.dumps({"confirmed": len(rows), "matched": sum(1 for r in rows if r["matched"])}))
    (run_dir / ("DONE" if a.cmd == "all" else f"{a.cmd}.done")).write_text(_now() + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
