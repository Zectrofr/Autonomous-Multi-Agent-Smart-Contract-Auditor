# AMASCA evaluation report (Phase 1)

Status: research prototype, tier T1 claim pending (X1 / X2 not delivered). Every number in this report is copied
from a table under [docs/results/](results/) that `scripts/regenerate_tables.py` rebuilds from raw records; every
plot is drawn by `scripts/make_plots.py` from those tables only. Nothing here was typed in by hand from memory.

Rebuild everything (main checkout, recorded artifacts present):

```
python scripts/regenerate_tables.py --models p5-retrain-v3 --p62 p62-matrix-20261218 \
    --p63 p63-challenge-20261218 --p53 p53-revision-20261218 \
    --batches batch-20261217c,gen-batch-20261217,v5 --compare demo-p3b,demo-p5-14b,demo-p5-fix-14b
python scripts/make_plots.py
```

| table | inputs (raw records) |
|---|---|
| [models-results.md](results/models-results.md) | `artifacts/models/p5-retrain-v3/manifest.json` |
| [p6.2-results.md](results/p6.2-results.md) | `artifacts/p62-matrix-20261218/records/*.jsonl` |
| [p6.3-results.md](results/p6.3-results.md) | `artifacts/p63-challenge-20261218/records/attempts.jsonl` |
| [p5.3-results.md](results/p5.3-results.md) | `artifacts/p53-revision-20261218/records/attempts.jsonl` |
| [batches-results.md](results/batches-results.md) | batch summaries, run outputs, label snapshot v5 manifest |
| [model-compare-results.md](results/model-compare-results.md) | `artifacts/demo-p3b`, `demo-p5-14b`, `demo-p5-fix-14b` (via `agent.compare`) |
| [p2-pilot-table.md](member1/p2-pilot-table.md) | P4.1c pilot outputs (`data/p2_pilot_table.py`) |

Preregistered vs exploratory: the P6.2 arms, budgets, seeds and measures were frozen in
[p6.2-freeze.md](member1/p6.2-freeze.md) (sha256 `209c0870...9930`) before the run; P5.3 in
[p5.3-revision.md](member1/p5.3-revision.md) and P6.3 in [p6.3-challenge.md](member1/p6.3-challenge.md) before their
runs. The C1 / C2 comparison was fixed by the P4.3 protocol (validation-only selection). Everything marked
**exploratory** below was looked at after the outcomes.

## 1. Ranking: C1 (XGBoost) vs C2 (slice GNN)

Source: [models-results.md](results/models-results.md), setting `unmatched_as_0` (benchmark-unmatched findings
counted as 0), run `p5-retrain-v3`, 3 seeds, 95 % family-bootstrap intervals (1,000 resamples). Scores are
ranking scores, not probabilities.

| test pool | families | C1 PR-AUC | C2 PR-AUC | C1 vs C2 intervals | severity | random |
|---|---|---|---|---|---|---|
| all test | 148 | 0.891 [0.812, 0.942] | 0.969 [0.942, 0.987] | disjoint | 0.329 | 0.118 |
| SmartBugs Curated | 104 | 0.720 [0.566, 0.880] | 0.742 [0.640, 0.841] | **overlap** | 0.281 | 0.060 |
| SolidiFI | 44 | 0.957 [0.912, 0.985] | 0.999 [0.998, 1.000] | disjoint | 0.351 | 0.137 |

![PR-AUC](results/plots/models-pr-auc.svg)

- On Curated, the pool closest to real code, the C1 and C2 intervals **overlap**: no difference between the two
  rankers is shown there. Both are far above the severity and random baselines on every pool.
- **SolidiFI inflation.** SolidiFI defects are injected snippets with a fixed shape; both models score near the
  ceiling there (C2 0.999) and the pooled "all test" figure is pulled up by it. The Curated row is the honest one.
- Ablation (label setting): with `unmatched_annotated_types` the Curated PR-AUC is C1 0.971 / C2 0.985 (intervals
  overlap); the `unmatched_excluded` setting was **not trained** (the train split has no NEGATIVE_SCOPE label:
  4,325 positive / 0 negative). See the same table.
