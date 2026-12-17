# Results page handoff (P8.1 / P8.3 support, 2026-12-17)

Branch `blockchain/results-page`. A static offline results page built from existing run outputs.
Owner: Member 1 (`dashboard/results/` only; the rest of `dashboard/` is untouched).

## Files
- `dashboard/results/__init__.py`, `dashboard/results/build.py`: the builder.
- `tests/pipeline/test_results_page.py`: 6 tests on synthetic fixture inputs.

## Command
```
.venv\Scripts\python.exe -B -m dashboard.results.build --artifacts C:/MajorProject/AMASCA/artifacts ^
    --corpus C:/MajorProject/corpus --demo-run C:/MajorProject/AMASCA/artifacts/p5-cycle-multiowned-faulty ^
    --out artifacts/results-page/index.html
```
- Output: one self-contained HTML file (inline CSS and SVG, no script, no network, no CDN). Default output is
  `<repo>/artifacts/results-page/index.html`, which is gitignored with the rest of `artifacts/`. The page is not
  committed (it is regenerated from run outputs; it holds no corpus source text).
- The builder stops with an error if the page is over 5 MB.
- `--demo-run` is optional; the default is the newest `artifacts/*/report.json` with a CONFIRMED job.
  `--selection-summary` / `--batch-summary` default to the newest `gen-sel-*/selection/summary.json` and
  `gen-batch-*/generated-batch-summary.json`. `--cases-dir` defaults to `verification/cases` of this checkout.
  `--funnel` defaults to `<artifacts>/p42a-funnel/funnel.json` (output of `data/p4_funnel.py`); `--corpus` is only
  used to print the command that produces a missing funnel (the builder never runs the funnel itself).

## Integrity rules in the builder
- Every number is copied from an input file. The only numbers the builder computes are record counts of cited
  inputs (registry entries, cases per review status, label-snapshot sources); they are underlined and marked
  "counted" on the page.
- Every section cites its input paths with sha256; an "All inputs read" list closes the page.
- A missing input renders `not available (input missing: <path>)`, never 0. A missing verdict renders
  `unknown (no verdict: <execution_status> / <reason_code>)`; a generated recipe without a confirming run renders
  `unknown (no confirming run)`. Model scores and PR-AUC are labelled as model scores, separate from verdicts.
- Current label snapshot = the version referenced by the currently promoted registry models (not hard-coded).
- Generated batch: only entries already in the summary are shown; run directories without an entry are listed as
  in progress with no outcome.

## Tests (real output)
```
.venv\Scripts\python.exe -B -m unittest tests.pipeline.test_results_page -v
test_default_demo_run_is_newest_confirmed ... ok
test_every_number_comes_from_an_input ... ok
test_missing_inputs_render_not_available ... ok
test_no_external_urls ... ok
test_size_limit ... ok
test_unknown_verdict_renders_unknown ... ok
Ran 6 tests in 0.233s
OK

.venv\Scripts\python.exe -B -m unittest discover -s tests/pipeline
Ran 34 tests in 2.599s
OK
```
The number-provenance check (every number in the visible text, excluding the sha256 citation lists and the marked
counts, must appear as a number in one of the input files) was also run against the real page below: 36 inputs,
0 numbers not found in the inputs.

## What the real build showed (2026-12-17, main-checkout artifacts read-only)
Output `artifacts/results-page/index.html`, 75,681 bytes, 36 input files read.
- a. Dataset funnel (`artifacts/p42a-funnel/funnel.json`): inventory 776,201; scan set 100,000; compiled 95,136;
  scanned 94,875; sources with findings 94,875; findings 4,054,554. Per split (train / validation / test scan set
  69,823 / 15,045 / 15,132), per solc major, scan statuses (compile_blocked 1,388, compile_failed 3,476,
  scan_failed 260, scan_timeout 1), scan-set rows without a result 0.
- b. Models (`artifacts/models/registry.json`): 4 entries. Currently promoted C1 = `C1:p5-retrain-v3/unmatched_as_0`
  (seq 2), C2 = `C2:p5-retrain-v3/unmatched_as_0` (seq 3), both on label snapshot v3. Validation / test PR-AUC (seed
  mean): C1 0.8930 / 0.8913, C2 1.0000 / 0.9688 (same for the p43c baseline entries; promotion-v1 delta +0.0000).
  Other test pools (curated, SolidiFI) in a collapsed table.
- c. Label snapshots: v1 (0 POSITIVE, 172 UNLABELED), v2 (7 POSITIVE, 165 UNLABELED), v3 marked current
  (15 POSITIVE, 0 NEGATIVE_SCOPE, 214 UNLABELED; test 8 POSITIVE / 76 UNLABELED, unassigned 7 / 138), with attempt
  outcomes and 40 sources per snapshot.
- d1. Cases: 23 case.json files, 6 AUTO_VALIDATED, 17 UNREVIEWED; per case the case-manifest (p6-cases-20261208)
  reference-trigger outcome on faulty and patched, the automated-validation result (4 qualify in the av14b2 seed
  runs; sb-multiowned and sb-unprotected0 were validated earlier on other seed runs), and per seed-run details.
  Case funnel: picked 44, compiled 43, recipe_built 23, accepted 0.
