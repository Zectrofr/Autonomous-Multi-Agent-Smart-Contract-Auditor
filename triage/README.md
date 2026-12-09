# triage/ - Module C1 baseline triage (model-only)

**Current implementation:** `triage.rank` refuses legacy training until reviewed
labels and frozen family splits exist. The historical description below does
not describe its current execution behavior. Use the offline severity/random
policies documented in [ranking-baselines](../docs/member2/ranking-baselines.md)
for evidence-bound Finding packages. XGBoost and the program-slice GNN remain
required future comparisons; baseline scores are not exploitability probabilities.

C1 is the yardstick the gap experiment compares against. It scores every finding
in `data/findings.csv` for exploitability using only cheap static metadata, so
the F harness has a model-only ranking to hold up against model-plus-execution.

## Run

```
python -m triage.rank
```

Writes `triage/scores.csv`: every finding plus a `c1_score` column (probability
of being a true, exploitable finding).

## What it is

- `features.py` - the eight static features, each with a one line rationale
  (severity, reentrancy-family flags, SWC-107, a value-moving function name
  test, and whether the finding is tied to a named function). Derived only from
  columns Module A already produced. No source is read, no analyzer re-run.
- `ground_truth.py` - Module A's SolidiFI rule: a finding on a bug-injected line
  (from `auditor/corpus/*.labels.json`) is a true positive. Used to train C1 and
  as the fallback truth in the harness.
- `rank.py` - trains a small logistic regression (`train_model`, reused by the
  harness) and writes the scores.

## Honesty

This is a baseline, not the contribution. A handful of documented features and a
linear model. Scores are in-sample; C1 only needs to rank findings by static
plausibility, and it is not reported as a generalization result.

## P4.3 rankers (C1 XGBoost, C2 slice GNN)

- `ml_data.py` - shared inputs, label policy (only APPROVED POSITIVE / NEGATIVE_SCOPE
  labels; unknowns stay unknown), family-split join, label-sufficiency guard and
  metrics (PR-AUC on the labeled subset, precision@k with unknowns disclosed, recall@k).
- `features.py` - `FindingEncoder` / `base_features`: per-finding features from the
  shared Finding record plus whitelisted pre-execution metadata.
- `train_xgb.py` - `python -m triage.train_xgb ...`, seeded, single-threaded, with
  random and scanner-severity orderings on the same pools.
- `gnn/slice_graph.py` - finding-centred slice graphs from a Slither analysis
  (typed control / data / call edges, unresolved-call, delegatecall, storage-alias
  and truncation flags). `gnn/model.py`, `gnn/train_gnn.py` - small RGCN ranker,
  same splits and metrics, metadata fallback for missing slices.

Dependencies: `triage/requirements-ml.txt`. Scores are ranking scores, not probabilities.