- C2 metadata fallback: of the findings in this run's graph inputs, 24,106 had an extracted slice graph, 15,955
  fell back because the finding is not inside a function and 3,457 because no node of the function was found.
- Ranking-yield comparison of C1 vs C2 under the executor budget was **not run**: the frozen matrix uses C1 (the
  promoted pipeline model); C2 is wired into `pipeline.run --ranker c2` (PR #67) but was not an arm.

## 2. Four-arm robustness run (P6.2 / P7.2)

Source: [p6.2-results.md](results/p6.2-results.md). Frozen run `p62-matrix-20261218`: 6 AUTO_VALIDATED base cases
(clean) and their 12 pinned variants (transformed), faulty and patched sides (36 targets), Slither-only candidate
pool, per job 3 tries / 180 s / 24,000 tokens, seeds 7 / 2 / 3, full matrix (projection 0.75 h < 8 h), 30 / 30 jobs.

### Scanner coverage

| stratum | faulty targets | with a Slither finding of their category | patched targets with one |
|---|---|---|---|
| clean | 6 | 2 | 0 of 6 |
| transformed | 12 | 6 | 2 of 12 |

### Prediction arms (target level; faulty = POSITIVE, patched = NEGATIVE within the property scope)

| stratum | arm | TP | FP | FN | TN | precision [95 %] | recall [95 %] |
|---|---|---|---|---|---|---|---|
| clean | A scan only | 2 | 0 | 4 | 6 | 1.00 [0.34, 1.00] | 0.33 [0.10, 0.70] |
| clean | B scan + C1 | 2 | 0 | 4 | 6 | 1.00 [0.34, 1.00] | 0.33 [0.10, 0.70] |
| transformed | A scan only | 6 | 2 | 6 | 10 | 0.75 [0.41, 0.93] | 0.50 [0.25, 0.75] |
| transformed | B scan + C1 | 5 | 1 | 7 | 11 | 0.83 [0.44, 0.97] | 0.42 [0.19, 0.68] |

### Execution arms: distinct confirmed faulty targets at the primary budget (seed 7 / 2 / 3)

| stratum (K) | C severity | D C1 | C random (mean) | patched confirmed |
|---|---|---|---|---|
| clean (3) | 2 / 1 / 1 | 2 / 1 / 1 | 2 / 1 / 1 | 0 |
| transformed (6) | 2 / 2 / 2 | 3 / 3 / 3 | 3.04 / 3.02 / 3.03 | 0 |

![yield transformed](results/plots/p62-yield-transformed.svg) ![yield clean](results/plots/p62-yield-clean.svg)

- In the clean stratum the budget is not binding (2 executable targets < K = 3), so the three orderings select the
  same jobs and give the same yield. Below the primary budget, at K = 1, C1 and severity both confirm 0.33 targets
  on average and random ordering 0.68.
- In the transformed stratum C1 (D) confirms one more target than severity ordering (C) at K = 6 on every seed, but
  is **not better than random ordering** (mean 3.02-3.04). Over the whole yield curve C1 is at or above severity
  ordering for every K, while against random ordering it is ahead at K = 1, 2 and 5, behind at K = 3 and 7, and
  level at K = 4, 6 and 8 (see the yield table). With 12 faulty targets from 6
  families this is a narrow, exploratory observation, not evidence that learned ranking increases yield.
- Execution precision: no patched target was confirmed in any arm or seed (0 false confirmations); confirmation
  precision is 1.00 on this matrix.

### Stage losses (faulty targets, primary budget)

Every row reconciles (in = confirmed + scanner miss + scan unknown + rank exclusion + generation failure + verifier
failure + execution unknown). Transformed, D C1, seed 7: 12 = 3 confirmed + 6 scanner miss + 0 scan unknown + 1 rank
exclusion + 2 generation failure + 0 verifier failure + 0 execution unknown. Clean, any arm, seed 2: 6 = 1 + 4 + 0 +
0 + 1 + 0 + 0.

- **The scanner is the largest loss**: 4 of 6 clean and 6 of 12 transformed faulty targets never reach testing,
  because Slither reports no finding of the target's category (eth-telephone, sb-unprotected0,
  sbe-delegatecall-1 in both strata; sb-multiowned clean). Execution cannot confirm a defect that never reaches
  testing; these are scanner misses, not negatives.
