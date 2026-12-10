# P4.3c first trained rankers (C1 XGBoost, C2 slice GNN): handoff (branch `blockchain/p43-first-training`)

Owner: Member 1. From `main` at `e584b43`, rebased onto `origin/main` after PR #36 (e2e-defaults) merged. Models and
inputs are kept outside git under `C:/MajorProject/AMASCA/artifacts/models/p43c-first-20261210/` (gitignored).

## What was run
    python -m triage.p43_train --run-id p43c-first-20261210 --epochs 30 --boot 1000 --seeds 0 1 2
(worktree checkout, `.venv` Python 3.11.15, below-normal priority, 4 threads; wall time 3,338 s). The training code
commit in the manifest is `10b9bc4` (the pre-rebase hash of the first commit on this branch; the training code did not
change in the rebase).

Inputs (read only): P4.3b labels `C:/MajorProject/corpus/scan-bench/labels/` (findings 43,518; labels 43,037),
the bench scan `scan-bench/` and, for the 34 sources it holds, the main scan `scan/` (raw Slither JSON only),
`corpus/index.jsonl` (line counts), `data/splits/p4-splits.json`. Label sources `verifier,benchmark` (verifier
labels: 0 records exist). sha256 of every input is in the manifest:
findings `378f24fd...`, labels `9de49926...`, labels-meta `d0c67e77...`, source-families `39ae4b30...`,
splits `d0c54fe8...`, built meta `f0f54b0f...`, built graphs `e64416e4...`.

## Settings
| setting | ml_data mode | negatives (0) | train pos / neg | validation pos / neg | test pos / neg | trained |
|---|---|---|---|---|---|---|
| unmatched_as_0 | `all` | every BENCHMARK_UNMATCHED finding | 4,325 / 24,632 | 682 / 5,405 | 928 / 7,065 | yes |
| unmatched_excluded | `exclude` | only verifier NEGATIVE_SCOPE; there are none | 4,325 / 0 | 682 / 0 | 928 / 0 | **no** (guard: train needs both classes) |
| unmatched_annotated_types (extra) | `annotated-types` | BENCHMARK_UNMATCHED whose detector maps to a type annotated on that source | 4,325 / 48 | 682 / 11 | 928 / 37 | yes |

unmatched_excluded has no negatives in any split. PR-AUC and precision cannot be computed there, and no model can be
trained. What can be computed is recall@k of the positives over the full pool, with BENCHMARK_UNMATCHED rows kept as
unknown. That table uses the models trained in unmatched_as_0 and is labelled "evaluation only". Its recall values
match unmatched_as_0 because the positives and the pool are the same. unmatched_annotated_types is an extra setting: its
negatives are few (48 in train), and random / severity already reach PR-AUC 0.96 to 0.99 there, so it says little.

Rows never used as labels: 481 findings without a line span (one per scanned source) stay in the pools as unknown.
`check_no_test_leak` ran in every `assemble`: no train or validation row belongs to a family outside its split. All
Curated and the TEST SolidiFI families are in the test pools only.

## Features (identical at training and pipeline time)
C1: `FindingEncoder` (vocabulary fit on train findings) = base features + scanner-rule / category one-hot. Metadata
from the Slither detector record (impact, confidence), the compiler version from the scan result, the source line count
(the corpus index rule). Size statistics are the finding's **own source** (`stats_by="source"`: 1 source, its finding
count) instead of family sizes, because a single-contract pipeline run cannot know family sizes. No label, split or
family value is a feature. XGBoost: grid of 4 (depth 2/4 x 100/300 trees) chosen on validation PR-AUC per seed,
subsample = colsample = 0.8 (so seeds differ), `n_jobs=4`.
C2: `SliceGNN` (2 RGCN layers, hidden 32, 30 epochs, best epoch on validation PR-AUC) on approximate slices, with the
**same C1 feature vector** as its metadata branch (C2 = C1 inputs + slice graph).

## Slice graphs from the kept Slither JSON (`triage/gnn/json_slice.py`)
The scanner keeps only detector JSON, not the CFG. Nodes are the distinct `node` elements that any detector reported
in a function. Control edges link consecutive nodes in source order. Data edges come from assignment / mention and
state variables. Call edges come from `name(` mentions. Node ops / types / flags come from fixed expression patterns,
and identifiers are never features. The format is the same as `build_slice`. The graphs are small: 10,795 of 24,106
extracted graphs have 1 node, and none had a data edge in practice.

