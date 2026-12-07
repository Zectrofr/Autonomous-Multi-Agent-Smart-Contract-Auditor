"""Verdict decision from route B replays, route A simulation and manifest validity.

CONFIRMED / PROPERTY_VIOLATION_REPLAYED requires ALL of:
  - the evidence manifest validates (otherwise EVIDENCE_INCOMPLETE)
  - >= 2 route B runs, each fresh, each with complete evidence
    (otherwise EVIDENCE_INCOMPLETE)
  - attribution passes in every run (otherwise EVIDENCE_CONTRADICTION)
  - every run shows the violation with identical normalized observations
    (disagreement -> EVIDENCE_CONTRADICTION)
  - route A, if it completed, agrees (disagreement -> EVIDENCE_CONTRADICTION)
An unpinned recipe (not in trusted_set.lock.json) can never confirm: a
violation it shows is UNCONFIRMED / EVIDENCE_INCOMPLETE.
Route A alone can never confirm: with no route B runs the result is
UNCONFIRMED / EVIDENCE_INCOMPLETE whatever route A says.
No violation in agreeing, attributed, complete replays -> UNCONFIRMED /
NO_VIOLATION_ESTABLISHED (never VERIFIED_NEGATIVE_SCOPE here).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import verdicts as V

REQUIRED_REPLAYS = 2


def decide(route_b: List[Dict[str, Any]], route_a: Optional[Dict[str, Any]],
           manifest_errors: List[str], *, recipe_pinned: bool = True) -> Dict[str, Any]:
    checks: Dict[str, Any] = {
        "manifest_valid": not manifest_errors,
        "route_b_runs": len(route_b),
        "route_b_evidence_complete": all(r.get("evidence_complete") for r in route_b) if route_b else False,
        "attribution_ok": all(r.get("attribution_ok") for r in route_b) if route_b else False,
        "replays_violated": [r.get("violated") for r in route_b],
        "replay_digests_match": len({r.get("observation_digest") for r in route_b}) == 1 if route_b else False,
        "route_a_completed": bool(route_a and route_a.get("completed")),
        "route_a_violated": route_a.get("violated") if route_a else None,
        "recipe_pinned": recipe_pinned,
    }

    def out(verdict: str, reason: str, why: str) -> Dict[str, Any]:
        V.check_pair(verdict, reason)
        return {"verdict": verdict, "reason_code": reason, "explanation": why, "checks": checks}

    if manifest_errors:
        return out(V.UNCONFIRMED, V.EVIDENCE_INCOMPLETE, f"manifest invalid: {manifest_errors[:5]}")
    if len(route_b) < REQUIRED_REPLAYS:
        return out(V.UNCONFIRMED, V.EVIDENCE_INCOMPLETE,
                   f"{len(route_b)} route B replay(s); {REQUIRED_REPLAYS} fresh replays required "
                   "(route A simulation never confirms on its own)")
    if not checks["route_b_evidence_complete"]:
        return out(V.UNCONFIRMED, V.EVIDENCE_INCOMPLETE, "a replay is missing receipts or traces")
    if not checks["attribution_ok"]:
        return out(V.UNCONFIRMED, V.EVIDENCE_CONTRADICTION, "attribution check failed in a replay")
    if len(set(checks["replays_violated"])) != 1 or not checks["replay_digests_match"]:
        return out(V.UNCONFIRMED, V.EVIDENCE_CONTRADICTION, "replays disagree on normalized observations")
    violated = bool(route_b[0]["violated"])
    if checks["route_a_completed"] and bool(route_a["violated"]) != violated:
        return out(V.UNCONFIRMED, V.EVIDENCE_CONTRADICTION, "route A simulation disagrees with route B replays")
    if violated and not recipe_pinned:
        return out(V.UNCONFIRMED, V.EVIDENCE_INCOMPLETE,
                   "replays show a violation, but the recipe is not pinned in trusted_set.lock.json")
    if violated:
        return out(V.CONFIRMED, V.PROPERTY_VIOLATION_REPLAYED,
                   f"{len(route_b)} fresh Anvil replays show the violation with identical observations")
    return out(V.UNCONFIRMED, V.NO_VIOLATION_ESTABLISHED,
               "replays agree: the trusted oracle saw no violation for this sequence")
