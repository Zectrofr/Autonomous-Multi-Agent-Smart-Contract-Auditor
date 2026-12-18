"""P5.3: bounded single attempt vs bounded trace-guided revision on the same tasks and the same total budget.

    python -m pipeline.revision --run-id ID [--dry-run] [--limit N] [--arms single,revision] [--seeds 7,2,3]

Pre-registration: docs/member1/p5.3-revision.md (written before the run). Tasks: the faulty targets of the frozen
P6.2 list (experiments/p6.2/freeze.json; the freeze check must pass), each with its recipe-declared seed finding
(the scanner and the ranker are not the question here). Arms, same per-task cap (180 s, 24,000 tokens, 2,048
tokens per call), same model, prompts and seeds:

  single    max_tries 1: one proposal, judged by the independent verifier
  revision  max_tries 3: after a try that does not confirm, the next prompt carries the verifier's feedback line
            for that try (agent.bounded); the job stops at the first confirmed try

Every run goes through pipeline.run (one job, generate off), so evidence, export and registry are the normal ones.
Resumable: a run with an export is skipped; an incomplete one is moved aside (never deleted). records/attempts.jsonl
holds one row per (arm, target, seed) with the job outcome, tries, rejected tries (POLICY_REJECTED), tokens and
wall time; a crash or missing output is "unknown", never a negative. Tables: scripts/regenerate_tables.py --p53 ID.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence.canonical import write_canonical
from pipeline.arms import (FREEZE_PATH, FixedStages, _now, _rel, check_freeze, exec_class, freeze_hash, read_jsonl,
                           live_state, load_freeze, median_target_ms, target_name, write_jsonl)

RUNNER_VERSION = "p5.3-revision-v1"
ARMS = {"single": 1, "revision": 3}


def seed_scan(t) -> Dict[str, Any]:
    """The recipe-declared seed finding of one target, in the scan-record form FixedStages reads."""
    from agent import records
    from agent.scan import build_id
    from pipeline.stages import records_source_id, shared_finding
    src_id = records_source_id(t.source_path)
    s = shared_finding(source_id=src_id, build=build_id(src_id, t.solc), path=_rel(t.source_path), function=None,
                       lines=[], category=t.category, scanner_name=f"{t.kind}-seed", scanner_version="1",
                       rule_id=f"recipe-declared:{t.category}", raw_ref=_rel(t.recipe_path),
                       finding_id=t.seed_finding_id)
    i = records.finding(finding_id=t.seed_finding_id, source_id=src_id, build_id=build_id(src_id, t.solc),
                        location={"path": _rel(t.source_path), "contract": t.contract, "function": None, "lines": []},
                        category=t.category,
                        scanner={"name": f"{t.kind}-seed", "version": "1", "check": None, "impact": None,
                                 "confidence": None, "recipe_case_id": t.case_id})
    return {"status": "findings", "scanner": {"name": "recipe-seed"}, "shared": [s], "internal": [i]}


def jobs_for(freeze: Dict[str, Any], arms: List[str], seeds: List[int]) -> List[Dict[str, Any]]:
    tasks = [x["target"] for x in freeze["state"]["targets"] if x["side"] == "faulty"]
    return [{"name": f"{a}__{t}__s{s}", "arm": a, "target": t, "seed": s} for s in seeds for a in arms for t in tasks]


def run_all(run_dir: Path, freeze: Dict[str, Any], jobs: List[Dict[str, Any]], targets, *, provider_factory,
            run_fn=None, stages_factory=None, limit: Optional[int] = None, log=print) -> Dict[str, Any]:
    from pipeline.batch import _move_aside, has_export
    if run_fn is None:
        from pipeline.run import run as run_fn   # noqa: N806
    by_name = {target_name(t): t for t in targets}
    base = freeze["per_job_budget"]
    (run_dir / "exec").mkdir(parents=True, exist_ok=True)
    write_canonical(run_dir / "jobs.json", {"freeze_sha256": freeze_hash(freeze), "runner": RUNNER_VERSION,
                                            "arms": {a: ARMS[a] for a in sorted({j['arm'] for j in jobs})},
                                            "jobs": jobs})
    prog_path = run_dir / "progress.json"
    prog = json.loads(prog_path.read_text(encoding="utf-8")) if prog_path.is_file() else {"entries": {}}
    providers: Dict[int, Any] = {}
    ran = 0

    def save(**kw):
        prog.update(kw, updated_at=_now(), total=len(jobs),
                    done=sum(1 for j in jobs if prog["entries"].get(j["name"], {}).get("status") in
                             ("exported", "no_export", "crashed")))
        write_canonical(prog_path, prog)

    for j in jobs:
        d = run_dir / "exec" / j["name"]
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
        log(f"[p5.3] {j['name']} ...")
        t0 = time.perf_counter()
        ran += 1
        try:
            t = by_name[j["target"]]
            if j["seed"] not in providers:
                providers[j["seed"]] = provider_factory(j["seed"])
            scan = seed_scan(t)
            stages = FixedStages(scan, t.seed_finding_id, stages_factory() if stages_factory else None)
            budget = {"max_tries": ARMS[j["arm"]], "time_s": base["time_s"], "max_tokens": base["max_tokens"],
                      "max_tokens_per_call": base["max_tokens_per_call"]}
            run_fn(t.source_path, run_id=j["name"], top_k=1, provider=providers[j["seed"]], stages=stages,
                   artifacts_root=run_dir / "exec", budget=budget, targets=targets, generate=False)
            e["status"] = "exported" if has_export(d) else "no_export"
        except Exception as exc:  # noqa: BLE001 - unknown, never a negative
            e.update(status="crashed", error=f"{type(exc).__name__}: {str(exc)[:1500]}")
        e["ms"] = int((time.perf_counter() - t0) * 1000)
        e["finished_at"] = _now()
        save(current=None)
        log(f"[p5.3] {j['name']}: {e['status']} ({e['ms']} ms)")
    save(current=None)
    return prog


def build_records(run_dir: Path) -> int:
    jobs = json.loads((run_dir / "jobs.json").read_text(encoding="utf-8"))
    rows = []
    for j in jobs["jobs"]:
        d = run_dir / "exec" / j["name"]
        row = {**j, "max_tries": jobs["arms"][j["arm"]], "status": "missing", "verdict": None, "reason_code": None,
               "tries": None, "rejected_tries": None, "tokens": None, "wall_time_ms": None, "llm_calls": None}
        sp = d / "pipeline" / "summary.json"
        if sp.is_file():
            summ = json.loads(sp.read_text(encoding="utf-8"))
            jr = [r for r in summ.get("rows", []) if r.get("decision") == "job"]
            if jr:
                o, res = jr[0].get("outcome") or {}, jr[0].get("resources") or {}
                att = [json.loads(x) for x in (d / "export" / "attempts.jsonl").read_text(encoding="utf-8").splitlines()
                       if x.strip()] if (d / "export" / "attempts.jsonl").is_file() else []
                tries = [a for a in att if a.get("finding_id") == jr[0].get("finding_id")
                         and ".t" in str(a.get("attempt_id"))]
                row.update(status="exported" if att else "no_export", verdict=o.get("verdict"),
                           reason_code=o.get("reason_code"), tries=res.get("tries"),
                           rejected_tries=sum(1 for a in tries if a.get("reason_code") == "POLICY_REJECTED"),
                           tokens=(res.get("prompt_tokens") or 0) + (res.get("completion_tokens") or 0),
                           wall_time_ms=res.get("wall_time_ms"), llm_calls=res.get("llm_calls"))
        row["class"] = exec_class(row if row["status"] != "missing" else None)
        rows.append(row)
    write_jsonl(run_dir / "records" / "attempts.jsonl", rows)
    write_canonical(run_dir / "records" / "meta.json", {"freeze_sha256": jobs["freeze_sha256"], "runner": RUNNER_VERSION,
                                                        "arms": jobs["arms"],
                                                        "seeds": sorted({j["seed"] for j in jobs["jobs"]})})
    return len(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m pipeline.revision", description=__doc__.splitlines()[0])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--arms", default="single,revision")
    ap.add_argument("--seeds", default=None, help="default: the frozen seeds")
    ap.add_argument("--artifacts-root", type=Path, default=None)
    a = ap.parse_args(argv)
    from agent.targets import load_targets
    from verification.attempt import DEFAULT_ARTIFACTS
    targets = load_targets(include_variants=True)
    freeze = load_freeze(FREEZE_PATH)
    problems = check_freeze(freeze, live_state(targets))
    if problems:
        print(json.dumps({"problems": problems}, indent=2))
        print("REFUSED: the live state differs from the P6.2 freeze record")
        return 2
    seeds = [int(s) for s in a.seeds.split(",")] if a.seeds else list(freeze["seeds"])
    arms = [x.strip() for x in a.arms.split(",") if x.strip()]
    jobs = jobs_for(freeze, arms, seeds)
    med = median_target_ms(DEFAULT_ARTIFACTS / "batch-20261217c")
    print(f"| jobs | arms | seeds | tasks | median per target | projected |\n|---|---|---|---|---|---|\n"
          f"| {len(jobs)} | {','.join(arms)} | {seeds} | {len(jobs) // max(1, len(arms) * len(seeds))} | "
          f"{'n/a' if med is None else f'{med / 1000:.1f} s'} | "
          f"{'n/a' if med is None else f'{len(jobs) * med / 3600000:.2f} h'} |")
    if a.dry_run:
        for j in jobs:
            print(j["name"])
        return 0
    run_dir = Path(a.artifacts_root or DEFAULT_ARTIFACTS) / a.run_id
    from agent.providers import make_provider
    model = freeze["state"]["generation_model"]["name"]
    run_all(run_dir, freeze, jobs, targets, provider_factory=lambda s: make_provider("ollama", model, seed=s),
            limit=a.limit)
    print(json.dumps({"records": build_records(run_dir)}))
    (run_dir / "DONE").write_text(_now() + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
