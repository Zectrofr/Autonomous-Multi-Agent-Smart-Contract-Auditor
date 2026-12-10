"""Static feature extraction for the C1 baseline triage model.

Everything here is derived from columns Module A already produced in
data/findings.csv (contract, function, line, detector_id, severity, swc_id,
source). No source code is read, no analyzer is re-run: this is deliberately
cheap static metadata so C1 stays a baseline, not the contribution.

The feature list is intentionally small and readable. Each entry below has a
one line rationale so a teammate can see why it might predict exploitability on
this reentrancy focused corpus.

P4 additions (bottom of file): FindingEncoder and base_features build per-finding
features from the shared Finding record plus whitelisted pre-execution metadata.
"""

from __future__ import annotations

from typing import Dict, List, Optional

# The reentrancy detector family as Slither names it. reentrancy-eth is the
# ether-moving variant that actually lets a contract be drained; the others are
# weaker (unlimited-gas is frequently benign, benign/events are informational).
REENTRANCY_DETECTORS = {
    "reentrancy-eth",
    "reentrancy-no-eth",
    "reentrancy-benign",
    "reentrancy-events",
    "reentrancy-unlimited-gas",
}

# Severity to an ordinal rank. Higher means Slither thinks it matters more.
SEVERITY_RANK = {"High": 3, "Medium": 2, "Low": 1, "Info": 0}

# Cheap keyword test on the function name: functions that move value are the
# ones a reentrancy bug can actually drain. Matched case-insensitively as a
# substring, which is enough for this corpus (withdraw_balances_re_ent8, etc.).
VALUE_MOVING_KEYWORDS = (
    "withdraw",
    "claim",
    "cash",
    "redeem",
    "payout",
    "transfer",
    "send",
    "buy",
    "sell",
    "deposit",
)

# The feature vector column order. Kept as a module constant so the ranker and
# any reader use exactly the same ordering.
FEATURE_NAMES: List[str] = [
    "sev_rank",              # ordinal severity (High=3 .. Info=0)
    "is_high",               # 1 if severity is High
    "is_reentrancy_family",  # 1 if the detector is any reentrancy-* rule
    "is_reentrancy_eth",     # 1 if the detector is reentrancy-eth (drainable)
    "is_reentrancy_ugas",    # 1 if reentrancy-unlimited-gas (often benign)
    "is_swc107",             # 1 if the SWC id is SWC-107 (reentrancy)
    "func_moves_value",      # 1 if the function name looks value-moving
    "has_function",          # 1 if the finding is tied to a named function
]


def is_reentrancy_family(detector_id: str) -> bool:
    """True for any reentrancy-* detector."""
    return detector_id in REENTRANCY_DETECTORS or detector_id.startswith("reentrancy")


def _func_moves_value(function: str) -> int:
    name = (function or "").lower()
    return 1 if any(k in name for k in VALUE_MOVING_KEYWORDS) else 0


def extract_features(row: Dict[str, str]) -> List[float]:
    """Turn one findings.csv row (a dict) into a numeric feature vector.

    The order matches FEATURE_NAMES exactly.
    """
    detector = (row.get("detector_id") or "").strip()
    severity = (row.get("severity") or "").strip()
    swc = (row.get("swc_id") or "").strip()
    function = (row.get("function") or "").strip()

    return [
        float(SEVERITY_RANK.get(severity, 0)),
        1.0 if severity == "High" else 0.0,
        1.0 if is_reentrancy_family(detector) else 0.0,
        1.0 if detector == "reentrancy-eth" else 0.0,
        1.0 if detector == "reentrancy-unlimited-gas" else 0.0,
        1.0 if swc == "SWC-107" else 0.0,
        float(_func_moves_value(function)),
        1.0 if function else 0.0,
    ]


# ---------------------------------------------------------------------------
# P4 per-finding features for the C1 XGBoost ranker and the C2 metadata branch.
#
# Inputs are the shared Finding record plus optional pre-execution source / scanner
# metadata (one JSON object per finding). Nothing here reads labels, verdicts,
# attempts, traces or reference triggers; load_meta refuses any such field.
# ---------------------------------------------------------------------------

import math
import re
from collections import Counter

IMPACT_RANK = {"high": 3, "medium": 2, "low": 1, "informational": 0, "info": 0, "optimization": 0}
CONFIDENCE_RANK = {"high": 2, "medium": 1, "low": 0}
META_FIELDS = {"finding_id", "impact", "confidence", "solc_version", "source_lines", "function_visibility"}
SPECIAL_FUNCTIONS = ("constructor", "fallback", "receive")
PUBLIC_VISIBILITY = {"public", "external"}

BASE_FEATURE_NAMES: List[str] = [
    "impact_rank",          # scanner impact, ordinal (high=3 .. informational=0), -1 unknown
    "impact_missing",       # 1 if no impact was recorded
    "confidence_rank",      # scanner confidence, ordinal (high=2 .. low=0), -1 unknown
    "confidence_missing",   # 1 if no confidence was recorded
    "n_observations",       # scanner observations merged into this finding
    "n_rules",              # distinct scanner rules that reported it
    "span_lines",           # end_line - start_line + 1 (0 when unknown)
    "has_function",         # finding is tied to a named function
    "func_moves_value",     # function name looks value-moving
    "is_special_function",  # constructor / fallback / receive
    "is_public",            # visibility public / external (-1 unknown)
    "solc_minor",           # 0.x minor of the compiler (4 for 0.4.24), -1 unknown
    "log_source_lines",     # log1p of the source size in lines
    "log_family_sources",   # log1p of distinct sources in the finding's family (no labels used)
    "log_family_findings",  # log1p of findings in the family (no labels used)
]


