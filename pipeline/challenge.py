"""P6.3 challenge stratum runner: call depth and transaction count, varied separately (one defect family).

    python -m pipeline.challenge --run-id ID [--seeds 7,2,3] [--dry-run] [--limit N] [--records-only]

Design (pre-registered): docs/member1/p6.3-challenge.md. Targets: every case recipe (faulty and patched side)
whose case.json carries a `challenge` block with stratum p6.3 (depth, tx_count). For each target and seed, one
pipeline.run on the target source with the recipe-declared seed finding only (the scanner is not the question
here), top_k 1, no recipe generation, the frozen P6.2 per-job budget (max_tries 3, time_s 180, max_tokens 24000,
max_tokens_per_call 2048) and provider ollama qwen2.5-coder:14b with the seed.

Outputs (artifacts/<run_id>/): jobs.json, progress.json, exec/<job>/ (one pipeline.run each), records/attempts.jsonl
and records/meta.json. Resumable: a job with an export is skipped; an incomplete job directory is moved aside
(<job>.incomplete-N), never deleted.

The challenge cases are UNREVIEWED, so no attempt can be CONFIRMED. The success measure is "violation replayed":
the strongest try's evidence manifest is valid (attempt_result.json) and every fresh route B replay violated the
property (replay_comparison.json, at least 2 replays). Its verdict stays UNCONFIRMED (pending review).
A timeout, crash, missing output or null verdict (other than POLICY_REJECTED) is `unknown`, never a negative.
Tables: scripts/tables_extra.py p63_tables (via scripts/regenerate_tables.py --p63 RUN_ID).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from evidence.canonical import write_canonical
from verification.recipe import REPO_ROOT

RUNNER_VERSION = "p6.3-challenge-v1"
STRATUM = "p6.3"
SEEDS = (7, 2, 3)
MODEL = "qwen2.5-coder:14b"
BUDGET = {"max_tries": 3, "time_s": 180.0, "max_tokens": 24000, "max_tokens_per_call": 2048}
MEDIAN_TARGET_S = 89.7
MEDIAN_SOURCE = "median per-target wall time of batch-20261217c (exported entries; same model, budgets, container mode)"
REQUIRED_REPLAYS = 2
CLASSES = ("violation_replayed", "not_replayed", "unknown")


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _rel(p: Path) -> str:
    try:
        return Path(p).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return Path(p).as_posix()


# ---------------------------------------------------------------- targets and jobs ---------
def challenge_cells(cases_dir: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """base case id -> {depth, tx_count} for every case with a p6.3 challenge block."""
    from verification.cases import CASES, load_case
    out = {}
    for cj in sorted(Path(cases_dir or CASES).glob("*/case.json")):
        ch = load_case(cj.parent).get("challenge") or {}
        if ch.get("stratum") == STRATUM:
            out[cj.parent.name] = {"depth": int(ch["depth"]), "tx_count": int(ch["tx_count"])}
    return out


def challenge_targets(targets=None, cells: Optional[Dict[str, Dict[str, Any]]] = None) -> List[Any]:
    """The challenge case targets (both sides), ordered by (depth, tx count, case, side)."""
    from agent.targets import load_targets
    cells = challenge_cells() if cells is None else cells
    tg = targets if targets is not None else load_targets()
    out = [t for t in tg if t.kind == "case" and t.case_id.split(".")[0] in cells]
    out.sort(key=lambda t: (cells[t.case_id.split(".")[0]]["depth"], cells[t.case_id.split(".")[0]]["tx_count"],
                            t.case_id))
    return out


def job_name(case_id: str, seed: int) -> str:
    return f"{case_id}__s{seed}"


def plan_jobs(targets, cells: Dict[str, Dict[str, Any]], seeds) -> List[Dict[str, Any]]:
    jobs = []
    for s in seeds:
        for t in targets:
            base = t.case_id.split(".")[0]
            jobs.append({"name": job_name(t.case_id, s), "target": t.case_id, "base_case": base, "side": t.variant,
                         "depth": cells[base]["depth"], "tx_count": cells[base]["tx_count"], "seed": int(s),
                         "finding_id": t.seed_finding_id, "source": _rel(t.source_path),
                         "source_sha256": t.source_id, "review_status": t.review_status})
    return jobs


def projection(n_jobs: int, n_targets: int, n_seeds: int, median_s: float = MEDIAN_TARGET_S) -> Dict[str, Any]:
    return {"targets": n_targets, "seeds": n_seeds, "jobs": n_jobs, "median_target_s": median_s,
            "median_source": MEDIAN_SOURCE, "projected_gpu_s": round(n_jobs * median_s, 1),
            "projected_gpu_h": round(n_jobs * median_s / 3600.0, 2)}


# ---------------------------------------------------------------- stages -------------------
class SeedStages:
    """pipeline.run stages for one challenge job: the scan returns only the recipe-declared seed finding of the
    job's target (no scanner run), a fixed one-finding ranking; agent, verifier, evidence and export are real."""

    def __init__(self, finding_id: str, real=None):
        self.fid = finding_id
        self._real = real

    @property
    def real(self):
        if self._real is None:
            from pipeline.stages import RealStages
            self._real = RealStages(ranker="severity")
        return self._real

    @property
    def ranker(self):
        return "severity"

    def scan(self, contract, solc, run_dir, seed_targets):
        from agent import records
        from agent.scan import build_id
        from pipeline.stages import records_source_id, shared_finding
        src_id = records_source_id(contract)
        shared, internal = [], []
        for t in seed_targets:
            if t.seed_finding_id != self.fid:
                continue
            shared.append(shared_finding(source_id=src_id, build=build_id(src_id, t.solc), path=_rel(contract),
                                         function=None, lines=[], category=t.category,
                                         scanner_name=f"{t.kind}-seed", scanner_version="1",
                                         rule_id=f"recipe-declared:{t.category}", raw_ref=_rel(t.recipe_path),
                                         finding_id=t.seed_finding_id))
            internal.append(records.finding(
                finding_id=t.seed_finding_id, source_id=src_id, build_id=build_id(src_id, t.solc),
                location={"path": _rel(contract), "contract": t.contract, "function": None, "lines": []},
                category=t.category,
                scanner={"name": f"{t.kind}-seed", "version": "1", "check": None, "impact": None,
                         "confidence": None, "recipe_case_id": t.case_id}))
        if not shared:
            raise ValueError(f"seed finding {self.fid} has no approved target on this source")
        return {"status": "findings", "error": None, "scanner": {"name": "recipe-declared seed (p6.3, no scanner)"},
                "solc": solc, "internal": internal, "shared": shared}

    def features(self, shared, meta):
        return {f["finding_id"]: {} for f in shared}

    def rank(self, shared, meta, feats):
        return ({"kind": "p6.3-seed", "model_id": "p6.3:recipe-declared-seed (no ranking)",
                 "note": "challenge stratum: one seed finding per run, nothing to rank"},
                {f["finding_id"]: 1.0 for f in shared})

    def __getattr__(self, name):   # warmup, run_job, untested, evidence, export: the real stages
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self.real, name)