- Generation failures (UNCONFIRMED / NO_VIOLATION_ESTABLISHED) are the second loss; verifier failures and execution
  unknowns are 0.

### Clean vs transformed (by base case, faulty side, all executable findings)

| base case | clean confirmed (target-seeds) | transformed confirmed (target-seeds) |
|---|---|---|
| sb-simple-dao | 1/3 | 6/6 |
| swc-simple-ether-drain | 3/3 | 6/6 |
| sb-multiowned | 0/3 (scanner miss) | 0/6 (scanner hit on both variants, no violation established) |
| eth-telephone, sb-unprotected0, sbe-delegatecall-1 | 0/3 each (scanner miss) | 0/6 each (scanner miss) |

The transformations did not reduce confirmed yield on the two families the scanner sees; on sb-multiowned they
changed what Slither reports (no finding on the base case, a finding on both variants). The variants are checked for
compilation, normal behaviour and a working reference trigger; they are not claimed to be semantics-equivalent.

### Fresh replay (P7.2)

All **16 / 16** CONFIRMED attempts were replayed twice more on fresh Anvil instances; both fresh observation digests
matched each other and the recorded replays, and both violated the property. Tables rebuild byte-identically
(sha256 `2a7357da...`).

## 3. Challenge stratum: depth and transaction count (P6.3)

Source: [p6.3-results.md](results/p6.3-results.md). Run `p63-challenge-20261218`: one defect family
(unguarded owner change, property ACCESS-INTEGRITY-02), 5 cells built so that call depth (delegatecall hops, one
transaction) and transaction count (time-gated stages, depth 1) vary separately; faulty and patched side; seeds
7 / 2 / 3; the P6.2 per-job budget. 30 / 30 jobs, 0 unknown.

Success = **violation replayed** (valid manifest, every fresh replay violated). The cases are UNREVIEWED, so every
attempt stays UNCONFIRMED (EVIDENCE_INCOMPLETE); none is CONFIRMED.

| varied (faulty side) | 1 | 2 | 3 |
|---|---|---|---|
| call depth, 1 transaction | 3 / 3 [0.44, 1.00] | 2 / 3 [0.21, 0.94] | 0 / 3 [0.00, 0.56] |
| transaction count, depth 1 | 3 / 3 [0.44, 1.00] | 3 / 3 [0.44, 1.00] | 3 / 3 [0.44, 1.00] |

Patched side: 0 / 15 violation replayed. Failure profile: all 4 faulty non-successes are COMPLETED / UNCONFIRMED /
NO_VIOLATION_ESTABLISHED (the check sequence ran but did not reach the owner change through the delegatecall
chain); no build, environment, timeout or policy failure.

![P6.3](results/plots/p63-depth-tx.svg)

Within this family, model and budget, success falls with call depth and not with transaction count up to 3. With
n = 3 per cell the intervals are wide; this is a failure profile, not a general horizon. Other property families
for the challenge stratum were not built (**Unresolved**).

## 4. Single attempt vs bounded revision (P5.3)

Source: [p5.3-results.md](results/p5.3-results.md). Pre-registered run `p53-revision-20261218`: 18 tasks (the
P6.2 faulty targets with their recipe-declared finding) x seeds 7 / 2 / 3; single = max tries 1, revision = up to 3
tries with the verifier's feedback on the previous try; the same per-task cap (180 s, 24,000 tokens) in both arms.
108 / 108 jobs, 0 unknown.

| arm | runs | CONFIRMED | rate [95 % Wilson] | generation failure | unknown | tries | tokens |
|---|---|---|---|---|---|---|---|
| single (1 try) | 54 | 38 | 0.70 [0.57, 0.81] | 16 | 0 | 54 | 79,966 |
| revision (up to 3) | 54 | 50 | 0.93 [0.82, 0.97] | 4 | 0 | 81 | 123,970 |