def load_meta(records) -> Dict[str, dict]:
    """finding_id -> metadata. Refuses fields outside the pre-execution whitelist."""
    out = {}
    for record in records:
        extra = set(record) - META_FIELDS
        if extra:
            raise ValueError(f"Metadata field(s) {sorted(extra)} are not allowed: only pre-execution "
                             "fields may be features (no verdicts, attempts, traces or labels)")
        out[record["finding_id"]] = record
    return out


def solc_minor(version) -> float:
    match = re.search(r"0\.(\d+)", str(version or ""))
    return float(match.group(1)) if match else -1.0


def family_stats(findings: Dict[str, dict], source_families: Dict[str, str]) -> Dict[str, Dict[str, int]]:
    """Unlabeled family sizes: distinct sources and findings per family."""
    sources, counts = {}, Counter()
    for finding in findings.values():
        family = source_families.get(finding["source_id"])
        if family is None:
            continue
        sources.setdefault(family, set()).add(finding["source_id"])
        counts[family] += 1
    return {f: {"sources": len(s), "findings": counts[f]} for f, s in sources.items()}


def source_stats(findings: Dict[str, dict]) -> Dict[str, Dict[str, int]]:
    """Per-source sizes (1 source, its finding count): the stats a single-contract run can compute."""
    counts = Counter(f["source_id"] for f in findings.values())
    return {sid: {"sources": 1, "findings": n} for sid, n in counts.items()}


def stats_key(row: dict, findings: Dict[str, dict], stats_by: str) -> str:
    """Lookup key into family_stats (family_id) or source_stats (source_id) for one split row."""
    return row["family_id"] if stats_by == "family" else findings[row["finding_id"]]["source_id"]


def _rules(finding: dict) -> List[str]:
    return sorted({s["rule_id"] for s in finding["scanner"]})


def base_features(finding: dict, meta: Optional[dict] = None, family: Optional[dict] = None) -> List[float]:
    meta, family = meta or {}, family or {}
    location = finding["location"]
    impact = str(meta.get("impact") or "").lower()
    confidence = str(meta.get("confidence") or "").lower()
    function = str(location.get("function") or "")
    name = function.split("(")[0].lower()
    start, end = location.get("start_line"), location.get("end_line")
    span = end - start + 1 if isinstance(start, int) and isinstance(end, int) and end >= start else 0
    visibility = meta.get("function_visibility")
    lines = meta.get("source_lines")
    return [
        float(IMPACT_RANK.get(impact, -1)), 0.0 if impact else 1.0,
        float(CONFIDENCE_RANK.get(confidence, -1)), 0.0 if confidence else 1.0,
        float(len(finding["scanner"])), float(len(_rules(finding))),
        float(span), 1.0 if function else 0.0, float(_func_moves_value(function)),
        1.0 if name in SPECIAL_FUNCTIONS else 0.0,
        -1.0 if visibility is None else (1.0 if visibility in PUBLIC_VISIBILITY else 0.0),
        solc_minor(meta.get("solc_version")),
        math.log1p(lines) if isinstance(lines, int) and lines >= 0 else -1.0,
        math.log1p(family.get("sources", 0)), math.log1p(family.get("findings", 0)),
    ]


class FindingEncoder:
    """Base features plus one-hot scanner rule and category over a vocabulary fit on training findings only."""

    def __init__(self, min_count: int = 1, max_vocab: int = 64):
        self.min_count, self.max_vocab = min_count, max_vocab
        self.rules: List[str] = []
        self.categories: List[str] = []

    def fit(self, findings: List[dict]) -> "FindingEncoder":
        def vocab(counter):
            kept = [k for k, n in counter.most_common() if n >= self.min_count]
            return sorted(kept[: self.max_vocab])
        self.rules = vocab(Counter(r for f in findings for r in _rules(f)))
        self.categories = vocab(Counter(f["category"] for f in findings))
        return self

    def feature_names(self) -> List[str]:
        return (BASE_FEATURE_NAMES + [f"rule={r}" for r in self.rules] + ["rule=OTHER"]
                + [f"category={c}" for c in self.categories] + ["category=OTHER"])

    def transform(self, finding: dict, meta: Optional[dict] = None, family: Optional[dict] = None) -> List[float]:
        rules = set(_rules(finding))
        rule_vec = [1.0 if r in rules else 0.0 for r in self.rules] + [1.0 if rules - set(self.rules) else 0.0]
        cat = finding["category"]
        cat_vec = [1.0 if cat == c else 0.0 for c in self.categories] + [0.0 if cat in self.categories else 1.0]
        return base_features(finding, meta, family) + rule_vec + cat_vec

    def to_dict(self) -> dict:
        return {"min_count": self.min_count, "max_vocab": self.max_vocab,
                "rules": self.rules, "categories": self.categories}