# ---------------------------------------------------------------- execute ------------------
def execute_all(run_dir: Path, jobs: List[Dict[str, Any]], targets, *, provider_factory: Callable[[int], Any],
                run_fn=None, stages_factory: Optional[Callable[[str], Any]] = None, limit: Optional[int] = None,
                log=print) -> Dict[str, Any]:
    from pipeline.batch import _move_aside, has_export
    if run_fn is None:
        from pipeline.run import run as run_fn   # noqa: N806
    by_id = {t.case_id: t for t in targets}
    exec_dir = run_dir / "exec"
    exec_dir.mkdir(parents=True, exist_ok=True)
    write_canonical(run_dir / "jobs.json", {"runner": RUNNER_VERSION, "budget": BUDGET, "model": MODEL, "jobs": jobs})
    prog_path = run_dir / "progress.json"
    prog = json.loads(prog_path.read_text(encoding="utf-8")) if prog_path.is_file() else {"entries": {}}
    ran = 0
    providers: Dict[int, Any] = {}

    def save(**kw):
        prog.update(kw, updated_at=_now(), total=len(jobs),
                    done=sum(1 for j in jobs if prog["entries"].get(j["name"], {}).get("status")
                             in ("exported", "no_export", "crashed")))
        write_canonical(prog_path, prog)

    for j in jobs:
        d = exec_dir / j["name"]
        if has_export(d):
            prog["entries"].setdefault(j["name"], {"status": "exported"})
            continue
        if limit is not None and ran >= limit:
            break
        e: Dict[str, Any] = {"status": "running", "started_at": _now()}
        if d.exists():
            e["moved_aside"] = _move_aside(d).name
        prog["entries"][j["name"]] = e
        save(current=j["name"])
        log(f"[p6.3] {j['name']} ...")
        t0 = time.perf_counter()
        ran += 1
        try:
            if j["seed"] not in providers:
                providers[j["seed"]] = provider_factory(j["seed"])
            stages = stages_factory(j["finding_id"]) if stages_factory else SeedStages(j["finding_id"])
            run_fn(by_id[j["target"]].source_path, run_id=j["name"], top_k=1, provider=providers[j["seed"]],
                   stages=stages, artifacts_root=exec_dir, budget=dict(BUDGET), targets=targets, generate=False)
            e["status"] = "exported" if has_export(d) else "no_export"
        except Exception as exc:  # noqa: BLE001 - unknown, never a negative
            e.update(status="crashed", error=f"{type(exc).__name__}: {str(exc)[:1500]}")
        e["ms"] = int((time.perf_counter() - t0) * 1000)
        e["finished_at"] = _now()
        save(current=None)
        log(f"[p6.3] {j['name']}: {e['status']} ({e['ms']} ms)")
    save(current=None)
    return prog


