"""One rule for labelling a try and picking a job's outcome (B5-5).

A job's outcome is its strongest verifier result, not its last try:

    CONFIRMED  >  "replays violated, pending review"  >  any other verdict  >  no verdict

A CONFIRMED try (only possible on a REVIEWED, pinned recipe) ends the job. On an UNREVIEWED recipe a try whose
fresh replays all showed the violation is "pending review"; it also ends the job, and the job's outcome records
that try. "Pending review" is a report label only: the AttemptResult stays UNCONFIRMED / EVIDENCE_INCOMPLETE and is
never upgraded. bounded (job outcome), report (per-job and per-try counts) and compare all use this module.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from verification.recipe import REPO_ROOT

PENDING_REVIEW = "replays violated, pending review"
CONFIRMED = "CONFIRMED"


def outcome_label(v: Dict[str, Any]) -> str:
    """What the report shows. An UNREVIEWED recipe cannot confirm: when its replays all showed the
    violation the outcome is "replays violated, pending review", never CONFIRMED."""
    if v.get("verdict") == "UNCONFIRMED" and v.get("reason_code") == "EVIDENCE_INCOMPLETE" \
            and v.get("recipe_reviewed") is False and v.get("replays_violated") and all(v["replays_violated"]):
        return PENDING_REVIEW
    if v.get("verdict"):
        return f"{v['verdict']} / {v['reason_code']}"
    return f"no verdict ({v.get('execution_status')} / {v.get('reason_code')})"


def replay_facts(manifest: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """recipe_reviewed and the per-replay violated flags, read from an attempt manifest."""
    manifest = manifest or {}
    dscope = (manifest.get("decision") or {}).get("scope") or {}
    replays = [b.get("violated") for b in (manifest.get("routes") or {}).get("B") or []]
    return {"recipe_reviewed": dscope.get("recipe_reviewed", True), "replays_violated": replays}


def _manifest(result_path: Optional[str]) -> Optional[Dict[str, Any]]:
    if not result_path:
        return None
    p = Path(result_path)
    p = p if p.is_absolute() else REPO_ROOT / p
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def try_label(entry: Dict[str, Any], manifest: Optional[Dict[str, Any]] = None) -> str:
    """The label of one try (a job's try entry or an AttemptResult-like dict). Reads the manifest from
    result_path when it is not given."""
    if manifest is None and entry.get("verdict") == "UNCONFIRMED":
        manifest = _manifest(entry.get("result_path"))
    v = {k: entry.get(k) for k in ("execution_status", "verdict", "reason_code")}
    v.update(replay_facts(manifest))
    return outcome_label(v)


def strength(label: str) -> int:
    if label.startswith(CONFIRMED + " "):
        return 3
    if label == PENDING_REVIEW:
        return 2
    if label.startswith("no verdict"):
        return 0
    return 1


def ends_job(label: str) -> bool:
    """CONFIRMED (reviewed recipe) or pending review (unreviewed recipe) stops further tries."""
    return strength(label) >= 2


def pick_outcome(tries: List[Dict[str, Any]], labels: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
    """The strongest try: the first CONFIRMED, else the first pending-review try, else the last try with a
    verdict, else the last try."""
    if not tries:
        return None
    labels = labels if labels is not None else [t.get("label") or try_label(t) for t in tries]
    for level in (3, 2):
        for t, lab in zip(tries, labels):
            if strength(lab) == level:
                return t
    with_verdict = [t for t in tries if t.get("verdict") is not None]
    return with_verdict[-1] if with_verdict else tries[-1]
