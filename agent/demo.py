"""Single end-to-end demo command (P3.3).

    python -m agent.demo --run-id demo-1 [--provider ollama|anthropic] [--model M]
                         [--max-jobs 4] [--max-tries 3] [--time-s 900]

scan -> heuristic ranking -> bounded agent jobs -> independent verifier ->
report -> local AuditRegistry commitment -> verification of files, report
and registry. Exit code 0 when the run's evidence verifies against the
registry, 1 otherwise. The exit code says nothing about how many findings
were confirmed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from verification.attempt import DEFAULT_ARTIFACTS

from .bounded import DEFAULT_BUDGET
from .pipeline import _print_table, run_pipeline
from .providers import make_provider
from .report import build_report, commit_report, verify_run


def run_demo(run_id: str, provider, *, artifacts_root: Path = None, registry_dir: Path = None,
             max_jobs: int = 4, budget=None, use_scanner: bool = True, use_seeds: bool = True,
             use_cases: bool = True, only_cases=None) -> dict:
    root = Path(artifacts_root) if artifacts_root else DEFAULT_ARTIFACTS
    summary = run_pipeline(run_id, provider, artifacts_root=root, max_jobs=max_jobs, budget=budget,
                           use_scanner=use_scanner, use_seeds=use_seeds, use_cases=use_cases,
                           only_cases=only_cases)
    report = build_report(root / run_id)
    commitments = commit_report(root / run_id, registry_dir)
    verification = verify_run(root / run_id, registry_dir)
    return {"summary": summary, "report": report, "commitments": commitments, "verification": verification}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m agent.demo", description=__doc__.splitlines()[0])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--provider", default="ollama", choices=["ollama", "anthropic"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--max-jobs", type=int, default=4)
    ap.add_argument("--max-tries", type=int, default=DEFAULT_BUDGET["max_tries"])
    ap.add_argument("--time-s", type=float, default=DEFAULT_BUDGET["time_s"])
    ap.add_argument("--max-tokens", type=int, default=DEFAULT_BUDGET["max_tokens"])
    ap.add_argument("--artifacts-root", type=Path, default=None)
    ap.add_argument("--registry-dir", type=Path, default=None)
    ap.add_argument("--seed", type=int, default=None,
                    help="Ollama sampling seed (default 7); recorded in every completion's params")
    ap.add_argument("--cases", default=None,
                    help="comma-separated base case ids; only these cases (both sides) become targets")
    a = ap.parse_args(argv)
    if a.seed is not None and a.provider != "ollama":
        ap.error("--seed applies to the ollama provider only")
    out = run_demo(a.run_id, make_provider(a.provider, a.model, seed=a.seed), artifacts_root=a.artifacts_root,
                   registry_dir=a.registry_dir, max_jobs=a.max_jobs,
                   only_cases=[c for c in a.cases.split(",") if c] if a.cases else None,
                   budget={"max_tries": a.max_tries, "time_s": a.time_s, "max_tokens": a.max_tokens})
    _print_table(out["summary"])
    root = a.artifacts_root or DEFAULT_ARTIFACTS
    print(f"report:       {root / a.run_id / 'report' / 'report.md'}")
    for c in out["commitments"]:
        print(f"registry:     record {c['record_id']} {c['finding_id']} supersedes={c['supersedes']}")
    v = out["verification"]
    print(f"verification: {'OK' if v['ok'] else 'FAILED'} {json.dumps(v['problems'])}")
    return 0 if v["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