Metadata fallback (`extraction_failed`, scored by the metadata branch). Reasons over all 43,518 findings: not inside a
function (contract / variable / pragma level) 15,955; the function has no node in the JSON 3,457; extracted 24,106.

| split | findings | graph extracted | metadata fallback |
|---|---|---|---|
| train (SolidiFI) | 29,199 | 16,606 | 12,593 |
| validation (SolidiFI) | 6,134 | 3,227 | 2,907 |
| test | 8,185 | 4,273 | 3,912 |
| - test SolidiFI | 6,081 | 3,309 | 2,772 |
| - test Curated | 2,104 | 964 | 1,140 |

## Metrics
Cells: mean ± std over the 3 seeds (severity has one ordering) [95% interval: 1,000 family resamples with replacement
within the pool, the same resamples for every method, 2.5 / 97.5 percentiles of the seed-mean]. PR-AUC = average
precision over labeled rows. precision@k = positives / labeled rows in the top k. Unknown rows (no line span, or
excluded unmatched) are disclosed per table and never counted as negative. recall@k = share of all positives in the
top k. Ties are broken by finding_id. Validation selected the grid point / epoch, so validation numbers are optimistic.
Random = 3 seeded orders. Severity = `triage.ml_data.baseline_scores` scanner-severity (impact*10 + confidence).
Model selection by seed: XGB params seed 0 depth 2 / 100 trees, seeds 1-2 depth 4 / 100. GNN best epoch 0 / 12 / 5
(unmatched_as_0); 2 / 1 / 7 (annotated_types).

### Setting unmatched_as_0 (main result)

**validation**: pool 6134 findings, 40 families, 682 positive / 5405 negative / 47 unknown; 1000 family resamples

| method | pr_auc | precision@10 | precision@25 | precision@50 | precision@100 | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|---|---|---|---|---|
| C1_xgboost | 0.893 ± 0.002 [0.830, 0.949] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [0.980, 1.000] | 0.993 ± 0.005 [0.957, 1.000] | 0.015 ± 0.000 [0.011, 0.020] | 0.037 ± 0.000 [0.028, 0.051] | 0.073 ± 0.000 [0.055, 0.101] | 0.146 ± 0.001 [0.109, 0.202] |
| C2_slice_gnn | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.015 ± 0.000 [0.011, 0.020] | 0.037 ± 0.000 [0.028, 0.051] | 0.073 ± 0.000 [0.055, 0.101] | 0.147 ± 0.000 [0.110, 0.202] |
| random | 0.112 ± 0.001 [0.077, 0.157] | 0.141 ± 0.058 [0.033, 0.267] | 0.096 ± 0.017 [0.040, 0.187] | 0.109 ± 0.019 [0.054, 0.182] | 0.109 ± 0.014 [0.058, 0.167] | 0.002 ± 0.001 [0.000, 0.004] | 0.003 ± 0.001 [0.002, 0.006] | 0.008 ± 0.001 [0.004, 0.012] | 0.016 ± 0.002 [0.010, 0.022] |
| severity | 0.224 [0.170, 0.307] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.010] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.001] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost": 0, "C2_slice_gnn": 0, "random": 1.67, "severity": 0}

**test**: pool 8185 findings, 148 families, 928 positive / 7065 negative / 192 unknown; 1000 family resamples

