"""The P3 small pipeline: scan -> heuristic ranking -> jobs -> bounded agent -> verifier.

    python -m agent.pipeline run --run-id <id> [--provider ollama|anthropic] [--model M]
                                 [--max-jobs N] [--max-tries N] [--time-s S] [--max-tokens T]
    python -m agent.pipeline status --run-id <id>
    python -m agent.pipeline cancel --run-id <id> --job <job_id>

Outputs under artifacts/<run_id>/: scan/, ranking/, jobs/, agent/, verification/,
pipeline/. Re-running `run` with the same run id resumes: the scan and plan
are loaded, finished jobs are skipped and finished attempts are adopted.

Every finding stays visible in pipeline/summary.json with what happened to
it: tested (job outcome), not scheduled (over budget or covered by a
higher-ranked finding on the same target and property) or unsupported (no
approved target / property for it).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence.canonical import write_canonical
from verification import verdicts as V
from verification.attempt import DEFAULT_ARTIFACTS, not_scheduled
from verification.recipe import REPO_ROOT

from . import heuristic, jobs as J, records
from .bounded import DEFAULT_BUDGET, run_job
from .providers import Provider, make_provider
from .scan import scan_file, scanner_record, seed_findings
from .targets import load_targets, index, match

PIPELINE_VERSION = "p3-pipeline-v1"


def _read(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _rel(path: Path) -> str:
    return Path(path).resolve().relative_to(REPO_ROOT).as_posix()


def scan_stage(run_dir: Path, targets, *, use_scanner: bool = True, use_seeds: bool = True) -> List[Dict]:
    out = run_dir / "scan" / "findings.json"
    if out.is_file():
        return _read(out)
    findings: List[Dict] = []
    stages: List[Dict] = []
    if use_scanner:
        rec = scanner_record()
        for src, solc in sorted({(t.source_path, t.solc) for t in targets}):
            f, stage = scan_file(src, rec, solc)
            findings.extend(f)
            stages.append(stage)
    if use_seeds:
        findings.extend(seed_findings(targets))
        for kind in sorted({t.kind for t in targets}):
            stages.append({"scanner": f"{kind}-seed", "status": "ok",
                           "findings": sum(1 for t in targets if t.kind == kind)})
    write_canonical(run_dir / "scan" / "stages.json", stages)
    write_canonical(out, findings)
    return findings


def plan_stage(run_dir: Path, run_id: str, findings: List[Dict], targets, *, max_jobs: int,
               budget: Dict[str, Any]) -> Dict[str, Any]:
    out = run_dir / "ranking" / "plan.json"
    if out.is_file():
        return _read(out)
    idx = index(targets)
    ordered = heuristic.order(findings)
    taken_cases: Dict[str, str] = {}
    candidates, plan = [], []
    n_selected = 0
    for rank, (f, score) in enumerate(ordered, start=1):
        t = match(f, idx)
        entry = {"finding_id": f["finding_id"], "rank": rank, "score": score, "case_id": t.case_id if t else None}
        if t is None:
            entry.update(decision="unsupported", note=f"no approved target for category {f['category']} on this source")
        elif t.case_id in taken_cases:
            entry.update(decision="not_scheduled", note=f"same target and property as {taken_cases[t.case_id]}")
        elif n_selected >= max_jobs:
            entry.update(decision="not_scheduled", note=f"over the job budget (max_jobs={max_jobs})")
        else:
            n_selected += 1
            taken_cases[t.case_id] = f["finding_id"]
            entry.update(decision="job", job_id=f"job-{rank:03d}-{t.case_id.replace('~', '--')}", recipe=_rel(t.recipe_path))
        candidates.append(records.ranked(
            finding_id=f["finding_id"], model_id=heuristic.MODEL_ID, score=score,
            score_semantics=heuristic.SCORE_SEMANTICS, rank=rank,
            budget={"selected": entry["decision"] == "job", "max_jobs": max_jobs, **budget}))
        plan.append(entry)
    write_canonical(run_dir / "ranking" / "candidates.json", candidates)
    result = {"run_id": run_id, "pipeline": PIPELINE_VERSION, "ranking_model": heuristic.MODEL_ID,
              "max_jobs": max_jobs, "budget": budget, "entries": plan}
    write_canonical(out, result)
    return result


def record_untested(run_dir: Path, run_id: str, plan: Dict[str, Any], targets, artifacts_root: Path) -> None:
    by_case = {t.case_id: t for t in targets}
    udir = run_dir / "pipeline" / "untested"
    for e in plan["entries"]:
        if e["decision"] == "job":
            continue
        marker = udir / f"{e['finding_id'].replace(':', '_')}.json"
        if marker.is_file():
            continue
        if e["decision"] == "unsupported":
            res = records.untested_result(attempt_id=f"untested.{e['rank']:03d}", finding_id=e["finding_id"],
                                          reason_code=V.UNSUPPORTED_TARGET)
        else:
            res = not_scheduled(by_case[e["case_id"]].recipe_path, run_id, e["note"],
                                artifacts_root=artifacts_root, finding_id=e["finding_id"])
        write_canonical(marker, res)


def run_pipeline(run_id: str, provider: Provider, *, artifacts_root: Optional[Path] = None,
                 max_jobs: int = 4, budget: Optional[Dict[str, Any]] = None, max_retries: int = 2,
                 use_scanner: bool = True, use_seeds: bool = True, use_cases: bool = True,
                 only_cases: Optional[List[str]] = None) -> Dict[str, Any]:
    root = Path(artifacts_root) if artifacts_root else DEFAULT_ARTIFACTS
    run_dir = root / run_id
    budget = {**DEFAULT_BUDGET, **(budget or {})}
    targets = load_targets() if use_cases else load_targets(cases_dir=None)
    if only_cases is not None:
        # restrict to the named base cases (both sides); fixtures and other cases are left out
        keep = set(only_cases)
        targets = [t for t in targets if t.kind == "case" and t.case_id.rsplit(".", 1)[0] in keep]
        missing = keep - {t.case_id.rsplit(".", 1)[0] for t in targets}
        if missing:
            raise ValueError(f"unknown case ids: {sorted(missing)}")
    findings = scan_stage(run_dir, targets, use_scanner=use_scanner, use_seeds=use_seeds)
    plan = plan_stage(run_dir, run_id, findings, targets, max_jobs=max_jobs, budget=budget)
    store = J.JobStore(run_dir)
    for e in plan["entries"]:
        if e["decision"] == "job":
            store.create(job_id=e["job_id"], run_id=run_id, finding_id=e["finding_id"], case_id=e["case_id"],
                         recipe=e["recipe"], rank=e["rank"], budget=plan["budget"], max_retries=max_retries)
    record_untested(run_dir, run_id, plan, targets, root)
    store.recover()
    by_id = {f["finding_id"]: f for f in findings}
    # A job sent back to PENDING for an infrastructure retry is run again here, up to max_retries.
    for _ in range(max_retries + 1):
        pending = [j for j in store.all() if j["state"] == J.PENDING]
        if not pending:
            break
        for job in pending:
            run_job(store, job["job_id"], provider, by_id[job["finding_id"]], run_id=run_id, artifacts_root=root)
    return write_summary(run_dir, run_id, provider)


def write_summary(run_dir: Path, run_id: str, provider: Optional[Provider] = None) -> Dict[str, Any]:
    findings = _read(run_dir / "scan" / "findings.json")
    plan = _read(run_dir / "ranking" / "plan.json")
    store = J.JobStore(run_dir)
    jobs = {j["job_id"]: j for j in store.all()}
    by_id = {f["finding_id"]: f for f in findings}
    rows = []
    for e in plan["entries"]:
        f = by_id[e["finding_id"]]
        row = {"rank": e["rank"], "finding_id": e["finding_id"], "score": e["score"], "category": f["category"],
               "scanner": f["scanner"]["name"], "check": f["scanner"].get("check"),
               "location": f["location"], "case_id": e["case_id"], "recipe_kind": e.get("recipe_kind"),
               "review_status": e.get("review_status"),
               "decision": e["decision"], "note": e.get("note")}
        if e["decision"] == "job":
            j = jobs.get(e["job_id"], {})
            row.update(job_id=e["job_id"], job_state=j.get("state"), outcome=j.get("outcome"),
                       tries=len(j.get("tries", [])), resources=j.get("resources"))
        else:
            marker = run_dir / "pipeline" / "untested" / f"{e['finding_id'].replace(':', '_')}.json"
            res = _read(marker) if marker.is_file() else None
            row.update(outcome=None if res is None else
                       {k: res[k] for k in ("attempt_id", "execution_status", "verdict", "reason_code")})
        rows.append(row)
    summary = {"run_id": run_id, "pipeline": PIPELINE_VERSION, "ranking_model": plan["ranking_model"],
               "ranking_note": heuristic.SCORE_SEMANTICS,
               "provider": provider.identity() if provider is not None and _safe_ident(provider) else None,
               "findings": len(findings), "jobs": J.summary(jobs.values()), "rows": rows}
    write_canonical(run_dir / "pipeline" / "summary.json", summary)
    return summary


def _safe_ident(provider: Provider) -> bool:
    try:
        provider.identity()
        return True
    except Exception:  # noqa: BLE001 - identity is informational here
        return False


def _print_table(summary: Dict[str, Any]) -> None:
    print(f"run {summary['run_id']}  ranking={summary['ranking_model']}  findings={summary['findings']}")
    for r in summary["rows"]:
        o = r.get("outcome") or {}
        loc = r["location"]
        print(f"  #{r['rank']:<3} {r['scanner']:<12} {str(r['check'] or r['category']):<20} "
              f"{str(loc.get('contract'))}.{loc.get('function')} -> {r['decision']:<13} "
              f"{o.get('execution_status')}/{o.get('verdict')}/{o.get('reason_code')}"
              + (f"  tries={r['tries']}" if r.get("job_id") else ""))
    print("jobs:", json.dumps(summary["jobs"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m agent.pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--run-id", required=True)
    r.add_argument("--provider", default="ollama", choices=["ollama", "anthropic"])
    r.add_argument("--model", default=None)
    r.add_argument("--max-jobs", type=int, default=4)
    r.add_argument("--max-tries", type=int, default=DEFAULT_BUDGET["max_tries"])
    r.add_argument("--time-s", type=float, default=DEFAULT_BUDGET["time_s"])
    r.add_argument("--max-tokens", type=int, default=DEFAULT_BUDGET["max_tokens"])
    r.add_argument("--no-scanner", action="store_true", help="fixture seeds only")
    r.add_argument("--no-seeds", action="store_true", help="scanner findings only")
    r.add_argument("--artifacts-root", type=Path, default=None)
    s = sub.add_parser("status")
    s.add_argument("--run-id", required=True)
    s.add_argument("--artifacts-root", type=Path, default=None)
    c = sub.add_parser("cancel")
    c.add_argument("--run-id", required=True)
    c.add_argument("--job", required=True)
    c.add_argument("--artifacts-root", type=Path, default=None)
    a = ap.parse_args(argv)
    root = a.artifacts_root or DEFAULT_ARTIFACTS
    if a.cmd == "cancel":
        job = J.JobStore(root / a.run_id).request_cancel(a.job)
        print(f"{job['job_id']}: state={job['state']} cancel_requested={job['cancel_requested']}")
        return 0
    if a.cmd == "status":
        _print_table(write_summary(root / a.run_id, a.run_id))
        return 0
    provider = make_provider(a.provider, a.model)
    summary = run_pipeline(a.run_id, provider, artifacts_root=root, max_jobs=a.max_jobs,
                           budget={"max_tries": a.max_tries, "time_s": a.time_s, "max_tokens": a.max_tokens},
                           use_scanner=not a.no_scanner, use_seeds=not a.no_seeds)
    _print_table(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