# ---------------------------------------------------------------- records ------------------
def _read(p: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def replay_violated(attempt_dir: Path) -> Optional[bool]:
    """True: valid evidence manifest and every fresh route B replay (>= 2) violated. False: the files are there
    and say otherwise. None: the files are missing or unreadable (unknown)."""
    res, cmp_ = _read(attempt_dir / "attempt_result.json"), _read(attempt_dir / "replay_comparison.json")
    if res is None or cmp_ is None:
        return None
    ref = res.get("evidence_manifest_ref") or {}
    viol = cmp_.get("violated")
    if not isinstance(viol, list):
        return None
    return bool(ref.get("valid") is True and len(viol) >= REQUIRED_REPLAYS and all(v is True for v in viol))


def row_class(row: Dict[str, Any]) -> str:
    """violation_replayed | not_replayed | unknown. Unknown is its own class, never a negative."""
    if row.get("replay_violated") is True:
        return "violation_replayed"
    if row.get("status") not in ("exported", "no_export"):
        return "unknown"
    v, rc, flag = row.get("verdict"), row.get("reason_code"), row.get("replay_violated")
    if v is None:
        return "not_replayed" if rc == "POLICY_REJECTED" else "unknown"
    if v == "UNCONFIRMED" and rc == "NO_VIOLATION_ESTABLISHED":
        return "not_replayed"
    if v == "UNCONFIRMED" and flag is False:
        return "not_replayed"      # evidence present, but not every fresh replay violated (or manifest invalid)
    return "unknown"               # evidence files missing, or a verdict the evidence does not back


def build_records(run_dir: Path) -> Dict[str, int]:
    """records/attempts.jsonl (one row per job) and records/meta.json, from the run outputs only."""
    from pipeline.arms import write_jsonl
    jobs = json.loads((run_dir / "jobs.json").read_text(encoding="utf-8"))["jobs"]
    prog = (_read(run_dir / "progress.json") or {}).get("entries", {})
    rows = []
    for j in jobs:
        d = run_dir / "exec" / j["name"]
        row = {**{k: j[k] for k in ("name", "target", "base_case", "side", "depth", "tx_count", "seed", "finding_id")},
               "status": "missing", "verdict": None, "reason_code": None, "execution_status": None,
               "attempt_id": None, "tries": None, "tokens": None, "wall_ms": None, "replay_violated": None}
        if prog.get(j["name"], {}).get("status") == "crashed":
            row["status"] = "crashed"
        summ = _read(d / "pipeline" / "summary.json")
        jr = [r for r in (summ or {}).get("rows", []) if r.get("decision") == "job" and r.get("finding_id") == j["finding_id"]]
        if jr:
            o = jr[0].get("outcome") or {}
            res = jr[0].get("resources") or {}
            row.update(status="exported" if (d / "export" / "attempts.jsonl").is_file() else "no_export",
                       verdict=o.get("verdict"), reason_code=o.get("reason_code"),
                       execution_status=o.get("execution_status"), attempt_id=o.get("attempt_id"),
                       tries=res.get("tries"), wall_ms=res.get("wall_time_ms"),
                       tokens=(res.get("prompt_tokens") or 0) + (res.get("completion_tokens") or 0))
            if o.get("attempt_id"):
                row["replay_violated"] = replay_violated(d / "verification" / o["attempt_id"])
        row["class"] = row_class(row)
        rows.append(row)
    rows.sort(key=lambda r: (r["depth"], r["tx_count"], r["target"], r["seed"]))
    write_jsonl(run_dir / "records" / "attempts.jsonl", rows)
    seeds = sorted({j["seed"] for j in jobs})
    write_canonical(run_dir / "records" / "meta.json",
                    {"runner": RUNNER_VERSION, "stratum": STRATUM, "seeds": seeds, "budget": BUDGET, "model": MODEL,
                     "targets": sorted({j["target"] for j in jobs}),
                     "success_measure": "violation replayed (strongest try: valid evidence manifest and every fresh "
                                        "route B replay violated); verdict stays UNCONFIRMED, pending review",
                     "design": "docs/member1/p6.3-challenge.md"})
    return {"attempts": len(rows), **{c: sum(1 for r in rows if r["class"] == c) for c in CLASSES}}


# ---------------------------------------------------------------- CLI ----------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m pipeline.challenge", description=__doc__.splitlines()[0])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--seeds", default=",".join(str(s) for s in SEEDS))
    ap.add_argument("--dry-run", action="store_true", help="list the jobs and the GPU projection; run nothing")
    ap.add_argument("--records-only", action="store_true", help="rebuild records/ from the existing outputs")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--artifacts-root", type=Path, default=None)
    a = ap.parse_args(argv)
    seeds = [int(s) for s in a.seeds.split(",") if s.strip()]
    from agent.targets import load_targets
    from verification.attempt import DEFAULT_ARTIFACTS
    cells = challenge_cells()
    targets = load_targets()
    ctargets = challenge_targets(targets, cells)
    jobs = plan_jobs(ctargets, cells, seeds)
    proj = projection(len(jobs), len(ctargets), len(seeds))
    if a.dry_run:
        for j in jobs:
            print(f"{j['name']:28s} depth={j['depth']} tx={j['tx_count']} side={j['side']:8s} seed={j['seed']} "
                  f"review={j['review_status']}")
        print(json.dumps(proj, indent=2))
        return 0
    if not jobs:
        print("no p6.3 challenge targets found")
        return 1
    run_dir = Path(a.artifacts_root or DEFAULT_ARTIFACTS) / a.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    if not a.records_only:
        print(json.dumps(proj, indent=2))
        from agent.providers import make_provider
        execute_all(run_dir, jobs, targets, provider_factory=lambda s: make_provider("ollama", MODEL, seed=s),
                    limit=a.limit)
    if (run_dir / "jobs.json").is_file():
        print(json.dumps(build_records(run_dir)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