| method | pr_auc | precision@10 | precision@25 | precision@50 | precision@100 | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|---|---|---|---|---|
| C1_xgboost | 0.891 ± 0.015 [0.812, 0.942] | 1.000 ± 0.000 [0.733, 1.000] | 1.000 ± 0.000 [0.827, 1.000] | 0.973 ± 0.019 [0.880, 1.000] | 0.970 ± 0.000 [0.903, 1.000] | 0.011 ± 0.000 [0.007, 0.015] | 0.027 ± 0.000 [0.019, 0.037] | 0.052 ± 0.001 [0.039, 0.074] | 0.105 ± 0.000 [0.078, 0.150] |
| C2_slice_gnn | 0.969 ± 0.011 [0.942, 0.987] | 1.000 ± 0.000 [0.933, 1.000] | 0.987 ± 0.019 [0.947, 1.000] | 0.987 ± 0.009 [0.960, 1.000] | 0.990 ± 0.008 [0.973, 1.000] | 0.011 ± 0.000 [0.008, 0.015] | 0.027 ± 0.001 [0.020, 0.038] | 0.053 ± 0.001 [0.040, 0.076] | 0.107 ± 0.001 [0.080, 0.151] |
| random | 0.118 ± 0.001 [0.088, 0.152] | 0.141 ± 0.100 [0.000, 0.300] | 0.082 ± 0.002 [0.014, 0.168] | 0.104 ± 0.018 [0.042, 0.177] | 0.090 ± 0.009 [0.056, 0.141] | 0.001 ± 0.001 [0.000, 0.003] | 0.002 ± 0.000 [0.000, 0.004] | 0.005 ± 0.001 [0.002, 0.009] | 0.009 ± 0.001 [0.006, 0.014] |
| severity | 0.329 [0.250, 0.437] | 0.000 [0.000, 0.000] | 0.040 [0.000, 0.120] | 0.040 [0.000, 0.100] | 0.020 [0.000, 0.050] | 0.000 [0.000, 0.000] | 0.001 [0.000, 0.003] | 0.002 [0.000, 0.006] | 0.002 [0.000, 0.006] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost": 0, "C2_slice_gnn": 0, "random": 3.67, "severity": 0}

**test_solidifi**: pool 6081 findings, 44 families, 820 positive / 5207 negative / 54 unknown; 1000 family resamples

| method | pr_auc | precision@10 | precision@25 | precision@50 | precision@100 | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|---|---|---|---|---|
| C1_xgboost | 0.957 ± 0.004 [0.912, 0.985] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.012 ± 0.000 [0.010, 0.017] | 0.030 ± 0.000 [0.024, 0.042] | 0.061 ± 0.000 [0.048, 0.084] | 0.122 ± 0.000 [0.095, 0.168] |
| C2_slice_gnn | 0.999 ± 0.001 [0.998, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.012 ± 0.000 [0.010, 0.017] | 0.030 ± 0.000 [0.024, 0.042] | 0.061 ± 0.000 [0.048, 0.084] | 0.122 ± 0.000 [0.095, 0.168] |
| random | 0.137 ± 0.003 [0.098, 0.180] | 0.100 ± 0.141 [0.000, 0.200] | 0.097 ± 0.052 [0.027, 0.188] | 0.116 ± 0.019 [0.047, 0.199] | 0.122 ± 0.008 [0.067, 0.197] | 0.001 ± 0.002 [0.000, 0.002] | 0.003 ± 0.002 [0.001, 0.005] | 0.007 ± 0.001 [0.003, 0.011] | 0.015 ± 0.001 [0.010, 0.021] |
| severity | 0.351 [0.250, 0.486] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.100] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.011] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost": 0, "C2_slice_gnn": 0, "random": 1.67, "severity": 0}

**test_curated**: pool 2104 findings, 104 families, 108 positive / 1858 negative / 138 unknown; 1000 family resamples

| method | pr_auc | precision@10 | precision@25 | precision@50 | precision@100 | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|---|---|---|---|---|
| C1_xgboost | 0.720 ± 0.037 [0.566, 0.880] | 0.700 ± 0.000 [0.366, 1.000] | 0.733 ± 0.207 [0.507, 0.920] | 0.700 ± 0.057 [0.433, 0.920] | 0.787 ± 0.009 [0.577, 0.920] | 0.065 ± 0.000 [0.032, 0.101] | 0.170 ± 0.048 [0.120, 0.235] | 0.324 ± 0.026 [0.195, 0.467] | 0.728 ± 0.009 [0.527, 0.861] |
| C2_slice_gnn | 0.742 ± 0.077 [0.640, 0.841] | 1.000 ± 0.000 [0.833, 1.000] | 0.880 ± 0.098 [0.667, 0.987] | 0.733 ± 0.175 [0.593, 0.900] | 0.720 ± 0.051 [0.587, 0.837] | 0.093 ± 0.000 [0.069, 0.115] | 0.204 ± 0.023 [0.148, 0.255] | 0.340 ± 0.081 [0.245, 0.496] | 0.667 ± 0.047 [0.506, 0.810] |
| random | 0.060 ± 0.002 [0.044, 0.088] | 0.107 ± 0.091 [0.000, 0.211] | 0.072 ± 0.041 [0.014, 0.138] | 0.072 ± 0.022 [0.028, 0.124] | 0.061 ± 0.006 [0.036, 0.096] | 0.009 ± 0.008 [0.000, 0.018] | 0.015 ± 0.009 [0.003, 0.030] | 0.031 ± 0.009 [0.012, 0.055] | 0.052 ± 0.004 [0.033, 0.082] |
| severity | 0.281 [0.216, 0.356] | 0.200 [0.000, 0.400] | 0.080 [0.000, 0.200] | 0.040 [0.000, 0.140] | 0.120 [0.050, 0.240] | 0.019 [0.000, 0.040] | 0.019 [0.000, 0.047] | 0.019 [0.000, 0.064] | 0.111 [0.042, 0.253] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost": 0, "C2_slice_gnn": 0, "random": 7.0, "severity": 0}