- d2. Generated recipes: selection gen-sel-20261217 (candidates 46,817, fillable 1,378, selected 150 = 120 by rank
  + 30 exploration; train 107 / validation 43; reentrancy 141 / access-control 9; stage A skip reasons; stage C
  GENERATED 14, LEGITIMATE_CHECK_FAILED 133, COMPILE_FAILED 1, LIBRARY_LINKING_REQUIRED 1, MULTIPLE_CANDIDATES 1).
  Batch gen-batch-20261217 (still running): status counts not_accepted 3 at build time, each failing
  original_violated / control_clean / reproducible_seeds, confirmation unknown; one directory without a summary entry
  listed as in progress.
- e. Trace (p5-cycle-multiowned-faulty): finding `case:access-control:sb-multiowned:faulty` -> rank 1, model score
  0.7412 (xgboost-ranker p5-retrain-v3 seed0) -> check sequence of 3 steps (deploy Helper, call setOwner($actor),
  call withdrawAll()) for ACCESS-INTEGRITY-02 -> CONFIRMED / PROPERTY_VIOLATION_REPLAYED, replays [true, true] ->
  registry record 1 (block 3), report hash and evidence manifest hash shown, registry verify ok true, bundle valid
  true, revoked false. The 4 other findings of that run show as unknown (no verdict: UNSUPPORTED /
  UNSUPPORTED_TARGET).

## Limitations
- Case reference outcomes come from the case manifest run (p6-cases-20261208, recipes then unreviewed); later
  re-runs appear through `auto_validation.json` per seed run, not as a merged "latest" column.
- The page is a snapshot: the generated batch was still running, so its numbers change on the next build.
- Bar charts are plain inline SVG with a table of the same values beside each one; no interactivity.
- The funnel is read, not recomputed; a stale `funnel.json` is shown as is (its sha256 is cited).

## Next
The lead re-runs the builder after label snapshot v4 and the 14B demo runs (pass the new run with `--demo-run`).

## Unresolved
None.

## Addendum (2026-12-17): rebuild after snapshot v4 and the 14B demo runs

```
python -B -m dashboard.results.build --artifacts C:/MajorProject/AMASCA/artifacts --corpus C:/MajorProject/corpus \
    --demo-run C:/MajorProject/AMASCA/artifacts/demo-multiowned-faulty --out artifacts/results-page/index.html
```

Output `artifacts/results-page/index.html` (gitignored): 91,527 bytes, 37 inputs read. The page now shows snapshot
v4 (1,629 records, POSITIVE 0 / NEGATIVE_SCOPE 0 / UNLABELED 1,629; by split train 596, validation 510, test 90,
unassigned 433), the finished batch `gen-batch-20261217` (28 not accepted), and the trace from the 14B demo run
`demo-multiowned-faulty` (rank 1, score 0.7412 -> CONFIRMED / PROPERTY_VIOLATION_REPLAYED -> registry record,
verify ok). The "batch still running" limitation above no longer applies.

## Rebuild after snapshot v5 (2026-12-17, branch `blockchain/results-page-v5`)

Change: the label section marks the highest version built as `(latest)`, next to `(current)` (the snapshot the
promoted models were trained on). Before, a newer snapshot that no model uses yet carried no marker.
Test: `test_every_number_comes_from_an_input` also checks the `(latest)` marker.

```
.venv\Scripts\python.exe -B -m dashboard.results.build --artifacts C:/MajorProject/AMASCA/artifacts ^
    --corpus C:/MajorProject/corpus --cases-dir C:/MajorProject/AMASCA/verification/cases ^
    --out C:/MajorProject/AMASCA/artifacts/results-page/index.html
```

Output `artifacts/results-page/index.html` (gitignored): 102,081 bytes, 38 inputs read, sha256
`7ba317e4b30ddacb4cd460b84327eae443a79aba2bac85c487886addebf31d63`. It parses as one HTML document, with no script
and no external URL. Checked against `docs/status.md`:
- funnel 776,201 / 100,000 / compiled 95,136 / scanned 94,875 / findings 4,054,554 (status P4.1 / P4.2a);
- promoted C1 / C2 `p5-retrain-v3` on snapshot v3 `(current)`, C1 validation / test PR-AUC 0.8930 / 0.8913,
  C2 1.0000 / 0.9688 (status P5.2);
- snapshot v5 `(latest)`: POSITIVE 15, NEGATIVE_SCOPE 0, UNLABELED 1,614; by split test 8 / 82, unassigned 7 / 426,
  train 0 / 596, validation 0 / 510 (status P5.1, [case-positives-v5-handoff.md](case-positives-v5-handoff.md));
- cases 6 AUTO_VALIDATED, 17 UNREVIEWED (status P6.1); generated batch `gen-batch-20261217` 28 not accepted
  (status P5.1+); trace from demo run `demo-multiowned-faulty` (CONFIRMED, status P3.3).
