# P4.3 item 5: C2 (slice GNN) in the pipeline

Branch `blockchain/c2-pipeline`. `python -m pipeline.run --ranker c2` ranks with the promoted C2 model of the
model registry (`artifacts/models/registry.json`, `triage/model_registry.py`). Default stays `c1` (unchanged).

## What changed

| file | change |
|---|---|
| `pipeline/run.py` | `--ranker {c1,c2,severity}` (default `c1`); `run(..., ranker=None)` keyword (None keeps the stages' own choice, `RealStages` default `c1`); rank stage record gets `ranker_requested`; a failed rank stage is reported as ranker kind `none` (no model, no ranking); report.md shows a "C2 scoring" line |
| `pipeline/stages.py` | `RealStages(..., ranker="c1")`; `find_c2()` (promoted C2 entry of the registry, raises when there is none); `rank()` dispatches c1 (existing code path, untouched) / c2 / severity |
| `triage/gnn/infer.py` (new) | `load_c2(entry)`, `score_c2(entry, shared, scan_ctx)`: inference helper |
| `tests/agents/test_c2_pipeline.py` (new) | 8 tests with a tiny seeded (untrained) C2 model in a temp registry |

## How C2 scores a finding

Same inputs as C2 training (`triage.p43_train.run`, setting `unmatched_as_0`, `meta_features=encoder`,
`stats_by=source`):

- metadata vector: the encoder stored in the manifest (`pipeline_model.encoder`, identical to the GNN report's
  encoder for p5-retrain-v3) over the P4.2 re-derived Finding (`pipeline_features`), standardised with the
  training `meta_norm` of the manifest's gnn entry;
- slice graph: `json_slice.program_from_json` over the run's Slither JSON, then `slice_from_detector` on the
  finding's own detector record (the code that built `graphs.jsonl.gz` for training);
- model file: seed 0 of the entry's setting (same seed rule as the C1 pipeline model), sha256 checked against the
  registry entry; the manifest sha256 is checked against `manifest_sha256`. Recorded path first, else the same
  file under `models_dir/<setting>/gnn/`.
- Score = the model logit, an uncalibrated ranking score; `score_semantics` stays `RANKING_SCORE`.

Metadata fallback: the documented one from C2 training (`triage/gnn/model.py`, `train_gnn.py`): a finding with
no extracted slice gets `failed_graph(reason)` (single empty node, `extraction_failed=1`) and is scored from its
metadata through the same head. No new fallback was added. Reasons counted: the `json_slice` reasons, plus
`no Slither detector record (recipe-declared seed or non-Slither finding)` and `no Slither JSON for this run`.
Counts go to `ranker.scoring_counts` = `{findings, gnn_slice, metadata_fallback, fallback_reasons}` in the rank
stage record and report.json, and a "C2 scoring" line in report.md.

Parity check (not a committed test): the helper's model / encoder / meta_norm path reproduces the stored
p5-retrain-v3 training scores (`unmatched_as_0/gnn/scores-seed0.jsonl`) on 2,000 findings from
`inputs/graphs.jsonl.gz` (929 of them fallback graphs): max abs difference 3.8e-06, 0 differences > 1e-4.

## Missing C2

`--ranker c2` with no registry, or no promoted C2 entry, or a model / manifest whose sha256 differs, fails the
rank stage (status `failed`, recorded as an unknown). Select / agent are then skipped, no candidates are
written, and report.json's ranker block is `{"kind": "none", "model_id": null, "requested": "c2", ...}`. There
is no switch to C1 or to severity. (The existing c1 path, which falls back to the latest manifest and then to the
severity baseline, is unchanged.) `--ranker severity` uses the scanner-severity baseline directly.

## Commands and real output

```
python -m unittest discover -s tests/agents -v
Ran 79 tests in 290.282s
OK (skipped=1)          # skip: test_host_prerelease_solc_... (container mode uses the Linux release build)

python -m unittest discover -s tests/ml -v
Ran 86 tests in 15.888s
OK

python -m unittest discover -s tests/pipeline       # extra check, c1 paths unchanged
Ran 36 tests in 7.708s
OK
```

## Real smoke (promoted C2, no LLM, no agent job)

Registry copied to a plain `artifacts/models/registry.json` in the worktree (its entries point at the main
checkout's model files by absolute path). `AMASCA_ISOLATION=auto`, Docker running, CPU only.

```
python -m pipeline.run --contract <C> --ranker c2 --top-k 0 --no-generate --run-id <ID> --artifacts-root <worktree>/artifacts
```

Model used: `C2:p5-retrain-v3/unmatched_as_0` (registry entry 3), seed 0. All stages ok / skipped (warmup
skipped: no agent job; 0 LLM calls).

| contract | findings | GNN slice | metadata fallback | fallback reasons | rank stage ms |
|---|---|---|---|---|---|
| `verification/cases/sb-multiowned/faulty.sol` | 5 | 0 | 5 | not inside a function: 4; recipe-declared seed: 1 | 6851 |
| `docs/demo/RewardPool.sol` | 3 | 2 | 1 | not inside a function: 1 | 7407 |

RewardPool order: reentrancy-eth 13.97, low-level-calls -6.00, solc-version -6.65 (ranking scores).
sb-multiowned order: recipe-declared access-control seed 5.90, solc-version -3.27 / -6.88, naming-convention
-8.84 x2. All findings are NOT_SCHEDULED / not testable (top-k 0): no verdicts, not negatives.

## Limitations

- Slices come from the detector JSON (approximate, as in training): a finding is sliceable only when its own
  detector reports a node inside a function. Contract-level detectors (solc-version, naming-convention, ...) and
  recipe-declared seeds always use the metadata fallback; on these two contracts 6 of 8 findings did.
- One seed (seed 0) is used, as for C1; no seed ensemble.
- The p5-retrain-v3 C2 seed-0 model file has the same sha256 as the p43c-first one (the v3 retrain added no
  verifier training rows), so this is effectively the P4.3c C2 model.
- The registry stores the model files under `C:\MajorProject\AMASCA-p5-retrain\...`; if that worktree is removed
  the helper uses the same file under `models_dir` (sha256 still checked).
- `pipeline/batch.py` does not pass `--ranker` (out of scope); it keeps c1.

## Unresolved

None.

## Next step

Compare c1 vs c2 orderings on the frozen case set (four-arm runner), and decide whether batch runs should take a
`--ranker` option.