### Setting unmatched_excluded: evaluation only (recall of positives; models from unmatched_as_0)

**validation**: pool 6134 findings, 40 families, 682 positive / 0 negative / 5452 unknown; 1000 family resamples

| method | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|
| C1_xgboost(unmatched_as_0) | 0.015 ± 0.000 [0.011, 0.020] | 0.037 ± 0.000 [0.028, 0.051] | 0.073 ± 0.000 [0.055, 0.101] | 0.146 ± 0.001 [0.109, 0.202] |
| C2_slice_gnn(unmatched_as_0) | 0.015 ± 0.000 [0.011, 0.020] | 0.037 ± 0.000 [0.028, 0.051] | 0.073 ± 0.000 [0.055, 0.101] | 0.147 ± 0.000 [0.110, 0.202] |
| random | 0.002 ± 0.001 [0.000, 0.004] | 0.003 ± 0.001 [0.002, 0.006] | 0.008 ± 0.001 [0.004, 0.012] | 0.016 ± 0.002 [0.010, 0.022] |
| severity | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.001] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost(unmatched_as_0)": 0.67, "C2_slice_gnn(unmatched_as_0)": 0, "random": 89.33, "severity": 100.0}

**test**: pool 8185 findings, 148 families, 928 positive / 0 negative / 7257 unknown; 1000 family resamples

| method | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|
| C1_xgboost(unmatched_as_0) | 0.011 ± 0.000 [0.007, 0.015] | 0.027 ± 0.000 [0.019, 0.037] | 0.052 ± 0.001 [0.039, 0.074] | 0.105 ± 0.000 [0.078, 0.150] |
| C2_slice_gnn(unmatched_as_0) | 0.011 ± 0.000 [0.008, 0.015] | 0.027 ± 0.001 [0.020, 0.038] | 0.053 ± 0.001 [0.040, 0.076] | 0.107 ± 0.001 [0.080, 0.151] |
| random | 0.001 ± 0.001 [0.000, 0.003] | 0.002 ± 0.000 [0.000, 0.004] | 0.005 ± 0.001 [0.002, 0.009] | 0.009 ± 0.001 [0.006, 0.014] |
| severity | 0.000 [0.000, 0.000] | 0.001 [0.000, 0.003] | 0.002 [0.000, 0.006] | 0.002 [0.000, 0.006] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost(unmatched_as_0)": 3.0, "C2_slice_gnn(unmatched_as_0)": 1.0, "random": 91.33, "severity": 98.0}

**test_solidifi**: pool 6081 findings, 44 families, 820 positive / 0 negative / 5261 unknown; 1000 family resamples

| method | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|
| C1_xgboost(unmatched_as_0) | 0.012 ± 0.000 [0.010, 0.017] | 0.030 ± 0.000 [0.024, 0.042] | 0.061 ± 0.000 [0.048, 0.084] | 0.122 ± 0.000 [0.095, 0.168] |
| C2_slice_gnn(unmatched_as_0) | 0.012 ± 0.000 [0.010, 0.017] | 0.030 ± 0.000 [0.024, 0.042] | 0.061 ± 0.000 [0.048, 0.084] | 0.122 ± 0.000 [0.095, 0.168] |
| random | 0.001 ± 0.002 [0.000, 0.002] | 0.003 ± 0.002 [0.001, 0.005] | 0.007 ± 0.001 [0.003, 0.011] | 0.015 ± 0.001 [0.010, 0.021] |
| severity | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.011] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost(unmatched_as_0)": 0, "C2_slice_gnn(unmatched_as_0)": 0, "random": 88.0, "severity": 100.0}

