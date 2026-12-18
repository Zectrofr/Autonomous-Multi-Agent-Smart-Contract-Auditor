# Ranking models: C1 vs C2 vs baselines (regenerated from the model manifest)

Model run `p5-retrain-v3`; manifest sha256 `77a8812b257146b8`; seeds [0, 1, 2]; family bootstrap n = 1000 (intervals: 95 % bootstrap over families, mean over seeds). Selection: grid point with the best validation PR-AUC per seed / epoch with the best validation PR-AUC per seed; test used for selection: False. Scores are ranking scores, not probabilities.

## Setting `unmatched_annotated_types`

| split | families | method | pr_auc [95 %] | precision@25 [95 %] | recall@100 [95 %] |
|---|---|---|---|---|---|
| validation | 40 | C1_xgboost | 0.996 [0.990, 1.000] | 1.000 [1.000, 1.000] | 0.020 [0.000, 0.059] |
| validation | 40 | C2_slice_gnn | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.147 [0.110, 0.201] |
| validation | 40 | severity | 0.985 [0.963, 0.999] | n/a | 0.000 [0.000, 0.001] |
| validation | 40 | random | 0.986 [0.972, 0.997] | 1.000 [1.000, 1.000] | 0.016 [0.010, 0.022] |
| test | 148 | C1_xgboost | 0.989 [0.975, 0.999] | 0.943 [0.800, 1.000] | 0.023 [0.008, 0.052] |
| test | 148 | C2_slice_gnn | 0.993 [0.983, 0.999] | 0.972 [0.940, 1.000] | 0.104 [0.078, 0.149] |
| test | 148 | severity | 0.970 [0.932, 0.989] | 1.000 [1.000, 1.000] | 0.002 [0.000, 0.006] |
| test | 148 | random | 0.959 [0.902, 0.991] | 0.889 [0.500, 1.000] | 0.009 [0.006, 0.014] |
| test_curated | 104 | C1_xgboost | 0.971 [0.929, 0.994] | 1.000 [1.000, 1.000] | 0.049 [0.010, 0.217] |
| test_curated | 104 | C2_slice_gnn | 0.985 [0.968, 0.996] | 1.000 [1.000, 1.000] | 0.660 [0.566, 0.760] |
| test_curated | 104 | severity | 0.859 [0.746, 0.950] | 1.000 [0.333, 1.000] | 0.111 [0.042, 0.253] |
| test_curated | 104 | random | 0.803 [0.616, 0.952] | 0.750 [0.250, 1.000] | 0.052 [0.033, 0.082] |
| test_solidifi | 44 | C1_xgboost | 0.991 [0.977, 1.000] | 0.943 [0.800, 1.000] | 0.026 [0.009, 0.061] |
| test_solidifi | 44 | C2_slice_gnn | 0.994 [0.982, 1.000] | 0.960 [0.880, 1.000] | 0.121 [0.094, 0.167] |
| test_solidifi | 44 | severity | 0.995 [0.983, 1.000] | n/a | 0.000 [0.000, 0.011] |
| test_solidifi | 44 | random | 0.991 [0.975, 0.999] | 1.000 [1.000, 1.000] | 0.015 [0.010, 0.021] |

C1 vs C2 PR-AUC intervals (`unmatched_annotated_types`):

| split | C1 PR-AUC | C2 PR-AUC | intervals |
|---|---|---|---|
| validation | 0.996 [0.990, 1.000] | 1.000 [1.000, 1.000] | disjoint |
| test | 0.989 [0.975, 0.999] | 0.993 [0.983, 0.999] | overlap |
| test_curated | 0.971 [0.929, 0.994] | 0.985 [0.968, 0.996] | overlap |
| test_solidifi | 0.991 [0.977, 1.000] | 0.994 [0.982, 1.000] | overlap |

## Setting `unmatched_as_0`

| split | families | method | pr_auc [95 %] | precision@25 [95 %] | recall@100 [95 %] |
|---|---|---|---|---|---|
| validation | 40 | C1_xgboost | 0.893 [0.830, 0.949] | 1.000 [1.000, 1.000] | 0.146 [0.109, 0.202] |
| validation | 40 | C2_slice_gnn | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.147 [0.110, 0.202] |
| validation | 40 | severity | 0.224 [0.170, 0.307] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.001] |
| validation | 40 | random | 0.112 [0.077, 0.157] | 0.096 [0.040, 0.187] | 0.016 [0.010, 0.022] |
| test | 148 | C1_xgboost | 0.891 [0.812, 0.942] | 1.000 [0.827, 1.000] | 0.105 [0.078, 0.150] |
| test | 148 | C2_slice_gnn | 0.969 [0.942, 0.987] | 0.987 [0.947, 1.000] | 0.107 [0.080, 0.151] |
| test | 148 | severity | 0.329 [0.250, 0.437] | 0.040 [0.000, 0.120] | 0.002 [0.000, 0.006] |
| test | 148 | random | 0.118 [0.088, 0.152] | 0.082 [0.014, 0.168] | 0.009 [0.006, 0.014] |
| test_curated | 104 | C1_xgboost | 0.720 [0.566, 0.880] | 0.733 [0.507, 0.920] | 0.728 [0.527, 0.861] |
| test_curated | 104 | C2_slice_gnn | 0.742 [0.640, 0.841] | 0.880 [0.667, 0.987] | 0.667 [0.506, 0.810] |
| test_curated | 104 | severity | 0.281 [0.216, 0.356] | 0.080 [0.000, 0.200] | 0.111 [0.042, 0.253] |
| test_curated | 104 | random | 0.060 [0.044, 0.088] | 0.072 [0.014, 0.138] | 0.052 [0.033, 0.082] |
| test_solidifi | 44 | C1_xgboost | 0.957 [0.912, 0.985] | 1.000 [1.000, 1.000] | 0.122 [0.095, 0.168] |
| test_solidifi | 44 | C2_slice_gnn | 0.999 [0.998, 1.000] | 1.000 [1.000, 1.000] | 0.122 [0.095, 0.168] |
| test_solidifi | 44 | severity | 0.351 [0.250, 0.486] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.011] |
| test_solidifi | 44 | random | 0.137 [0.098, 0.180] | 0.097 [0.027, 0.188] | 0.015 [0.010, 0.021] |

C1 vs C2 PR-AUC intervals (`unmatched_as_0`):

| split | C1 PR-AUC | C2 PR-AUC | intervals |
|---|---|---|---|
| validation | 0.893 [0.830, 0.949] | 1.000 [1.000, 1.000] | disjoint |
| test | 0.891 [0.812, 0.942] | 0.969 [0.942, 0.987] | disjoint |
| test_curated | 0.720 [0.566, 0.880] | 0.742 [0.640, 0.841] | overlap |
| test_solidifi | 0.957 [0.912, 0.985] | 0.999 [0.998, 1.000] | disjoint |

## Setting `unmatched_excluded`: not trained

Recorded reason: "Training refused: found 5935 verified labels (train: 4325 positive / 0 negative / 24874 unknown; validation: 682 positive / 0 negative / 5452 unknown; test: 928 positive / 0 negative / 7257 unknown); the train split needs both POSITIVE and NEGATIVE_SCOPE labels."

## C2 graph extraction (inputs of this run)

| count | value |
|---|---|
| fallback:finding is not inside a function (contract / variable / pragma level) | 15955 |
| fallback:no node of the finding's function appears in the Slither JSON | 3457 |
| graph_extracted | 24106 |
| sources_raw_found | 481 |
| sources_with_compiler | 481 |
