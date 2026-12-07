"""TEMPORARY P3 STOPGAP ADAPTER: to be replaced by Member 2's scanner (auditor/)
and ranker (triage/) through the shared Finding / RankedCandidate records.

Named heuristic ordering of findings (P3 cold start). NOT a trained model.

Until reviewed labels exist (spec p.8, "Cold start"), candidates are ordered
by a fixed, documented rule over the scanner's own impact and confidence:

    score = IMPACT[impact] * CONFIDENCE[confidence]

Fixture-seed findings carry no scanner opinion and get SEED_SCORE. The score
is an ordering key only: it is not a probability and was not fitted to data.
Ties break by finding_id so the order is deterministic.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

MODEL_ID = "heuristic:slither-impact-confidence-v1"
SCORE_SEMANTICS = ("heuristic ordering key = impact weight x confidence weight from the scanner; "
                   "not a probability, not calibrated, not a trained model")
IMPACT = {"High": 1.0, "Medium": 0.6, "Low": 0.3, "Informational": 0.1, "Optimization": 0.05}
CONFIDENCE = {"High": 1.0, "Medium": 0.8, "Low": 0.5}
SEED_SCORE = 0.5


def score(finding: Dict[str, Any]) -> float:
    sc = finding["scanner"]
    if sc.get("name") == "fixture-seed":
        return SEED_SCORE
    return round(IMPACT.get(sc.get("impact"), 0.0) * CONFIDENCE.get(sc.get("confidence"), 0.0), 4)


def order(findings: List[Dict[str, Any]]) -> List[Tuple[Dict[str, Any], float]]:
    scored = [(f, score(f)) for f in findings]
    scored.sort(key=lambda fs: (-fs[1], fs[0]["finding_id"]))
    return scored