**test_curated**: pool 2104 findings, 104 families, 108 positive / 0 negative / 1996 unknown; 1000 family resamples

| method | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|
| C1_xgboost(unmatched_as_0) | 0.065 ± 0.000 [0.032, 0.101] | 0.170 ± 0.048 [0.120, 0.235] | 0.324 ± 0.026 [0.195, 0.467] | 0.728 ± 0.009 [0.527, 0.861] |
| C2_slice_gnn(unmatched_as_0) | 0.093 ± 0.000 [0.069, 0.115] | 0.204 ± 0.023 [0.148, 0.255] | 0.340 ± 0.081 [0.245, 0.496] | 0.667 ± 0.047 [0.506, 0.810] |
| random | 0.009 ± 0.008 [0.000, 0.018] | 0.015 ± 0.009 [0.003, 0.030] | 0.031 ± 0.009 [0.012, 0.055] | 0.052 ± 0.004 [0.033, 0.082] |
| severity | 0.019 [0.000, 0.040] | 0.019 [0.000, 0.047] | 0.019 [0.000, 0.064] | 0.111 [0.042, 0.253] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost(unmatched_as_0)": 21.33, "C2_slice_gnn(unmatched_as_0)": 28.0, "random": 94.33, "severity": 88.0}


### Setting unmatched_annotated_types (extra, few negatives)

**validation**: pool 6134 findings, 40 families, 682 positive / 11 negative / 5441 unknown; 1000 family resamples

| method | pr_auc | precision@10 | precision@25 | precision@50 | precision@100 | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|---|---|---|---|---|
| C1_xgboost | 0.996 ± 0.000 [0.990, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.007 ± 0.000 [0.000, 0.018] | 0.007 ± 0.000 [0.000, 0.027] | 0.012 ± 0.003 [0.000, 0.040] | 0.020 ± 0.005 [0.000, 0.059] |
| C2_slice_gnn | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.015 ± 0.000 [0.011, 0.020] | 0.037 ± 0.000 [0.028, 0.051] | 0.073 ± 0.000 [0.055, 0.101] | 0.147 ± 0.000 [0.110, 0.201] |
| random | 0.986 ± 0.004 [0.972, 0.997] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [0.979, 1.000] | 0.002 ± 0.001 [0.000, 0.004] | 0.003 ± 0.001 [0.002, 0.006] | 0.008 ± 0.001 [0.004, 0.012] | 0.016 ± 0.002 [0.010, 0.022] |
| severity | 0.985 [0.963, 0.999] | n/a | n/a | n/a | n/a | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.001] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost": 86.33, "C2_slice_gnn": 0, "random": 89.33, "severity": 100.0}

**test**: pool 8185 findings, 148 families, 928 positive / 37 negative / 7220 unknown; 1000 family resamples

