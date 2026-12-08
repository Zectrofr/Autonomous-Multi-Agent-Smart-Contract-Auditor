"""Compare agent runs on the same targets and budget (P5 model comparison).

    python -m agent.compare --run-id demo-p3b --run-id demo-p5-14b [--json]

Every number is read from the run's own records: report/report.json (job-level
outcomes, resources, provider), verification/*/attempt_result.json (attempt-level
reason codes) and the manifests' replay checks. Nothing here is a verdict or a label. "Replays violated" counts jobs
whose final decision saw every fresh replay violate the property: for a reviewed
recipe that is CONFIRMED, for an unreviewed recipe it stays "pending review".
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

from verification.attempt import DEFAULT_ARTIFACTS

PENDING = "replays violated, pending review"


def _replays_violated(decision: Dict[str, Any]) -> bool:
    rv = (decision.get("checks") or {}).get("replays_violated") or []
    return bool(rv) and all(rv)


def summarize(run_dir: Path) -> Dict[str, Any]:
    report = json.loads((run_dir / "report" / "report.json").read_text(encoding="utf-8"))
    jobs = report["jobs"]
    job_entries = [e for e in report["entries"] if (e.get("testing") or {}).get("decision") == "job"]
    outcomes = Counter(e["verdict"]["outcome"] for e in job_entries)

    attempts: Counter = Counter()
    violated_attempts = 0
    for m in sorted((run_dir / "verification").glob("*/manifest.json")):
        dec = json.loads(m.read_text(encoding="utf-8")).get("decision") or {}
        # Count by the canonical AttemptResult (it downgrades when the manifest fails validation).
        result = json.loads((m.parent / "attempt_result.json").read_text(encoding="utf-8"))
        attempts[result.get("reason_code") or "NONE"] += 1
        violated_attempts += _replays_violated(dec)

    confirmed_jobs = [e for e in job_entries if e["verdict"].get("verdict") == "CONFIRMED"]
    pending_jobs = [e for e in job_entries if e["verdict"]["outcome"] == PENDING]
    res = jobs["resources"]
    return {
        "run_id": report["run_id"],
        "model": report["provider"],
        "jobs": jobs["jobs"],
        "job_states": jobs["states"],
        "job_outcomes": dict(sorted(outcomes.items())),
        "confirmed_jobs": [e["finding_id"] for e in confirmed_jobs],
        "pending_review_jobs": [e["finding_id"] for e in pending_jobs],
        "replays_violated_jobs": len(confirmed_jobs) + len(pending_jobs),
        "attempts": sum(attempts.values()),
        "attempt_reasons": dict(sorted(attempts.items())),
        "attempts_replays_violated": violated_attempts,
        "rejected_proposals": attempts.get("POLICY_REJECTED", 0),
        "prompt_tokens": res["prompt_tokens"],
        "completion_tokens": res["completion_tokens"],
        "llm_calls": res["llm_calls"],
        "wall_time_ms": res["wall_time_ms"],
        "verifier_ms": res["verifier_ms"],
    }


def table(rows: List[Dict[str, Any]]) -> str:
    cols = [("model", lambda r: r["model"]["model_id"]), ("run", lambda r: r["run_id"]),
            ("jobs", lambda r: r["jobs"]), ("replays violated (jobs)", lambda r: r["replays_violated_jobs"]),
            ("CONFIRMED", lambda r: len(r["confirmed_jobs"])),
            ("pending review", lambda r: len(r["pending_review_jobs"])),
            ("rejected proposals", lambda r: r["rejected_proposals"]),
            ("compile failed", lambda r: r["attempt_reasons"].get("COMPILATION_FAILED", 0)),
            ("env failures", lambda r: r["attempt_reasons"].get("ENVIRONMENT_FAILURE", 0)),
            ("attempts", lambda r: r["attempts"]),
            ("tokens (prompt+completion)", lambda r: f"{r['prompt_tokens']:,}+{r['completion_tokens']:,}"),
            ("wall min", lambda r: f"{r['wall_time_ms'] / 60000:.1f}")]
    out = ["| " + " | ".join(c for c, _ in cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(f(r)) for _, f in cols) + " |" for r in rows]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m agent.compare", description=__doc__.splitlines()[0])
    ap.add_argument("--run-id", action="append", required=True)
    ap.add_argument("--artifacts-root", type=Path, default=DEFAULT_ARTIFACTS)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows = [summarize(a.artifacts_root / r) for r in a.run_id]
    print(json.dumps(rows, indent=2) if a.json else table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