Paired over the same 54 task-seeds: both 38, **revision only 12, single only 0**, neither 4; difference +0.22
(95 % task bootstrap [0.09, 0.37]); exact McNemar p = 0.0005. 10 of the 12 revision-only pairs are transformed
variants.

![P5.3](results/plots/p53-success.svg)

Verifier feedback helps at an equal cap. The spend is not equal: revision used 1.55 x the tokens. Tasks are the
6 accepted families and their variants (test / unassigned), with the finding given, so the scanner and ranker play
no part here.

## 5. Other recorded results and ablations

- **Generation model, 7B vs 14B** ([model-compare-results.md](results/model-compare-results.md), 36 targets,
  same budget): CONFIRMED jobs 1 (7B, `demo-p3b`), 1 (14B, `demo-p5-14b`), 1 (14B after the loss fixes,
  `demo-p5-fix-14b`); rejected proposals 23 / 41 / 7; replay-violated jobs 3 / 5 / 6 (the others pending review on
  then-unreviewed recipes). Null result on confirmations; the prompt / policy fixes cut rejected proposals.
- **Case batch** `batch-20261217c` ([batches-results.md](results/batches-results.md), seed findings, 40 accepted
  targets): case faulty 6 CONFIRMED, variant faulty 8 CONFIRMED, fixture faulty 1 CONFIRMED; 0 CONFIRMED on any
  patched side.
- **Generated recipes** `gen-batch-20261217`: **0 of 28 accepted**; every recipe failed `original_violated`,
  `control_clean` and `reproducible_seeds`; outcomes per seed (2 / 7): NO_VIOLATION_ESTABLISHED 21 / 20,
  UNSUPPORTED_TARGET 6 / 6, EVIDENCE_CONTRADICTION 1 / 1, POLICY_REJECTED 0 / 1.
- **Label snapshot v5**: 15 POSITIVE, 0 NEGATIVE_SCOPE, 1,614 UNLABELED, 0 conflicts; POSITIVE only in test (8)
  and unassigned (7), so **verifier labels add 0 training rows**.
- **Pilot** ([p2-pilot-table.md](member1/p2-pilot-table.md)): 2,000 sources, 1,896 scanned (94.80 %), 73 compiler
  failures, 30 blocked, 1 scan failure; p50 / p95 compile + scan 7.234 s / 9.640 s; 43.32 Slither results per
  scanned source; peak memory not recorded.

## 6. Null and negative results

- C1 vs C2 on Curated: intervals overlap (no difference shown).
- Learned ranking vs random ordering in the four-arm run: no advantage at the primary budget (3 vs 3.02-3.04).
- Generated recipes: 0 / 28 accepted, so the learning loop received no training-split verifier label.
- 7B vs 14B: equal CONFIRMED job counts (1 each).

## 7. Limitations

- **Small paired corpus.** 6 accepted base cases (target 30) and 12 variants; 17 more cases fail only the
  all-seeds auto-validation criterion and stay unreviewed (no owner review decision yet). All claims are narrow.
- **Low verifier yield.** Most faulty targets are lost before execution (scanner misses) and the rest to
  generation failures; confirmed yield is a handful of targets per stratum.
- **SolidiFI inflation** of pooled ranking metrics (section 1); Curated is the relevant pool.
- **Generated-recipe path: 0 / 28** accepted; verifier labels never reached training; the promoted models are
  benchmark-trained.
- **Unreviewed cases.** P6.3 challenge cases are pending review, so their success is "violation replayed", never
  CONFIRMED.
- **Label-selection bias and contamination.** Benchmark labels come from SmartBugs Curated annotations and SolidiFI
  injections; the cases are public benchmark contracts that the generation model may have seen in training.
- **Same tasks across studies.** P5.3 reuses the P6.2 faulty targets (test / unassigned families; no validation-
  family case is accepted).
- **Single machine.** All runs on one Windows machine with one GPU; the clean-clone check passed there, a
  second-machine run by Member 2 is pending (B1-7).
- No claim of universal security or pre-incident discovery. X1 (historical fork replay) and X2 (public registry /
  AuditGate) are not delivered.