| method | pr_auc | precision@10 | precision@25 | precision@50 | precision@100 | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|---|---|---|---|---|
| C1_xgboost | 0.989 ± 0.001 [0.975, 0.999] | 0.811 ± 0.016 [0.800, 1.000] | 0.943 ± 0.007 [0.800, 1.000] | 0.950 ± 0.004 [0.822, 1.000] | 0.954 ± 0.005 [0.864, 1.000] | 0.005 ± 0.001 [0.000, 0.012] | 0.018 ± 0.002 [0.002, 0.028] | 0.021 ± 0.002 [0.005, 0.043] | 0.023 ± 0.002 [0.008, 0.052] |
| C2_slice_gnn | 0.993 ± 0.001 [0.983, 0.999] | 1.000 ± 0.000 [0.933, 1.000] | 0.972 ± 0.020 [0.940, 1.000] | 0.979 ± 0.001 [0.938, 1.000] | 0.990 ± 0.000 [0.968, 1.000] | 0.009 ± 0.001 [0.007, 0.015] | 0.024 ± 0.001 [0.018, 0.036] | 0.051 ± 0.002 [0.038, 0.073] | 0.104 ± 0.002 [0.078, 0.149] |
| random | 0.959 ± 0.007 [0.902, 0.991] | 0.667 ± 0.471 [0.500, 1.000] | 0.889 ± 0.157 [0.500, 1.000] | 0.944 ± 0.079 [0.800, 1.000] | 0.896 ± 0.010 [0.750, 1.000] | 0.001 ± 0.001 [0.000, 0.003] | 0.002 ± 0.000 [0.000, 0.004] | 0.005 ± 0.001 [0.002, 0.009] | 0.009 ± 0.001 [0.006, 0.014] |
| severity | 0.970 [0.932, 0.989] | n/a | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 0.001 [0.000, 0.003] | 0.002 [0.000, 0.006] | 0.002 [0.000, 0.006] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost": 78.0, "C2_slice_gnn": 2.33, "random": 90.33, "severity": 98.0}

**test_solidifi**: pool 6081 findings, 44 families, 820 positive / 9 negative / 5252 unknown; 1000 family resamples

| method | pr_auc | precision@10 | precision@25 | precision@50 | precision@100 | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|---|---|---|---|---|
| C1_xgboost | 0.991 ± 0.000 [0.977, 1.000] | 0.856 ± 0.031 [0.800, 1.000] | 0.943 ± 0.007 [0.800, 1.000] | 0.950 ± 0.004 [0.814, 1.000] | 0.954 ± 0.005 [0.864, 1.000] | 0.008 ± 0.002 [0.001, 0.015] | 0.020 ± 0.002 [0.004, 0.033] | 0.024 ± 0.002 [0.005, 0.050] | 0.026 ± 0.003 [0.009, 0.061] |
| C2_slice_gnn | 0.994 ± 0.001 [0.982, 1.000] | 0.933 ± 0.047 [0.800, 1.000] | 0.960 ± 0.000 [0.880, 1.000] | 0.980 ± 0.000 [0.940, 1.000] | 0.990 ± 0.000 [0.970, 1.000] | 0.011 ± 0.001 [0.009, 0.016] | 0.029 ± 0.000 [0.022, 0.041] | 0.060 ± 0.000 [0.046, 0.083] | 0.121 ± 0.000 [0.094, 0.167] |
| random | 0.991 ± 0.003 [0.975, 0.999] | 1.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.001 ± 0.002 [0.000, 0.002] | 0.003 ± 0.002 [0.001, 0.005] | 0.007 ± 0.001 [0.003, 0.011] | 0.015 ± 0.001 [0.010, 0.021] |
| severity | 0.995 [0.983, 1.000] | n/a | n/a | n/a | n/a | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.011] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost": 78.0, "C2_slice_gnn": 0, "random": 88.0, "severity": 100.0}

**test_curated**: pool 2104 findings, 104 families, 108 positive / 28 negative / 1968 unknown; 1000 family resamples

| method | pr_auc | precision@10 | precision@25 | precision@50 | precision@100 | recall@10 | recall@25 | recall@50 | recall@100 |
|---|---|---|---|---|---|---|---|---|---|
| C1_xgboost | 0.971 ± 0.003 [0.929, 0.994] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.031 ± 0.022 [0.000, 0.065] | 0.037 ± 0.026 [0.000, 0.100] | 0.049 ± 0.009 [0.006, 0.126] | 0.049 ± 0.009 [0.010, 0.217] |
| C2_slice_gnn | 0.985 ± 0.002 [0.968, 0.996] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.996 ± 0.006 [0.982, 1.000] | 0.080 ± 0.009 [0.059, 0.114] | 0.216 ± 0.012 [0.165, 0.282] | 0.432 ± 0.004 [0.344, 0.541] | 0.660 ± 0.081 [0.566, 0.760] |
| random | 0.803 ± 0.012 [0.616, 0.952] | 0.750 ± 0.250 [0.000, 1.000] | 0.750 ± 0.204 [0.250, 1.000] | 0.822 ± 0.137 [0.500, 1.000] | 0.813 ± 0.046 [0.583, 1.000] | 0.009 ± 0.008 [0.000, 0.018] | 0.015 ± 0.009 [0.003, 0.030] | 0.031 ± 0.009 [0.012, 0.055] | 0.052 ± 0.004 [0.033, 0.082] |
| severity | 0.859 [0.746, 0.950] | 1.000 [1.000, 1.000] | 1.000 [0.333, 1.000] | 0.500 [0.000, 1.000] | 0.750 [0.454, 0.950] | 0.019 [0.000, 0.040] | 0.019 [0.000, 0.047] | 0.019 [0.000, 0.064] | 0.111 [0.042, 0.253] |

