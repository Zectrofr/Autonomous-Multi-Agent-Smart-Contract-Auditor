"""Shared records (schema 0.1.0-proposal) built by the P3 pipeline.

Finding and RankedCandidate carry exactly the shared top-level fields; any
extra detail goes inside the nested values (location, scanner, budget), never
as a new top-level key.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from evidence.canonical import canonical_sha256
from verification import verdicts as V

SCHEMA_VERSION = "0.1.0-proposal"
FINDING_FIELDS = ("schema_version", "finding_id", "source_id", "build_id", "location", "category", "scanner")
RANKED_FIELDS = ("schema_version", "finding_id", "model_id", "score", "score_semantics", "rank", "budget")
ATTEMPT_RESULT_FIELDS = ("schema_version", "attempt_id", "finding_id", "execution_status", "verdict",
                         "reason_code", "oracle_id", "environment_id", "evidence_manifest_ref", "resources")


def finding(*, source_id: str, build_id: Optional[str], location: Dict[str, Any], category: str,
            scanner: Dict[str, Any], finding_id: Optional[str] = None) -> Dict[str, Any]:
    """A Finding. Without an explicit id the id is content-addressed over everything else."""
    body = {"source_id": source_id, "build_id": build_id, "location": location,
            "category": category, "scanner": scanner}
    fid = finding_id or "fd-" + canonical_sha256(body)[:16]
    rec = {"schema_version": SCHEMA_VERSION, "finding_id": fid, **body}
    assert tuple(rec) == FINDING_FIELDS
    return rec


def ranked(*, finding_id: str, model_id: str, score: float, score_semantics: str, rank: int,
           budget: Dict[str, Any]) -> Dict[str, Any]:
    rec = {"schema_version": SCHEMA_VERSION, "finding_id": finding_id, "model_id": model_id,
           "score": score, "score_semantics": score_semantics, "rank": rank, "budget": budget}
    assert tuple(rec) == RANKED_FIELDS
    return rec


def untested_result(*, attempt_id: str, finding_id: str, reason_code: str) -> Dict[str, Any]:
    """AttemptResult for a finding the verifier never ran (no recipe, so no manifest).

    Used only for findings with no approved target. Findings that do have a
    recipe but were not scheduled go through verification.attempt.not_scheduled
    instead, which also writes a manifest.
    """
    if reason_code not in V.NULL_VERDICT_REASONS:
        raise ValueError(f"{reason_code} is not a null-verdict reason")
    rec = {"schema_version": SCHEMA_VERSION, "attempt_id": attempt_id, "finding_id": finding_id,
           "execution_status": V.EXECUTION_STATUS_FOR_NULL[reason_code], "verdict": None,
           "reason_code": reason_code, "oracle_id": None, "environment_id": None,
           "evidence_manifest_ref": None, "resources": {"wall_time_ms": 0, "tokens": 0, "attempts": 0}}
    assert tuple(rec) == ATTEMPT_RESULT_FIELDS
    return rec
