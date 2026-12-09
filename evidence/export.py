"""Export a run's execution evidence for the learning side (Member 1 -> Member 2).

    python -m evidence.export --run-id <id> [--artifacts-root DIR]

Writes artifacts/<run_id>/export/attempts.jsonl: one AttemptResult per line, with exactly the
shared fields (schema_version, attempt_id, finding_id, execution_status, verdict, reason_code,
oracle_id, environment_id, evidence_manifest_ref, resources) and nothing else. Alongside it,
index.json carries one sidecar row per attempt: case_id, family_id, recipe review status, the
manifest path and its validity.

This is the input Member 2's ReviewedLabel pipeline consumes. It is NOT a label set:
  - no label_value / label_source / review_status field is emitted here;
  - an UNCONFIRMED, TIMEOUT, REJECTED or NOT_TESTED result is passed through verbatim and is
    never turned into a negative. Labelling is Member 2's step, from this evidence plus review.
Nothing is written under Member 2's folders.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent.records import ATTEMPT_RESULT_FIELDS
from agent.targets import load_targets
from verification.attempt import DEFAULT_ARTIFACTS


class ExportError(RuntimeError):
    pass


def _attempt_result(outcome: Dict[str, Any]) -> Dict[str, Any]:
    """Exactly the shared AttemptResult fields, in order; missing ones become null."""
    missing = {"schema_version", "attempt_id", "finding_id", "execution_status", "reason_code"} - set(outcome)
    if missing:
        raise ExportError(f"outcome is not an AttemptResult (missing {sorted(missing)}): {outcome.get('attempt_id')}")
    return {k: outcome.get(k) for k in ATTEMPT_RESULT_FIELDS}


def _review_status(target) -> str:
    if target is None:
        return "unknown"
    if target.kind != "case":
        return "n/a (fixture)"
    if not target.reviewed:
        return "UNREVIEWED"
    return getattr(target, "review_status", None) or "REVIEWED"


def collect(run_dir: Path) -> List[Dict[str, Any]]:
    """One (AttemptResult, sidecar) pair per finding in the run's pipeline summary."""
    summary_path = run_dir / "pipeline" / "summary.json"
    if not summary_path.is_file():
        raise ExportError(f"no pipeline summary at {summary_path}; run the pipeline/demo first")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    by_case = {t.case_id: t for t in load_targets()}
    rows = []
    for row in summary["rows"]:
        outcome = row.get("outcome")
        if not outcome:
            continue
        # The summary row carries only a compact pointer. The canonical AttemptResult (all shared
        # fields) is written per attempt next to its manifest, or, for untested findings, in the
        # untested marker. Read it from there so the export is exactly what the verifier recorded.
        source = None
        if row.get("decision") == "job":
            result_path = outcome.get("result_path")   # <run>/verification/<attempt>/manifest.json
            if result_path:
                cand = Path(result_path).with_name("attempt_result.json")
                if not cand.is_absolute() and not cand.is_file():
                    cand = run_dir / Path(*Path(result_path).parts[-3:]).with_name("attempt_result.json")
                if cand.is_file():
                    source = json.loads(cand.read_text(encoding="utf-8"))
        else:
            marker = run_dir / "pipeline" / "untested" / f"{row['finding_id'].replace(':', '_')}.json"
            if marker.is_file():
                source = json.loads(marker.read_text(encoding="utf-8"))
        result = _attempt_result(source if source is not None else outcome)
        target = by_case.get(row.get("case_id"))
        ref = result.get("evidence_manifest_ref") or {}
        sidecar = {
            "attempt_id": result["attempt_id"],
            "finding_id": result["finding_id"],
            "case_id": row.get("case_id"),
            "family_id": target.family_id if target else None,
            "recipe_review_status": _review_status(target),
            "decision": row.get("decision"),
            "manifest_path": ref.get("path"),
            "manifest_valid": ref.get("valid", None),
        }
        rows.append({"result": result, "sidecar": sidecar})
    return rows


def export_run(run_id: str, artifacts_root: Optional[Path] = None) -> Dict[str, Any]:
    root = Path(artifacts_root) if artifacts_root else DEFAULT_ARTIFACTS
    run_dir = root / run_id
    rows = collect(run_dir)
    out_dir = run_dir / "export"
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl = out_dir / "attempts.jsonl"
    with jsonl.open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r["result"]) + "\n")   # declared field order (deterministic)
    index = {
        "run_id": run_id,
        "count": len(rows),
        "note": "AttemptResults only; labels are Member 2's step. No unknown/timeout/rejected is a negative.",
        "attempts": [r["sidecar"] for r in rows],
    }
    index_path = out_dir / "index.json"
    index_path.write_text(json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"attempts_jsonl": str(jsonl), "index": str(index_path), "count": len(rows)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evidence.export", description=__doc__.splitlines()[0])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--artifacts-root", type=Path, default=None)
    a = ap.parse_args(argv)
    out = export_run(a.run_id, a.artifacts_root)
    print(f"{out['count']} attempts -> {out['attempts_jsonl']}")
    print(f"index -> {out['index']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