max mean unknown rows in a top-k (k<=100): {"C1_xgboost": 94.67, "C2_slice_gnn": 28.33, "random": 93.0, "severity": 84.0}

### Reading the numbers (unmatched_as_0)
- Both trained rankers beat the severity and random baselines on every pool, and the family-bootstrap intervals do
  not overlap the baselines' intervals for PR-AUC. Test PR-AUC: C1 0.891 [0.812, 0.942], C2 0.969 [0.942, 0.987],
  severity 0.329 [0.250, 0.437], random 0.118 [0.088, 0.152].
- On **Curated**, the test set with no SolidiFI-style injections, the gap is smaller and the intervals of C1
  (0.720 [0.566, 0.880]) and C2 (0.742 [0.640, 0.841]) overlap. C2 is not shown to be better than C1 there.
- SolidiFI test scores near 1.0 (C2 0.999) are expected to be optimistic. SolidiFI injects one bug type per file into
  a small set of base contracts. Variants of one base contract below the 0.8 Jaccard threshold can sit in different
  splits (P4.3b limitation), and the injected snippets have a fixed shape. That shape is what a slice can recognise.
- recall@100 is bounded by k / positives (100 / 928 on test), so small values on the large pools are expected.

## Models (`C:/MajorProject/AMASCA/artifacts/models/p43c-first-20261210/`)
- `manifest.json`: schema `amasca.p43-models/v1`, input sha256, label counts and reports per setting, seeds,
  settings, all metrics, versions (python 3.11.15, numpy 2.4.6, xgboost 3.2.0, torch 2.15.0+cpu, torch_geometric
  2.8.1), model file sha256, `pipeline_model`.
- `unmatched_as_0/{xgb,gnn}/model-seed{0,1,2}.{json,pt}` + `scores-seed*.jsonl` + `report.json`; same for
  `unmatched_annotated_types/`. `inputs/meta.jsonl`, `inputs/graphs.jsonl.gz`.
- Pipeline model: `unmatched_as_0/xgb/model-seed0.json`, sha256 `2b4566c2c2fc87c0...cd0`.

## Pipeline integration
- Rule (`triage.p43_train.find_pipeline_model`): among `<artifacts>/models/*/manifest.json` with schema
  `amasca.p43-models/v1` and a `pipeline_model` whose file exists, take the latest `created_utc` (ties: larger run_id).
  The training run writes `pipeline_model` = setting unmatched_as_0, C1 XGBoost, seed 0. `--xgb-dir` takes a manifest
  or its directory. The lookup follows `--artifacts-root`. With no manifest, the severity baseline is used as before.
- Features at pipeline time: each Slither finding is re-derived from its detector record with the P4.2 scanner rule
  (`data.p4_scan._findings`: anchor, category, line rule) plus the same metadata. Recipe-declared seeds have no
  detector and are encoded as they are, without scanner metadata. A model file whose sha256 differs from the manifest
  is refused.
- `report.json` / `report.md` name the model (`xgboost-ranker:v1 (<run_id>/<setting>/seed<S>)`), the manifest path,
  the model path and the rule.

### Demo (one run, container mode, qwen2.5-coder:14b, the 14B default from PR #36)
    AMASCA_ISOLATION=container python -m pipeline.run --contract verification/cases/sb-multiowned/faulty.sol \
        --model qwen2.5-coder:14b --run-id e2e-multiowned-faulty-14b-xgb --artifacts-root C:/MajorProject/AMASCA/artifacts
