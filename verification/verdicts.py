"""Shared verdict vocabulary (the only verdicts and reason codes the verifier emits).

Verdicts (spec p.3): CONFIRMED, UNCONFIRMED, VERIFIED_NEGATIVE_SCOPE.
Verdict reason codes:
  PROPERTY_VIOLATION_REPLAYED  violation established by the trusted oracle and
                               reproduced by two fresh replays (CONFIRMED only)
  NO_VIOLATION_ESTABLISHED     the oracle saw no violation for what was run
  EVIDENCE_INCOMPLETE          a required artifact or replay is missing/invalid
  EVIDENCE_CONTRADICTION       evidence disagrees (replays, routes, attribution)
  SCOPED_NEGATIVE_REVIEWED     reviewed negative for one property in a bounded
                               environment (VERIFIED_NEGATIVE_SCOPE only)
Null-verdict codes (no verdict could be formed; verdict is None):
  TIME_BUDGET_EXCEEDED, COMPILATION_FAILED, ENVIRONMENT_FAILURE,
  UNSUPPORTED_TARGET, POLICY_REJECTED, NOT_SCHEDULED

"Pending replay" is an INTERNAL pipeline state (INTERNAL_PENDING_REPLAY) and
never appears as a reason code.
"""

from __future__ import annotations

from typing import Optional

CONFIRMED = "CONFIRMED"
UNCONFIRMED = "UNCONFIRMED"
VERIFIED_NEGATIVE_SCOPE = "VERIFIED_NEGATIVE_SCOPE"
VERDICTS = (CONFIRMED, UNCONFIRMED, VERIFIED_NEGATIVE_SCOPE)

PROPERTY_VIOLATION_REPLAYED = "PROPERTY_VIOLATION_REPLAYED"
NO_VIOLATION_ESTABLISHED = "NO_VIOLATION_ESTABLISHED"
EVIDENCE_INCOMPLETE = "EVIDENCE_INCOMPLETE"
EVIDENCE_CONTRADICTION = "EVIDENCE_CONTRADICTION"
SCOPED_NEGATIVE_REVIEWED = "SCOPED_NEGATIVE_REVIEWED"
VERDICT_REASONS = (PROPERTY_VIOLATION_REPLAYED, NO_VIOLATION_ESTABLISHED,
                   EVIDENCE_INCOMPLETE, EVIDENCE_CONTRADICTION, SCOPED_NEGATIVE_REVIEWED)

TIME_BUDGET_EXCEEDED = "TIME_BUDGET_EXCEEDED"
COMPILATION_FAILED = "COMPILATION_FAILED"
ENVIRONMENT_FAILURE = "ENVIRONMENT_FAILURE"
UNSUPPORTED_TARGET = "UNSUPPORTED_TARGET"
POLICY_REJECTED = "POLICY_REJECTED"
NOT_SCHEDULED = "NOT_SCHEDULED"
NULL_VERDICT_REASONS = (TIME_BUDGET_EXCEEDED, COMPILATION_FAILED, ENVIRONMENT_FAILURE,
                        UNSUPPORTED_TARGET, POLICY_REJECTED, NOT_SCHEDULED)

REASON_CODES = VERDICT_REASONS + NULL_VERDICT_REASONS

# Execution statuses (spec p.3 tracks these separately from verdicts).
COMPLETED = "COMPLETED"
EXECUTION_STATUS_FOR_NULL = {
    TIME_BUDGET_EXCEEDED: "TIMEOUT",
    COMPILATION_FAILED: "BUILD_ERROR",
    ENVIRONMENT_FAILURE: "INFRA_ERROR",
    UNSUPPORTED_TARGET: "UNSUPPORTED",
    POLICY_REJECTED: "REJECTED",
    NOT_SCHEDULED: "NOT_TESTED",
}
EXECUTION_STATUSES = (COMPLETED,) + tuple(EXECUTION_STATUS_FOR_NULL.values())

# Internal-only pipeline states.
INTERNAL_PENDING_REPLAY = "pending_replay"
INTERNAL_NO_VIOLATION_OBSERVED = "no_violation_observed"

# Only these (verdict, reason) pairs are legal.
_ALLOWED = {
    CONFIRMED: {PROPERTY_VIOLATION_REPLAYED},
    UNCONFIRMED: {NO_VIOLATION_ESTABLISHED, EVIDENCE_INCOMPLETE, EVIDENCE_CONTRADICTION},
    VERIFIED_NEGATIVE_SCOPE: {SCOPED_NEGATIVE_REVIEWED},
    None: set(NULL_VERDICT_REASONS),
}


def check_pair(verdict: Optional[str], reason_code: str) -> None:
    """Raise ValueError for any verdict / reason combination outside the vocabulary."""
    if verdict not in _ALLOWED:
        raise ValueError(f"unknown verdict {verdict!r}")
    if reason_code not in _ALLOWED[verdict]:
        raise ValueError(f"reason {reason_code!r} is not allowed with verdict {verdict!r}")
