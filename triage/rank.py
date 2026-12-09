"""Legacy logistic baseline, suspended pending reviewed labels and family splits.

Stored scores are historical in-sample outputs, not generalization evidence.
XGBoost and a program-slice GNN remain required future comparisons.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import List


from triage.ground_truth import load_bug_lines, repo_root, solidifi_truth

FINDINGS_CSV = "data/findings.csv"
SCORES_CSV = "triage/scores.csv"
CORPUS_DIR = "auditor/corpus"


def load_findings(path: Path) -> List[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def train_model(findings: List[dict], bug_lines):
    """Refuse to train on benchmark line overlap or unresolved execution flags."""
    raise ValueError(
        "Training blocked: independently reviewed scoped labels and frozen family "
        "splits are required. Annotation overlap and failed attempts are not labels."
    )


def main() -> int:
    root = repo_root()
    findings = load_findings(root / FINDINGS_CSV)
    bug_lines = load_bug_lines(root / CORPUS_DIR)

    try:
        train_model(findings, bug_lines)
    except ValueError as exc:
        print(str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