Ranker: **xgboost** `xgboost-ranker:v1 (p43c-first-20261210/unmatched_as_0/seed0)`, manifest
`C:\MajorProject\AMASCA\artifacts\models\p43c-first-20261210\manifest.json`. 4 findings were encoded from detector
records and 1 (the case seed) without one. Order: case seed access-control 0.741 (rank 1), 2x solc-version 0.0092,
2x naming-convention 0.0054. Verdict: job `sb-multiowned.faulty` t1 COMPLETED / **CONFIRMED / PROPERTY_VIOLATION_REPLAYED**
(1 try, 1 LLM call, 1,564 tokens). The other 4 are UNSUPPORTED_TARGET (no verdict). AttemptResult schema check 5 ok.
Registry 1 record, verify ok=True.

| stage | ms |
|---|---|
| source | 15 |
| scan | 20,524 |
| features | 3 |
| rank | 3,457 |
| select | 7 |
| warmup | 53,270 (2 requests: 500, 200; 43%/57% CPU/GPU) |
| agent | 68,227 (verifier 29,539; agent excl. verifier 38,666) |
| evidence | 16,369 |
| export | 30 |
| report | 5 |

In the earlier severity-baseline demo the case seed was rank 5. Either way it is the only testable finding, so this
demo shows the wiring, not a ranking gain.

## Tests (real output, `.venv` Python 3.11, OMP_NUM_THREADS=4)
- `python -m unittest discover -s tests/ml` -> `Ran 59 tests in 3.251s` / `OK` (new: `test_p43_first_training.py`,
  13: precision@k / recall@k / unknown@k, PR-AUC equal to `ml_data.average_precision` incl. ties, tie-break equal to
  `ranking_metrics`, family bootstrap on toy data, setting label modes, excluded setting refused without negatives,
  no test-family leak in any setting, test pool split by benchmark, JSON slices + fallbacks, pipeline manifest rule).
- `python -m unittest discover -s tests/data` -> `Ran 169 tests in 48.704s` / `OK (skipped=1)`.
- `python -m unittest discover -s tests/pipeline` -> `Ran 16 tests in 3.842s` / `OK` (new: `test_p43_ranker.py`,
  4: scoring from a tiny saved model with detector features, changed model file refused, pipeline report names the
  model and manifest and the candidates carry its model_id, missing model -> severity fallback).

## Files
- `triage/p43_train.py` (new): input build (meta, graphs), settings, training orchestration, numpy metrics, family
  bootstrap, manifest, `find_pipeline_model`, `score_with_manifest`, `pipeline_features`.
- `triage/gnn/json_slice.py` (new): program view and slices from detector JSON.
- `triage/train_xgb.py`: `stats_by`, `nthread`, `subsample` options (defaults unchanged).
- `triage/gnn/train_gnn.py`: `stats_by`, `threads`, `meta_features="encoder"`. The report has the encoder and the meta
  normalisation.
- `triage/gnn/slice_graph.py`: `env_read` node flag. `triage/features.py`: `source_stats`, `stats_key`.
- `pipeline/stages.py`, `pipeline/run.py`: manifest-based model lookup and features, report line.
- `tests/ml/test_p43_first_training.py`, `tests/pipeline/test_p43_ranker.py` (new).

## Limitations
- Labels are automated benchmark matches (P4.3b), not verifier verdicts. unmatched_as_0 treats every unmatched
  finding as 0, although the benchmarks annotate only their own bug types. Its precision is a lower bound on real
  precision. Its PR-AUC measures agreement with the benchmark annotations, not exploitability.
- Slices are approximate (no CFG in the kept JSON; only detector-reported nodes). 44% of findings use the metadata
  fallback. A live-Slither program view (`program_from_slither`) was not used.
- SolidiFI train / test share base contracts across families (see above), so SolidiFI test is optimistic. Curated
  (107 families, test only) is the fairer test.
- Validation was used for grid / epoch selection; validation numbers are optimistic (C2 1.000).
- `func_moves_value` reads function names. SolidiFI injected function names (e.g. `withdraw_intou33`) can carry the
  injection pattern.
- Only C1 is wired into the pipeline. C2 needs slice graphs at pipeline time (not wired).
- 3 seeds only. The XGBoost seed spread comes from row / column subsampling.

## Next
Verifier labels on P4 corpus findings, so that NEGATIVE_SCOPE exists and unmatched_excluded can be trained; a
live-Slither slice extractor for C2; wire C2 into the pipeline after that.
