"""Compare agent runs on the same targets and budget (P5 model comparison).

    python -m agent.compare --run-id demo-p3b --run-id demo-p5-14b [--json]

Every number is read from the run's own records: jobs/*.json (each job's tries), verification/<attempt>/
attempt_result.json and manifest.json (reason codes, replay checks, recipe_reviewed) and report/report.json
(provider and resources). Nothing here is a verdict or a label.

Per-try and per-job counts use one rule (agent.outcome): a try is CONFIRMED, "replays violated, pending review"
(every fresh replay violated on an UNREVIEWED recipe; the AttemptResult stays UNCONFIRMED / EVIDENCE_INCOMPLETE),
or something weaker. A job's outcome is its strongest try (B5-5). For runs made before B5-5 the job record kept the
last try; "recorded outcome differs" counts the jobs where that differs from the strongest try. Recomputing an old
run this way changes no record and re-runs nothing; tries after the first pending-review try would not have run
under the B5-5 stop rule, and their resources are still counted.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from verification.attempt import DEFAULT_ARTIFACTS

from .outcome import PENDING_REVIEW, pick_outcome, strength, try_label

PENDING = PENDING_REVIEW


def _read(p: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _label(run_dir: Path, attempt_id: str, fallback: Dict[str, Any]) -> str:
    """Label one attempt from its canonical AttemptResult and manifest in this run directory."""
    adir = run_dir / "verification" / attempt_id
    result = _read(adir / "attempt_result.json") or fallback
    return try_label(result, _read(adir / "manifest.json") or {})


def summarize(run_dir: Path) -> Dict[str, Any]:
    report = _read(run_dir / "report" / "report.json") or {}

    attempts: Counter = Counter()
    for r in sorted((run_dir / "verification").glob("*/attempt_result.json")):
        # Count by the canonical AttemptResult (it downgrades when the manifest fails validation).
        attempts[(_read(r) or {}).get("reason_code") or "NONE"] += 1

    jobs = [j for j in (_read(p) for p in sorted((run_dir / "jobs").glob("*.json"))) if j]
    try_labels: Counter = Counter()
    confirmed, pending, differs = [], [], []
    for j in jobs:
        tries = j.get("tries") or []
        labels = [_label(run_dir, t["attempt_id"], t) for t in tries]
        try_labels.update(labels)
        best = pick_outcome(tries, labels)
        if best is None:
            continue
        lab = labels[tries.index(best)]
        if strength(lab) == 3:
            confirmed.append(j["finding_id"])
        elif lab == PENDING:
            pending.append(j["finding_id"])
        if (j.get("outcome") or {}).get("attempt_id") != best["attempt_id"]:
            differs.append(j["job_id"])

    tries_confirmed = sum(n for k, n in try_labels.items() if strength(k) == 3)
    res = (report.get("jobs") or {}).get("resources") or {}
    return {
        "run_id": report.get("run_id") or run_dir.name,
        "model": report.get("provider") or {},
        "jobs": len(jobs),
        "job_states": dict(sorted(Counter(j["state"] for j in jobs).items())),
        "confirmed_jobs": confirmed,
        "pending_review_jobs": pending,
        "replays_violated_jobs": len(confirmed) + len(pending),
        "recorded_outcome_differs": differs,
        "tries": sum(try_labels.values()),
        "try_labels": dict(sorted(try_labels.items())),
        "tries_confirmed": tries_confirmed,
        "tries_pending_review": try_labels.get(PENDING, 0),
        "tries_replays_violated": tries_confirmed + try_labels.get(PENDING, 0),
        "attempts": sum(attempts.values()),
        "attempt_reasons": dict(sorted(attempts.items())),
        "rejected_proposals": attempts.get("POLICY_REJECTED", 0),
        "prompt_tokens": res.get("prompt_tokens", 0),
        "completion_tokens": res.get("completion_tokens", 0),
        "llm_calls": res.get("llm_calls", 0),
        "wall_time_ms": res.get("wall_time_ms", 0),
        "verifier_ms": res.get("verifier_ms", 0),
    }


def table(rows: List[Dict[str, Any]]) -> str:
    cols = [("model", lambda r: r["model"]["model_id"]), ("run", lambda r: r["run_id"]),
            ("jobs", lambda r: r["jobs"]), ("replays violated (jobs)", lambda r: r["replays_violated_jobs"]),
            ("CONFIRMED (jobs)", lambda r: len(r["confirmed_jobs"])),
            ("pending review (jobs)", lambda r: len(r["pending_review_jobs"])),
            ("replays violated (tries)", lambda r: r["tries_replays_violated"]),
            ("recorded outcome differs", lambda r: len(r["recorded_outcome_differs"])),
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
