# Model card: AMASCA rankers (C1, C2) and the check-sequence generation model

Guide deliverable P8.2 (model card). Covers the models that are **promoted** in the model registry
(`artifacts/models/registry.json`, gitignored, schema `amasca.model-registry/v1`) and the local generation model used
by the agent stage. Every number is copied from the file named next to it or computed from the real model files
(sha256, 2026-12-18). Nothing here was re-measured.

Sources: registry `artifacts/models/registry.json` (4 entries, chain verified per
[p5-retrain-handoff.md](member1/p5-retrain-handoff.md)); [p5-retrain-handoff.md](member1/p5-retrain-handoff.md);
[p43-first-training-handoff.md](member1/p43-first-training-handoff.md);
[p4-benchmark-labels-handoff.md](member1/p4-benchmark-labels-handoff.md);
[case-positives-v5-handoff.md](member1/case-positives-v5-handoff.md); `agent/bounded.py`, `agent/providers.py`.

## 1. Summary

| | C1 | C2 |
|---|---|---|
| registry model id | `C1:p5-retrain-v3/unmatched_as_0` (entry seq 2) | `C2:p5-retrain-v3/unmatched_as_0` (entry seq 3) |
| method | `C1_xgboost` (`xgboost-ranker:v1`) | `C2_slice_gnn` (`slice-gnn`, 2 RGCN layers) |
| decision | promoted, rule `promotion-v1`, delta +0.0000 vs parent | promoted, rule `promotion-v1`, delta +0.0000 vs parent |
| parent (rollback reference) | `C1:p43c-first-20261210/unmatched_as_0` | `C2:p43c-first-20261210/unmatched_as_0` |
| trained (UTC) | 2026-12-11T00:04:06Z | 2026-12-11T00:04:06Z |
| training code commit | `48480f2fd1ebd2f0a04f771c750e3df4c29ec711` | same |
| used by `pipeline.run` | yes, default `--ranker c1` (seed 0 file, see section 6) | on request, `--ranker c2` (seed 0 file; PR #67, [c2-pipeline-handoff.md](member1/c2-pipeline-handoff.md)) |
| models manifest | `artifacts/models/p5-retrain-v3/manifest.json`, schema `amasca.p5-models/v1`, sha256 `77a8812b257146b8793c9e11efae7f8db85455fb5686daac626eb0e3822ba2a8` (equals the registry's `manifest_sha256`) | same manifest |
| library versions (manifest `versions`) | python 3.11.15, numpy 2.4.6, xgboost 3.2.0 | torch 2.15.0+cpu, torch_geometric 2.8.1 |

The promoted `p5-retrain-v3` models have the same metrics as their P4.3c parents because the training content did
not change (verifier labels added 0 training rows, section 3). The promotion is the rule working on a no-change
candidate, not an improvement ([p5-retrain-handoff.md](member1/p5-retrain-handoff.md)).

## 2. Training data and split

- **Findings:** Slither 0.11.6 Finding records of the benchmark scan (SolidiFI and SmartBugs Curated sources), 43,518
  findings, 43,037 label records (`C:/MajorProject/corpus/scan-bench/labels/`;
  [p4-benchmark-labels-handoff.md](member1/p4-benchmark-labels-handoff.md)).
- **Split:** family split `data/splits/p4-splits.json` (seed 20261209, MinHash families at Jaccard >= 0.8, family-size
  strata, 70 / 15 / 15). Every row is placed by its family's split; `check_no_test_leak` refuses any train or
  validation row whose family is not in that split. SmartBugs Curated and `verification/cases` families are TEST only;
  SolidiFI families are assigned like any other family ([p4-corpus-handoff.md](member1/p4-corpus-handoff.md), P4.3b).
- **Label counts of the promoted models** (registry `label_counts`, setting `unmatched_as_0`):

| split | findings | labeled families | positive | negative (BENCHMARK_UNMATCHED as 0) | unknown |
|---|---|---|---|---|---|
| train | 29,199 | 206 | 4,325 | 24,632 | 242 |
| validation | 6,134 | 40 | 682 | 5,405 | 47 |
| test | 8,185 | 148 | 928 | 7,065 | 192 |

- **Input sha256** (registry `data_hashes`): findings `378f24fd3028f135…`, labels `9de49926ca9f5deb…`, labels_meta
  `d0c67e776cb3a8b0…`, meta `f0f54b0f8d8c7613…`, source_families `39ae4b3019d3e6ff…`, splits `d0c54fe8fb0892b7…`,
  graphs `592796f71544f3d4…` (the parent's graphs hash is `e64416e4…`: re-serialised, identical extraction counts).
- **Selection:** XGBoost grid point and GNN epoch chosen on validation PR-AUC per seed; `test_used_for_selection:
  false` (registry `selection`). Seeds 0, 1, 2.

## 3. Label sources

| source | what | rows in training |
|---|---|---|
| benchmark | automated match of Slither findings against SolidiFI BugLogs and Curated `vulnerabilities.json` (detector mapped to the annotated bug type **and** line span intersecting the annotation); reviewer id `benchmark-annotation-match-v1` | all POSITIVE rows above |
| benchmark, unmatched | every other finding with a line span on an annotated source (BENCHMARK_UNMATCHED); counted as 0 in setting `unmatched_as_0` | all negative rows above |
| verifier | verifier label snapshot `artifacts/labels/v3` (labels sha256 `962837235c169e1d…`): 15 APPROVED POSITIVE, 0 NEGATIVE_SCOPE, 214 UNLABELED | **0**: all 15 are case / fixture findings with no row in the benchmark findings table (0 joined) |

The P5 retrain report states: "verifier labels contributed 0 training rows; the trained content is benchmark-only".
Case contracts stay test-only by owner decision. The later snapshot v5 (15 POSITIVE / 0 NEGATIVE_SCOPE / 1,614
UNLABELED) also has its positives on test-split or unassigned sources only, so there was no retrain on v5
([case-positives-v5-handoff.md](member1/case-positives-v5-handoff.md)).

## 4. Metrics (setting `unmatched_as_0`, mean of 3 seeds, family-bootstrap 95 % interval)

Copied from [p5-retrain-handoff.md](member1/p5-retrain-handoff.md) (PR-AUC) and
[p43-first-training-handoff.md](member1/p43-first-training-handoff.md) (pools and precision@k; same numbers, since
the content did not change). Intervals: 1,000 family resamples within the pool, 2.5 / 97.5 percentiles of the
seed mean. Validation numbers are optimistic (validation chose the grid point / epoch).

| model | validation PR-AUC | test PR-AUC | test SolidiFI PR-AUC | test Curated PR-AUC |
|---|---|---|---|---|
| C1 XGBoost | 0.893 [0.830, 0.949] | 0.891 [0.812, 0.942] | 0.957 [0.912, 0.985] | 0.720 [0.566, 0.880] |
| C2 slice GNN | 1.000 [1.000, 1.000] | 0.969 [0.942, 0.987] | 0.999 [0.998, 1.000] | 0.742 [0.640, 0.841] |
| severity baseline | 0.224 [0.170, 0.307] | 0.329 [0.250, 0.437] | 0.351 [0.250, 0.486] | 0.281 [0.216, 0.356] |
| random baseline | 0.112 [0.077, 0.157] | 0.118 [0.088, 0.152] | 0.137 [0.098, 0.180] | 0.060 [0.044, 0.088] |

Test Curated precision@10: C1 0.700 [0.366, 1.000], C2 1.000 [0.833, 1.000]; recall@100: C1 0.728 [0.527, 0.861],
C2 0.667 [0.506, 0.810] ([p43-first-training-handoff.md](member1/p43-first-training-handoff.md)).
Pools: test 8,185 findings / 148 families; test SolidiFI 6,081 / 44; test Curated 2,104 / 104 (the 104 vs 107
Curated families note is in [status.md](status.md), "Corrections and figure sources").

Registry decision values: C1 validation PR-AUC 0.8930 (test 0.8913); C2 1.0000 (test 0.9688).

## 5. Intended use and score semantics

- **Intended use:** order static-analysis findings of one contract (or a corpus) so the bounded agent stage spends
  its budget on the most likely true findings first. The rankers never decide a verdict; only the independent
  verifier with fresh replays can produce CONFIRMED.
- **Score semantics:** `RANKING_SCORE` (order only; `docs/interfaces.md`, RankedCandidate). The score is **not a
  calibrated probability** and must not be read as "probability of a vulnerability".
- **Labels mean benchmark agreement, not exploitability.** PR-AUC measures agreement with the upstream benchmark
  annotations. Under `unmatched_as_0` every unmatched finding counts as 0 although the benchmarks annotate only their
  own bug types, so precision is a lower bound on real precision.
- **Not for:** production security decisions, claims of absence of vulnerabilities, or ranking bug types Slither has no
  detector for (TOD, integer overflow, front running, short addresses never yield a POSITIVE).

## 6. Model files (sha256 computed 2026-12-18 from the real files)

Files under `C:/MajorProject/AMASCA/artifacts/models/p5-retrain-v3/unmatched_as_0/` (gitignored). The registry
records the training worktree path `C:/MajorProject/AMASCA-p5-retrain/artifacts/...`; the copies in both places have
the same sha256, and all six equal the registry's `model_files.sha256`.

| model | file | sha256 |
|---|---|---|
| C1 | `xgb/model-seed0.json` (pipeline model) | `2b4566c2c2fc87c02c4697f93fa3c163fd32363c75bad07119f22d5055382cd0` |
| C1 | `xgb/model-seed1.json` | `3093c7bf49a0591328bc8a802ae3e0296d7bac80b1011f44bdd5c165bab42df2` |
| C1 | `xgb/model-seed2.json` | `c7c37fbf7da97a9cd70218926663f4926194a8a521265e7cf5c0a0d51052d87e` |
| C2 | `gnn/model-seed0.pt` | `4859472935d7452a8895ff69e339f473ec817eb5f6b5486f6b192f6edfe03ec9` |
| C2 | `gnn/model-seed1.pt` | `c5151e6245a535aeb8f47b874b2fabddd5b1f590e7be1b68319342df9fe998ab` |
| C2 | `gnn/model-seed2.pt` | `484c9a09f1f1df26c8e3d585b365058e1f409df2c8b27f364f2857a0d0cf9a18` |

Pipeline model rule (registry `pipeline_model`): "setting unmatched_as_0, C1 XGBoost, seed 0". `pipeline.run`
checks the manifest and model sha256 against the registry entry and refuses a changed file.

## 7. Features and architecture

- **C1:** `FindingEncoder` (vocabulary fit on train findings): base features plus scanner-rule / category one-hot;
  detector impact and confidence, compiler version, source line count; size statistics of the finding's own source.
  No label, split or family value is a feature. XGBoost grid of 4 (depth 2 / 4 x 100 / 300 trees), subsample =
  colsample = 0.8. Selected: seed 0 depth 2 / 100 trees, seeds 1-2 depth 4 / 100 (P4.3c).
- **C2:** `SliceGNN` (2 RGCN layers, hidden 32, 30 epochs, best epoch on validation) on approximate slices built from
  the kept Slither detector JSON (`triage/gnn/json_slice.py`), with the C1 feature vector as its metadata branch.

## 8. Limitations

- **SolidiFI inflation.** SolidiFI injects one bug type per file into a small set of base contracts; variants below
  the 0.8 Jaccard threshold can sit in different splits, and the injected snippets have a fixed shape. SolidiFI test
  scores near 1.0 (C2 0.999) are expected to be optimistic. Curated is the fairer test.
- **C1 / C2 Curated intervals overlap** (C1 0.720 [0.566, 0.880], C2 0.742 [0.640, 0.841]): C2 is not shown to be
  better than C1 on Curated.
- **Metadata fallback share.** The slices are approximate (no CFG in the kept JSON). 19,412 of 43,518 findings
  (15,955 not inside a function + 3,457 function without a node; 44 %) are scored by the metadata branch only;
  10,795 of the 24,106 extracted graphs have one node.
- **Verifier labels add 0 training rows**; the promoted models are benchmark-trained.
- **C2 margin.** C2's parent validation PR-AUC is 1.000, so a C2 candidate needs >= 0.990 under `promotion-v1`
  (owner decision: rule kept).
- `func_moves_value` reads function names; SolidiFI injected function names can carry the injection pattern.
- 3 seeds only; the XGBoost seed spread comes from row / column subsampling.
- C1 is the pipeline default. C2 runs with `--ranker c2` (PR #67): slices are built from the run's Slither JSON;
  a finding without a slice uses the metadata fallback, counted in the report; a missing or changed C2 model fails
  the rank stage (no switch to C1). No yield comparison of C1 vs C2 under the same executor budget is recorded here.

## 9. Generation model (agent stage)

| item | value | source |
|---|---|---|
| model | `qwen2.5-coder:14b`, served locally by Ollama | [case-positives-v5-handoff.md](member1/case-positives-v5-handoff.md) |
| digest | `9ec8897f747e` (as recorded for the v5 batch warm-up) | [case-positives-v5-handoff.md](member1/case-positives-v5-handoff.md) |
| prompt template | `p5-proposal-v2` ("stricter format section + worked example", B5-2); each call records `prompt_sha256` | `agent/bounded.py` (`PROMPT_TEMPLATE`) |
| decoding | temperature 0.2, seed 7 (default), `num_ctx` 8192 (`AMASCA_OLLAMA_NUM_CTX`) | `agent/providers.py` |
| default budget | `max_tries` 3, `max_tokens` 24,000 per job, `max_tokens_per_call` 2,048, `time_s` 900 | `agent/bounded.py` (`DEFAULT_BUDGET`) |
| budget used for the v5 batch | seed 7, `--time-s 180`, 3 tries, top-k 5, max tokens 24,000, container mode | [case-positives-v5-handoff.md](member1/case-positives-v5-handoff.md) |
| prompt-size guard | a prompt whose estimate plus the answer budget exceeds `num_ctx` is refused (UNSUPPORTED_TARGET, no truncation) | `agent/providers.py`, PR #50 |

**Role.** The model proposes check sequences (actor transactions) for a selected finding. It **never decides a
verdict**: every proposal goes to the independent verifier, which executes it in a fresh local chain and confirms only
after the trusted oracle and a fresh replay. A failed, timed-out or rejected proposal is never a negative.
Reference triggers and test families stay out of its context. The `mock` provider is for unit tests only.

**Known behaviour** (from the handoffs): over the 40 accepted targets of the v5 batch (P1 fixtures, the 6 AUTO_VALIDATED
cases and their pinned variants, both sides) it had 15 CONFIRMED attempts, all on
faulty targets, none on patched targets; in `gen-batch-20261217` (28 template-filled recipes) it found no
violating sequence on any of the 22 runnable targets (0 CONFIRMED; 6 prompts too large; [status.md](status.md)). "Not confirmed"
is not evidence that a contract is safe.

Weights licence: not recorded in this repository (see [licences.md](licences.md)).
