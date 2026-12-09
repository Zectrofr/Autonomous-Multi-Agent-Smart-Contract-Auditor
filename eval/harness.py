"""Read-only legacy inventory and independent-label metric primitives.

No proposed execution interface is consumed before joint approval. The CLI
never trains a model, joins by contract name, or overwrites historical reports.
"""
from __future__ import annotations
import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from triage.ground_truth import repo_root

@dataclass(frozen=True)
class Metrics:
    total: int
    known: int
    unknown: int
    abstentions: int
    tp: int
    fp: int
    fn: int
    tn: int
    known_abstentions: int

    @property
    def precision(self) -> Optional[float]:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self) -> Optional[float]:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None

    @property
    def label_coverage(self) -> Optional[float]:
        return self.known / self.total if self.total else None

    def false_positive_rate(self, *, negative_universe_reviewed: bool = False) -> Optional[float]:
        if not negative_universe_reviewed or self.known_abstentions or not self.fp + self.tn:
            return None
        return self.fp / (self.fp + self.tn)

def prediction_metrics(truths, predictions) -> Metrics:
    """Callers supply independent scoped labels: 0/1/None; predictions bool/None.

    Unknowns remain in total/coverage. Positive abstentions remain in the recall
    denominator. Negative abstentions are never true negatives. This function
    calculates metrics; it cannot establish the provenance of supplied labels.
    """
    truths, predictions = list(truths), list(predictions)
    if len(truths) != len(predictions):
        raise ValueError("truth and prediction lengths differ")
    tp = fp = fn = tn = unknown = abstentions = known_abstentions = 0
    for truth, pred in zip(truths, predictions):
        if truth is not None and (type(truth) is not int or truth not in (0, 1)):
            raise ValueError("truth must be independent 0, 1, or None")
        if pred is not None and type(pred) is not bool:
            raise ValueError("prediction must be bool or None")
        abstentions += pred is None
        if truth is None:
            unknown += 1
            continue
        known_abstentions += pred is None
        if truth == 1:
            tp += pred is True
            fn += pred is not True
        else:
            fp += pred is True
            tn += pred is False
    return Metrics(len(truths), len(truths) - unknown, unknown, abstentions,
                   tp, fp, fn, tn, known_abstentions)

def top_k_summary(truths, k: int) -> dict:
    """Already-ranked candidate pool; report unknowns in K, not invented negatives."""
    truths = list(truths)
    prediction_metrics(truths, [False] * len(truths))
    if type(k) is not int or k <= 0:
        raise ValueError("k must be a positive integer")
    selected = truths[:k]
    positives = sum(t == 1 for t in selected)
    unknown = sum(t is None for t in selected)
    known = len(selected) - unknown
    total_positive = sum(t == 1 for t in truths)
    return {
        "requested_k": k, "selected": len(selected), "unknown": unknown,
        "label_coverage": known / len(selected) if selected else None,
        "labeled_subset_precision": positives / known if known else None,
        "precision_lower_bound": positives / len(selected) if selected else None,
        "precision_upper_bound": (positives + unknown) / len(selected) if selected else None,
        "recall_known_candidate_pool": positives / total_positive if total_positive else None,
        "end_to_end_recall": None,
    }

def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))

def legacy_inventory(findings: list[dict], labels: list[dict]) -> dict:
    """Preserve every row; infer no finding join, attempt status or confirmation."""
    flags = [str(row.get("confirmed", "")).strip().lower() for row in labels]
    return {
        "status": "BLOCKED_INDEPENDENT_LABELS_AND_APPROVED_INTERFACES",
        "legacy_findings": len(findings),
        "unlabeled_findings": len(findings),
        "legacy_execution_rows": len(labels),
        "legacy_reported_true": flags.count("true"),
        "legacy_reported_false": flags.count("false"),
        "legacy_invalid_flags": sum(f not in ("true", "false") for f in flags),
        "eligible_training_labels": 0,
        "verified_confirmations": None,
        "precision": None, "recall": None, "false_positive_rate": None,
        "reason": "Legacy records lack finding/attempt IDs, independent review and replay evidence. "
                  "True flags are unverified claims; false flags are unresolved, not negatives. "
                  "Reference fixtures are not autonomous results. Stored scores are in-sample.",
    }

def main() -> int:
    root = repo_root()
    print(json.dumps(legacy_inventory(read_csv(root / "data/findings.csv"),
                                     read_csv(root / "data/labels.csv")), indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
