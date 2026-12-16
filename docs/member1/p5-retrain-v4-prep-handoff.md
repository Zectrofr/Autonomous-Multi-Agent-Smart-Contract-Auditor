# P5 retrain v4 prep: generated-recipe verifier labels as C1 / C2 training rows (handoff)

Branch `blockchain/retrain-verifier-rows`, from `main` at `a5d7521`. Closes the Unresolved item of
`generated-recipes-handoff.md` ("p5_retrain matches labels only against the benchmark findings table ... 0 training
rows"). Code only: the real retrain runs after label snapshot v4 exists (command below). No trusted file changed,
lock untouched, promotion rule `promotion-v1` unchanged.

## What was built

- `triage/p5_corpus_rows.py` (new): resolves each APPROVED verifier label (POSITIVE / NEGATIVE_SCOPE) whose
  finding id is a generated recipe's (`gen:<category>:<gen_id>:original`) to the exact corpus scan Finding the
  verifier tested. Every step is an id or sha256 join, never a filename or contract name:
  1. snapshot `decisions.jsonl`: the label's attempt ids -> exactly one (recipe path, recipe sha256);
  2. the recipe: the sha-checked copy in the attempt evidence (manifest sha256 from the decision, the recipe entry
     of its trusted set), else the recorded path under `--recipe-roots` with the same sha256; it must be a
     generated, accepted (`review_accepted`), non-control recipe whose `finding_id` equals the label's;
  3. source: label `scope.source_id` = `sha256:<generation.inferences.source_sha256>`; the corpus scan record of
     `generation.corpus.source_id` is `scanned`, its `build_sha256` equals that sha256, same family and split;
  4. split: the corpus family is in `data/splits/p4-splits.json` with the split the recipe records; **test-split
     labels never become rows** (counted `test split: evaluation only`), and the returned rows are passed through
     `check_no_test_leak` before use;
  5. the tested finding: among `generation.corpus.finding_ids`, exactly one scan-record finding on
     (`inferences.contract`, `inferences.flagged_function`) whose detector maps to the recipe category
     (`verification.generate.category_for`). Zero or several: not joined, with the reason;
  6. the raw Slither JSON of that finding exists under the corpus scan dir and matches the record's
     `raw_slither_sha256` (decompressed), and holds the detector index.
  Failures are counted per reason (`not_joined_reasons`) and give no row. A corpus finding that already is a
  benchmark-table row gets no extra row (the label joins it through the existing finding_id override).
- `triage/p43_train.py`: the per-source meta / slice-graph writer is shared (`_write_source_rows`) by the benchmark
  build and the new `build_extra_inputs`, so corpus rows get **exactly the benchmark featurisation**: detector
  impact / confidence from the raw Slither JSON, the scan compiler, the corpus index line count, the P4.2 Finding
  record (rule, category, line span, function). Corpus rows are written to separate files
  (`inputs/verifier-findings.jsonl`, `verifier-meta.jsonl`, `verifier-graphs.jsonl.gz`), so the benchmark inputs
  keep their bytes and hashes. One difference is handled explicitly: only the tested finding of a corpus contract
  enters the table, so its source-size feature (`stats_by=source`) is taken from the scan record's finding count
  (what a single-contract run computes) via `extra_stats`, not from the table. No approximation like the one
  `select_generated.py` notes (impact / confidence encoded absent) is needed: the raw JSON is read.
  `run(..., extra_rows, dry_run)`: rows join the findings table in their family's split through the normal
  assembly (so `check_no_test_leak` covers them). **C2:** a corpus row whose slice graph is not extracted keeps its
  C1 label but is withheld from C2 training and epoch selection (`verifier_rows_c2_withheld`, count + ids +
  reason); it stays in the shared evaluation pools. `training_input_report`: labelled rows by origin (benchmark vs
  verifier), split and label value, for C1 and C2.
- `triage/ml_data.py`: `load_inputs(..., extra=)` adds the corpus Finding records, source -> family map and meta
  (refuses a finding id already in the table or a source mapped to two families). Hashes `verifier_findings` /
  `verifier_meta` only when rows exist.
- `triage/train_xgb.py`, `triage/gnn/train_gnn.py`: `extra_stats` (source sizes for the corpus rows, stats_by=source).
- `triage/p5_retrain.py`: calls the resolver, maps generated labels to their corpus finding in the merge, reports
  `joined_benchmark_table` / `joined_generated_corpus`, `joined_by_split_and_value`, `training_rows_contributed`,
  `validation_rows_contributed`, reasons per not-joined label; writes `training-input.json`; `report.md` gets a
  "Generated-recipe labels" section and the training-input table. New flags: `--corpus-scan-dir` (default
  `C:/MajorProject/corpus/scan`), `--recipe-roots`, `--dry-run` (inputs + label assembly only, no model fitted),
  `--compare-manifest` (input sha256 and label counts against an earlier run; graphs compared on decompressed
  content because the gzip header carries a write time).
- `triage/model_registry.py`: `compare --run-id RUN` (read only): per kind, the run's entry and its parent (old)
  with validation PR-AUC, the promotion-v1 decision, test and test_curated PR-AUC (95 % family-bootstrap interval)
  and recall@10 / @25. `promotion_decision` is untouched.

## Dry run on the real snapshot v3 (no model fitted)

    python -m triage.p5_retrain --run-id p5-v3-dryrun --verifier-labels C:/MajorProject/AMASCA/artifacts/labels/v3 \
        --models-root artifacts/models --dry-run \
        --compare-manifest C:/MajorProject/AMASCA/artifacts/models/p5-retrain-v3/manifest.json --threads 2

(worktree `artifacts/`, main checkout read only.) Output, verbatim:

```
verifier snapshot v3 sha256 962837235c169e1d...: 229 records, 15 usable labels
generated-recipe labels -> corpus rows: {"train": {"POSITIVE": 0, "NEGATIVE_SCOPE": 0}, "validation": {"POSITIVE": 0, "NEGATIVE_SCOPE": 0}}, not joined 0 {}
inputs built in 16s: {'sources_raw_found': 481, 'sources_with_compiler': 481, 'fallback:finding is not inside a function (contract / variable / pragma level)': 15955, "fallback:no node of the finding's function appears in the Slither JSON": 3457, 'graph_extracted': 24106}
input findings: same as p5-retrain-v3
input labels: same as p5-retrain-v3
input labels_meta: same as p5-retrain-v3
input source_families: same as p5-retrain-v3
input splits: same as p5-retrain-v3
input meta: same as p5-retrain-v3
input graphs: differs as p5-retrain-v3 (decompressed content same: True)
label counts unmatched_as_0: same as p5-retrain-v3
label counts unmatched_excluded: same as p5-retrain-v3
label counts unmatched_annotated_types: same as p5-retrain-v3
```

v3 has 0 generated labels, so 0 verifier corpus rows; its 15 POSITIVE labels are case / fixture findings (not
joined, `finding_id not in the benchmark findings table`, as in p5-retrain-v3). Benchmark path unchanged: six input
sha256 identical to p5-retrain-v3, graphs identical in content (only the gzip header differs), label counts of all
three settings identical. Training input, setting `unmatched_as_0` (C1 = C2 here):

| split | benchmark pos | benchmark neg | verifier pos | verifier neg |
|---|---:|---:|---:|---:|
| train | 4325 | 24632 | 0 | 0 |
| validation | 682 | 5405 | 0 | 0 |
| test | 928 | 7065 | 0 | 0 |

Read-only check of the 28 generated recipes of `gen-sel-20261217` against the corpus scan (steps 3 and 5 only, no
labels exist yet): all 28 have `build_sha256` equal to the recipe source sha256; 27 identify exactly one tested
finding; 1 (`src-bd6430998459be5e`, two `arbitrary-send-erc20` findings on the tested function) would be not joined
with `several corpus findings on the tested function and category`.

Registry compare on the real registry (read only), `python -m triage.model_registry --registry
C:/MajorProject/AMASCA/artifacts/models/registry.json compare --run-id p5-retrain-v3`: C1 old / new val PR-AUC
0.8930 / 0.8930, test 0.8913 / 0.8913, test_curated 0.7203 [0.566, 0.880] / same; C2 1.0000 / 1.0000, test
0.9688 / 0.9688, test_curated 0.7423 [0.640, 0.841] / same (the numbers of `p5-retrain-handoff.md`).

## Commands for the lead after snapshot v4 exists (CPU only; p5-retrain-v3 took 1032 s for `unmatched_as_0`)

```bash
cd C:/MajorProject/AMASCA        # after this PR merges
export PATH="$HOME/.foundry/bin:/c/MajorProject/AMASCA/.venv/Scripts:$PATH"
python -m evidence.labels show
# 1. dry run: how many v4 labels became rows (train / validation per value), reasons for the rest; inputs vs v3
python -m triage.p5_retrain --run-id p5-v4-dry --verifier-labels artifacts/labels/v4 --models-root artifacts/models-dry \
    --dry-run --compare-manifest artifacts/models/p5-retrain-v3/manifest.json
# 2. retrain C1 + C2 on benchmark + v4 (same seeds, settings, splits, selection on validation)
python -m triage.p5_retrain --run-id p5-retrain-v4 --verifier-labels artifacts/labels/v4 --epochs 30 --boot 1000 \
    --threads 4 --compare-manifest artifacts/models/p5-retrain-v3/manifest.json
# 3. promotion-v1 (unchanged), then old vs new: validation PR-AUC, decision, test and Curated test metrics
python -m triage.model_registry decide --candidate artifacts/models/p5-retrain-v4
python -m triage.model_registry compare --run-id p5-retrain-v4
```

`artifacts/models/p5-retrain-v4/training-input.json` and `report.md` hold the rows by origin, split and label value
for C1 and C2, and the C2 withheld count. With verifier rows, `--compare-manifest` reports the label counts as
different (expected) while the benchmark inputs stay the same.

## Tests (real output, `.venv` Python 3.11, OMP_NUM_THREADS=2)

`tests/ml/test_p5_corpus_rows.py` (8, synthetic only): train POSITIVE -> train row, validation NEGATIVE_SCOPE ->
validation row, the tested finding and never the other one; test-split label excluded and a recipe claiming train
for a test family refused, a forced test row caught by `check_no_test_leak`; PENDING / UNLABELED never a row; join by
id / sha256 (two findings on the tested function, tampered recipe, wrong label source, recipe finding id differs);
build sha256 mismatch; dry run: merge counts, training-input report, meta row equals `detector_meta` of the raw
detector with the scan compiler and index line count; tiny end-to-end training with a C2-withheld row and the
report text; no generated labels keeps the benchmark inputs (no verifier files, no extra hashes).

```
python -m unittest discover -s tests/ml
Ran 86 tests in 5.182s
OK
python -m unittest discover -s tests/data
Ran 190 tests in 20.429s
OK (skipped=1)
python -m unittest discover -s tests/pipeline
Ran 28 tests in 3.444s
OK
```

## Limitations

- The corpus-row path has run on synthetic data only; v4 is its first real input. The dry run (step 1) shows the
  real join counts and reasons before any training.
- Only the tested finding of a corpus contract is added (labelled); the contract's other findings are not added as
  unknown rows, so pools change only by labelled rows.
- Verifier rows change the train and validation label sets: promotion-v1 compares validation PR-AUC on each run's
  own validation labels (as documented in `p5-retrain-handoff.md`); the label counts of both are in the decision.
- A verifier label on a corpus finding that is also a benchmark-table row overrides that row's benchmark label and
  is counted as verifier in the training-input report.
- `unmatched_excluded` stays untrainable unless v4 brings NEGATIVE_SCOPE rows into train.
- C2-withheld rows stay in the evaluation pools (C1 and C2 keep the same pools, so their numbers stay comparable).
- The evidence recipe copy is read through the absolute manifest path recorded in `decisions.jsonl` (main
  checkout); elsewhere the recipe roots fallback is used, with the same sha256 check.

## Unresolved

- None of the new code is exercised on real generated labels yet (no snapshot with generated labels exists).
- 1 of the 28 current generated recipes cannot identify its tested finding (two findings of one detector on the
  tested function); if it is confirmed, its label is counted as not joined. Recording the selected finding id in the
  generation block would remove the ambiguity (generator change, not done here).

## Addendum (2026-12-17): snapshot v4 has no train-split labels, no retrain

Snapshot v4 (`artifacts/labels/v4`): 1,629 records, POSITIVE 0, NEGATIVE_SCOPE 0, UNLABELED 1,629 (train 596,
validation 510, test 90, unassigned 433). The retrain condition (train-split POSITIVE or NEGATIVE_SCOPE labels) is
not met, so `p5-retrain-v4` was not trained and the registry is unchanged (promoted C1 / C2 = `p5-retrain-v3`).

Dry run, real output:

```
python -m triage.p5_retrain --run-id p5-v4-dry --verifier-labels artifacts/labels/v4 --models-root artifacts/models-dry \
    --dry-run --compare-manifest artifacts/models/p5-retrain-v3/manifest.json
```

C1 and C2: `verifier:POSITIVE 0`, `verifier:NEGATIVE 0` in train, validation and test (C2 train benchmark:POSITIVE
4,325, validation 682, test 928). Inputs (findings, labels, labels_meta, source_families, splits, meta) and all
label-count settings are the same as `p5-retrain-v3`; graphs differ only in compressed bytes (decompressed content
same). Verifier labels still contribute 0 training rows. The new corpus-row join has still not run on a real label.
