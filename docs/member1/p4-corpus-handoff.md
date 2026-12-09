# P4.1 / P4.1b / P4.1c / P4.1d corpus, families, splits and scan set: handoff (branches `member2/p4-corpus`, `blockchain/p4-fixes`, `blockchain/p4-split-strata`)

Owner: Member 1 (P4 dataset and ML work moved from Member 2 on 2026-12-09; branch names below are historical).

From `main` at `774497d`. Corpus data is outside the repository (`C:/MajorProject/corpus/`); only ids, hashes
and counts are committed (`data/splits/`). Every number below is read from the run outputs (`index_stats.json`,
`family_stats.json`, `provenance.json`, `libs.json`, `data/splits/*`, `artifacts/p4b-pilot-20261209/pilot/report-*.json`).
P4.1 figures ("before") are from the first P4.1 run (`e6bf073`) and its saved stats (`*.p41.json` next to the corpus).

## P4.3b (2026-12-10, branch `blockchain/p4-benchmark-labels`): SolidiFI no longer forced to TEST

`FORCED_TEST` is now SmartBugs Curated and verification/cases only; SolidiFI families go through the strata
assignment like the rest (SolidiFI becomes a train / validation label source; 0 SolidiFI families share a family
with a Curated or case source). Rebuilt `p4-splits.json` and the scan-set split labels: families train 116,038
(70.00 %) / validation 24,835 (14.98 %) / test 24,898 (15.02 %); sources unchanged 542,630 / 116,830 / 116,741;
forced-TEST families 174 (was 505); scan set same 100,000 rows, ids, order, hashes and families, 31,088 rows changed
split (train 69,823 / validation 15,045 / test 15,132). Details: `docs/member1/p4-benchmark-labels-handoff.md`.

## P4.1d (2026-12-10, branch `blockchain/p4-split-strata`): family-size strata splits

**Rule** (`data/p4_corpus.assign_splits`, seed 20261209): families are grouped into size strata by source count
(`1`, `2-5`, `6-50`, `51-1000`, `>1000`; `family_stratum`). Families holding a SmartBugs Curated, SolidiFI or
verification/cases source are TEST first (unchanged; they count towards test in their stratum). Inside each stratum the
rest are taken in seeded order `u = sha256(f'{seed}:{family_id}')` (in `>1000`: largest first, seeded ties), each into
the split furthest below its 70/15/15 target by the stratum's source count. A family is one unit. The manifest keeps
schema `amasca.p4-splits/v1` (same fields; adds `counts.families_pct` and `family_strata`).

Whole corpus (776,201 sources, 165,771 families; strata 1: 100,436, 2-5: 52,719, 6-50: 11,537, 51-1000: 1,015, >1000: 64 families):

| split | families before (P4.1c) | families after | sources before (P4.1c) | sources after |
|---|---|---|---|---|
| train | 56,471 (34.07 %) | 116,026 (**69.99 %**) | 543,341 (70.00 %) | 542,630 (**69.91 %**) |
| validation | 54,419 (32.83 %) | 24,862 (**15.00 %**) | 116,430 (15.00 %) | 116,830 (**15.05 %**) |
| test | 54,881 (33.11 %) | 24,883 (**15.01 %**) | 116,430 (15.00 %) | 116,741 (**15.04 %**) |

Forced-TEST families: 505 (all TEST before and after). 0 families in more than one split. Per stratum (family % / source %
train-validation-test): 1: 70.0-15.0-15.0 / same; 2-5: 69.9-15.0-15.0 / 70.0-15.0-15.0; 6-50: 70.2-14.8-15.0 /
70.0-15.0-15.0; 51-1000: 70.9-14.9-14.2 / 70.0-15.0-15.0; >1000 (64 families): 46.9-26.6-26.6 / 69.7-15.2-15.1.

**Scan set:** only the split labels changed. Checked old vs new `p4-scan-set.json.gz`: same 100,000 rows, same source ids
in the same order, same normalised / raw hashes and family ids, all header fields and non-split counts equal; 71,255 rows
changed split. Split counts: before train 35,322 / validation 32,210 / test 32,468; **after train 69,845 / validation
14,984 / test 15,171**. Every scan-set split equals its family's split in `p4-splits.json`. `<corpus>/index.jsonl` was
rewritten by `splits` (split field only).

**Running P4.2 scan:** it was started from the old scan set, so the `split` field in its `results.jsonl` rows (and in
Finding side data derived from them) is the **old** split. Consumers must join the split by `source_id` / `family_id`
from `data/splits/p4-splits.json` or the scan set, never from `results.jsonl`. The scanned sources are the same.

Tests: `python -m unittest discover -s tests/data` -> `Ran 138 tests ... OK (skipped=1)` (the SmartBugs pilot class skips
without local data); new class `SplitStrata` (stratum bounds, determinism and seed sensitivity, family and source ratios
within 1-1.5 points of 70/15/15 overall and per populous stratum, benchmark / case families forced to TEST, no family in two
splits); the heavy-tail balance test now also checks family shares. `tests/ml`: `Ran 39 tests ... OK`.

Command: `python -m data.p4_corpus splits && python -m data.p4_corpus scanset`.

## P4.1c (2026-12-10, branch `blockchain/p4-fixes`): unit reordering, size-aware splits

**Preprocessing for flattened bundles is now `strip_imports+dedupe_spdx+reorder_units+dedupe_pragmas`** (`data/p4_corpus.PREPROCESSING`;
the index field was rewritten for all 144,994 flattened sources; index hashes stay those of the original text).
- `reorder_units` (`data/p4_libs.py`): top-level contract / interface / library blocks (found on comment- and string-masked
  text, brace matched) are reordered so every base precedes its derived contracts (hard edges, from the `is` list) and,
  where no cycle prevents it, every used unit precedes its users (soft edges: unit names used in the body); original
  order otherwise. Other file-level text (pragmas, blanked imports, file-level structs / functions / constants) stays first
  in its original order. Blocks are whole lines and carry their leading comments. Text already in order is unchanged.
  `reorder_units_map` / `preprocess_map` return a line map (build line -> original line), so scanner locations on the build
  copy map back to the indexed text (`map_line`). Line count is unchanged; line positions are not.
- `dedupe_pragmas`: keeps the first `pragma experimental X;` per feature and the first ABI coder selection
  (`pragma abicoder ...;` or `pragma experimental ABIEncoderV2;`); the rest are blanked (same length).

**Pilot re-run (`artifacts/p4c-pilot-20261210/`, report `pilot/report-after.json`)**: the same 2,000 sources as
`p4b-pilot-20261209` (selected under the P4.1b splits; under the new splits not all are TRAIN; this keeps the comparison
paired), build copies re-derived with the new chain, libraries on, 16 workers, compile + scan, run once.

| solc major | selected | P4.1b after (strip + SPDX) | rate | **P4.1c (+ reorder + pragmas)** | **rate** |
|---|---|---|---|---|---|
| 0.4 | 262 | 245 | 93.5% | 249 | **95.0%** |
| 0.5 | 104 | 92 | 88.5% | 98 | **94.2%** |
| 0.6 | 253 | 197 | 77.9% | 241 | **95.3%** |
| 0.7 | 100 | 58 | 58.0% | 97 | **97.0%** |
| 0.8 | 1,265 | 703 | 55.6% | 1,212 | **95.8%** |
| unknown | 16 | 0 | 0% | 0 | 0% |
| **all** | **2,000** | **1,295** | **64.75%** | **1,897** | **94.85%** |
| flattened | 678 | 34 | 5.0% | **636** | **93.8%** |
| none | 1,322 | 1,261 | 95.4% | 1,261 | 95.4% |

Outcomes: compiled 1,897; compiler failed 73; blocked 30 (16 without a pragma). First compiler error of the 42 flattened
failures (from the preflight reports): 10 internal compiler errors, 5 missing override specifiers, 3 "identifier not found or not unique",
3 EVM-profile mismatches (`shr` / `chainid` under the fixed profile), 2 "identifier already declared", 1 duplicate experimental
feature (quoted `pragma experimental "ABIEncoderV2";`; `dedupe_pragmas` now also matches quoted values, fixed after this
pilot and not re-measured), the rest single cases.
Scan: 1,896 of 1,897 compiled sources scanned (1 scan failure). 82,128 Slither detector results, mean 43.32 / median 32 per
scanned contract (unverified scanner observations, not labels). Time: compile mean 0.568 s (p95 1.032 s); scan mean 7.04 s
(p95 8.88 s). Wall: compile 319.7 s, scan 843.7 s, **total 1,163.4 s for 2,000 sources at 16 workers**. The per-scan times are
much lower than in the P4.1b pilot (mean 22.5 s, p95 116.2 s) on the same machine and worker count; the cause was not
investigated (the P4.1b scan may have run with other load on the machine). Both are measured values.

**Splits (seed 20261209), size-aware rule** (`assign_splits`): forced-TEST families (benchmark / case sources) first; the rest
largest first (ties in seeded hash order), each into the split furthest below its 70/15/15 target by source count.

| | train | validation | test |
|---|---|---|---|
| sources P4.1b (hash) | 576,960 (74.33%) | 91,665 (11.81%) | 107,576 (13.86%) |
| **sources P4.1c** | **543,341 (70.00%)** | **116,430 (15.00%)** | **116,430 (15.00%)** |
| families P4.1c | 56,471 (34.1%) | 54,419 (32.8%) | 54,881 (33.1%) |

Gate check on the full index: 0 families in more than one split; all 941 benchmark / case sources are TEST (505 forced families).
**Scan set rebuilt** with the same rules: the same 100,000 sources from 80,142 families (selection does not depend on the split);
split labels now train 35,322 / validation 32,210 / test 32,468.

**ML loaders:** `triage/ml_data.read_json` / `read_jsonl` read `.json.gz` / `.jsonl.gz` as well as plain files; `load_inputs`
(used by `triage.train_xgb` and `triage.gnn.train_gnn`) uses them, so `--source-families data/splits/p4-scan-set.json.gz` works.

**P4.2 time projection (from this pilot's wall time):** 100,000 sources ≈ 1,163.4 × 50 = 58,170 s ≈ **16.2 h** at 16 workers
(P4.1b-pilot-based estimate was 32.0 h). The real figure comes from `C:/MajorProject/corpus/scan/progress.log`.

Commands:
```bash
python -m data.p4_corpus splits && python -m data.p4_corpus scanset
python -m data.p4_pilot --run-id p4c-pilot-20261210 --workers 16 --libs C:/MajorProject/corpus/libs --preprocess --tag=-after
```
(the `p4c-pilot-20261210/pilot/` directory was prepared from the P4.1b pilot's `selection.json` and `sources/`, with
`preprocessing` re-derived from `PREPROCESSING` and build copies rewritten by `write_build_copies`.)

Tests (P4.1c): tests/data Ran 133, OK (skipped=1); tests/ml Ran 39, OK; tests/evaluation Ran 6, OK; tests/integration Ran 14, OK.
New: `test_reorder_units_bases_first_and_line_map`, `test_reorder_units_keeps_ordered_text`, `test_dedupe_pragmas_quoted_value`, `test_size_aware_balance_with_large_families`
(tests/data/test_p4_corpus.py); tests/ml/test_p4_gzip_inputs.py (3).

## Targets vs actual

| tier | target | P4.1 | P4.1b | P4.1c actual | status |
|---|---|---|---|---|---|
| 1 inventory, unique by raw sha256 | 500,000+ | 335,218 | 811,713 | **811,713** | **met** |
| 1 inventory, unique by normalised hash | (reported) | 323,951 | 776,201 | **776,201** | |
| splits | every family assigned, close to 70/15/15 | 68.2 / 10.0 / 21.8 % of sources | 74.33 / 11.81 / 13.86 % | **70.00 / 15.00 / 15.00 %** of sources; P4.1d: **69.91 / 15.05 / 15.04 %** sources, **69.99 / 15.00 / 15.01 %** families | **met** |
| 2 scan set | 100,000+, ≤3 per family, from none / resolvable / flattened sources | 100,000 | 100,000 | **100,000** (80,142 families) | met |
| pilot | 2,000 from the scan set | 2,000, 53.0% compiled | 2,000, 64.75% compiled | same 2,000, **94.85% compiled** | run, below |
| 3 findings | | pending | pending | pending P4.2 scan (`data/p4_scan.py`) | no numbers yet |
| 4 verified labels | | pending | pending | pending verifier | no numbers yet |

## 1. Inventory and sources

Sanctuary chains were listed with `gh api users/tintinweb/repos` (repository size, KB): ethereum 15,271,457; bsc 3,773,306;
polygon 2,866,777; avalanche 1,770,959; arbitrum 673,170; fantom 133,175; optimism 70,815; tron 59,194; celo 10,141.
They were added in that order (`data/p4_download.py`, `SANCTUARY_PINS`; same shallow sparse clone of `contracts/mainnet`,
pinned commit, file count). Cumulative unique raw sha256 (`index_stats.json`, `unique_raw_sha256_cumulative`):

| added | cumulative raw-unique |
|---|---|
| smartbugs-wild, smartbugs-curated, solidifi, amasca-cases | 48,342 |
| + sanctuary-ethereum | 335,218 |
| + sanctuary-bsc | **685,600** (past 500,000) |
| + sanctuary-polygon (margin chain) | **811,713** |

`sanctuary-avalanche` was cloned in the same run (36,648 `.sol` files, commit `ede8e9c`) but is **not indexed**: bsc
alone passes 500,000 and polygon is the one margin chain. The decision is recorded in `provenance.json` (`inventory_selection`).

| dataset | revision | license | identity | `.sol` files read | unique raw sha256 | unique normalised |
|---|---|---|---|---|---|---|
| SmartBugs Wild | `91ec175` | Apache-2.0 | zip sha256 `8ec4ab0f9544…` | 47,398 | 47,398 | 47,011 |
| sanctuary-ethereum `contracts/mainnet` | `015d010` | none declared (local use only, not redistributed) | git tree `198a8e8d4cee…` | 344,250 | 308,492 | 299,083 |
| sanctuary-bsc `contracts/mainnet` | `74cf9ca` | none declared (local use only, not redistributed) | git tree `8d5238e4109d…` | 364,006 | 352,575 | 338,409 |
| sanctuary-polygon `contracts/mainnet` | `5e5bbae` | none declared (local use only, not redistributed) | git tree `62cb17af9dfb…` | 144,061 | 131,930 | 126,992 |
| SmartBugs Curated (TEST only) | `230e649` | Apache-2.0 | zip sha256 `c983c17b62b9…` | 143 | 143 | 142 |
| SolidiFI (TEST only) | `72ab2fc` | not declared (NOASSERTION) | zip sha256 `a0a9483ce1a2…` | 1,700 | 680 | 678 |
| verification/cases (TEST only) | repo | project | repo files | 138 | 138 | 138 |
| sanctuary-avalanche | `ede8e9c` | none declared | git tree `16cf77a38509…` | downloaded, not indexed | — | — |
| DISL decomposed | `2d5770a` | MIT | — | 0 (not obtained) | — | — |
| Slither-Audited | `1359410` | MIT | — | 0 (not obtained) | — | — |

Totals: 901,696 files read; **811,713 unique raw sha256; 776,201 unique normalised**. Per-dataset columns overlap
(a source in two datasets counts once in each, once in the totals). **HF retry:** not attempted, `HF_TOKEN` was not set
in the environment; DISL and Slither-Audited stay not obtained (resume: `python -m data.p4_download --out C:/MajorProject/corpus --only disl slither-audited`).

## 2. Compile rate: imports

- **Libraries (`data/p4_libs.py`, `C:/MajorProject/corpus/libs/`, `libs.json`):** pinned OpenZeppelin releases, MIT, fetched once as
  GitHub archives at these commits; only `contracts/` is kept (npm package layout).

  | package | tag | commit | archive sha256 | `.sol` |
  |---|---|---|---|---|
  | @openzeppelin/contracts | v2.5.1 | `837828967a98` | `fef42671ea7a…` | 152 |
  | @openzeppelin/contracts | v3.4.2 | `8e0296096449` | `37e32505edef…` | 140 |
  | @openzeppelin/contracts | v3.4.2-solc-0.7 | `04695aecbd4d` | `440922abe2d8…` | 140 |
  | @openzeppelin/contracts | v4.9.6 | `dc44c9f1a4c3` | `fab0020379e0…` | 263 |
  | @openzeppelin/contracts | v5.0.2 | `dbb6104ce834` | `bee78702745b…` | 217 |
  | @openzeppelin/contracts-upgradeable | v3.4.2 / v3.4.2-solc-0.7 / v4.9.6 / v5.0.2 | `8be338502250` / `e0683346f70d` / `2d081f24cac1` / `723f8cab09cd` | `13c0f91670a4…` / `c28644207f84…` / `47d84bb140da…` / `7154439f2ec9…` | 134 / 134 / 259 / 132 |

  Era rule (lowest version the first pragma admits): 0.5 → 2.5.1; 0.6 → 3.4.2; 0.7 → 3.4.2-solc-0.7; 0.8.0–0.8.19 → 4.9.6 (else 5.0.2);
  0.8.20+ → 5.0.2 (else 4.9.6); "else" only when every library import exists in that release and not the first. 0.4 gets none.
  `auditor/build_preflight.py` takes an optional `libraries` resolver: library files enter the standard-JSON input under their
  import path (equivalent to the remapping `@openzeppelin/contracts/=<libs>/contracts@<tag>/`, which is recorded per source
  as `library_release` and `remappings`); the compiler still reads no files.
- **import_status (index field)** and **preprocessing (index field):**

  | status | meaning | sources | preprocessing |
  |---|---|---|---|
  | none | no import | 572,334 | — |
  | flattened | every imported unit (file name without `.sol`) is declared as contract / interface / library in the same text | 144,994 | `strip_imports+dedupe_spdx` |
  | resolvable | every import is a file of the chosen library release, or a relative file next to the source in its dataset | 46 | — |
  | unresolved | anything else (relative imports of files not in the corpus, other packages, unparsable imports) | 58,827 | — |

  Flattened is checked before library resolution (sanctuary concatenates every file of a multi-file verified source into one
  file and keeps the `import` lines; adding a library copy would declare the units twice). Before "flattened" existed, the same
  rule gave 2,185 resolvable and 201,682 unresolved: almost all "resolvable" sources were such bundles.
  **Preprocessing** is build-time only: `strip_imports` blanks every import statement, `dedupe_spdx` blanks every
  `SPDX-License-Identifier:` marker after the first (solc ≥ 0.6.8 rejects more than one); both keep the length and line numbers.
  The index keeps the hashes of the original text; the pilot writes build copies to `pilot/build/` and records `build_sha256`.

- **Pilot (`artifacts/p4b-pilot-20261209/`), same selection rule as P4.1** (2,000 TRAIN sources from the scan set, stratified
  by dataset × pragma major; this selection has 1,322 `none` and 678 `flattened`). Same 2,000 sources, two compile passes, 16 workers:
  *before* = no libraries, no preprocessing (`report-before.json`); *after* = libraries + preprocessing (`report-after.json`).

  | solc major | selected | before compiled | before rate | after compiled | after rate | P4.1 pilot rate (other selection) |
  |---|---|---|---|---|---|---|
  | 0.4 | 262 | 245 | 93.5% | 245 | 93.5% | 93.2% |
  | 0.5 | 104 | 92 | 88.5% | 92 | 88.5% | 75.6% |
  | 0.6 | 253 | 190 | 75.1% | 197 | 77.9% | 62.8% |
  | 0.7 | 100 | 56 | 56.0% | 58 | 58.0% | 43.0% |
  | 0.8 | 1,265 | 678 | 53.6% | 703 | 55.6% | 34.2% |
  | unknown | 16 | 0 | 0% | 0 | 0% | 0% |
  | **all** | **2,000** | **1,261** | **63.05%** | **1,295** | **64.75%** | 53.0% |

  By import_status (after): none 1,261 / 1,322 (95.4%); flattened 34 / 678 (5.0%). No source in this selection used a library
  release (`library_release`: none for all 2,000): the scan set has only 25 resolvable sources.
  Most of the gain over the P4.1 pilot comes from excluding unresolved sources from the scan set, not from libraries.
  A first *after* pass with `strip_imports` only compiled 2 of 678 flattened sources (660 failed on "Multiple SPDX license
  identifiers"); `dedupe_spdx` was added and the pass re-run once (time-box). First compiler error of each
  of the 675 compiler failures in the after pass (638 of them flattened): 597 "Definition of base has to precede definition of
  derived contract" (concatenation order), 21 duplicate experimental pragma, 15 ABI coder selected twice, 10 internal compiler
  errors, 7 EVM-profile mismatches, the rest single cases.
  After-pass outcomes: compiled 1,295; compiler failed 675; blocked 30 (16 without a pragma).

  Scan (after): 1,294 of 1,295 compiled sources scanned (99.92%; 1 scan failure), 64.7% of selected. 53,074 Slither detector
  results, mean 41.02 / median 30 per scanned contract: unverified scanner observations, not labels.
  Time: compile mean 1.392 s (p95 2.703 s); scan mean 22.5 s (p95 116.2 s); per selected contract mean 15.97 s (p95 83.1 s).
  Wall: compile 467.1 s, scan 1,836.0 s, **total 2,303.1 s for 2,000 sources at 16 workers**.

## 3. Families

Representative rule (`group_families`): sources in sorted id order; only representatives (first member by sorted id) are
indexed in the LSH bands; a source joins the family whose representative has estimated Jaccard ≥ 0.8 (best match, ties
by smaller id), else it starts a new family. No chaining through other members. MinHash parameters unchanged (5-token
shingles, 128 permutations, 16 bands × 8 rows). The old single-linkage rule is kept only for this comparison (`group_families_chained`).

| | P4.1 (single linkage, 323,951 sources) | single linkage, P4.1b inventory | **representative, P4.1b inventory** |
|---|---|---|---|
| families | 81,827 | 142,484 | **165,771** |
| singletons | 57,781 | 92,417 | **100,436** |
| largest five | 30,491; 13,743; 11,631; 11,106; 10,529 | 44,836; 32,912; 30,785; 22,358; 20,659 | **15,854; 13,340; 11,740; 11,182; 9,803** |

Representative families over 1,000 members: 64; over 100: 595. These remain because many deployed contracts are
near-identical clones of one template (each within 0.8 of the same representative), not because of chaining.

**Splits (`data/splits/p4-splits.json`):** same rule as P4.1 (seed 20261209, family-level hash, benchmark / case families TEST).

| | train | validation | test |
|---|---|---|---|
| families | 115,719 | 24,759 | 25,293 |
| sources | 576,960 (**74.33%**) | 91,665 (**11.81%**) | 107,576 (**13.86%**) |

505 forced-TEST families (226 non-benchmark sources pulled into TEST with them). Gate check on the full index: 0 families
in more than one split; all 941 benchmark / case sources are TEST.

## 4. Scan set (`data/splits/p4-scan-set.json.gz`)

Same rule as P4.1 (≤ 3 per family in seeded order, proportional allocation over solc major × size bucket), drawn only
from `import_status` none / resolvable / flattened. Gzip with fixed mtime (8.9 MB; the uncompressed P4.1 file was 19.2 MB and is
deleted); ids and hashes only. Loader: `data.p4_corpus.load_scan_set()`.
**100,000 sources from 80,142 families**: none 66,901, flattened 33,074, resolvable 25. Split: train 69,838 / validation 14,903 / test 15,259.
solc major: 0.8 63,046; 0.4 13,383; 0.6 12,419; 0.5 5,254; 0.7 5,067; unknown 819; malformed (`6.0`, `0.1`, `0.3`, `0.9`) 12.

## P4.2 time projection

This machine: **24 CPU cores (24 logical), 31.4 GB RAM.** The pilot ran at **16 workers** (each Slither run also starts solc;
16 left headroom and held for the full 38-minute pass). Projections assume the pilot's compile rate and mix.

| set | scaling the pilot wall time | task-seconds / 16 |
|---|---|---|
| scan set, 100,000 | 115,155 s ≈ **32.0 h** | 99,838 s ≈ 27.7 h |
| full unique corpus, 776,201 | 893,834 s ≈ **248.3 h** | 774,940 s ≈ 215.3 h |

The pilot-wall figure includes per-shard compiler discovery and is the safer one. If flattened bundles start compiling
(base-before-derived reordering), scan time rises with them (about a third of the scan set is flattened).

## Tests

| suite | result |
|---|---|
| tests/data | Ran 127 tests, OK (skipped=1: SmartBugs identity tests, local pilot data absent) |
| tests/ml | Ran 14 tests, OK |
| tests/evaluation | Ran 6 tests, OK |
| tests/integration | Ran 14 tests, OK |

New tests: `tests/data/test_p4_corpus.py` (25): no chaining through members (a~b, b~c, a≁c gives two families; the old rule gives one);
family id is the first member; import_status none / resolvable / unresolved / flattened, era choice and 4.x / 5.x fallback;
strip / SPDX preprocessing keeps length and line numbers; comment or string names are not declarations; scan set excludes
unresolved; committed scan set is gzip only. `tests/data/test_build_preflight.py` (+2): library imports resolve from one release with
recorded remappings; library unit names are the import paths.

## Commands
```bash
python -m data.p4_download --out C:/MajorProject/corpus --only sanctuary-bsc sanctuary-polygon   # pinned sparse clones
python -m data.p4_libs fetch --corpus C:/MajorProject/corpus                                      # pinned OpenZeppelin releases
python -m data.p4_corpus index --workers 20 --datasets smartbugs-wild smartbugs-curated solidifi amasca-cases sanctuary-ethereum sanctuary-bsc sanctuary-polygon
python -m data.p4_corpus imports      # recompute import_status / preprocessing on an existing index
python -m data.p4_corpus families && python -m data.p4_corpus splits && python -m data.p4_corpus scanset
python -m data.p4_corpus pilot --run-id p4b-pilot-20261209
python -m data.p4_pilot --run-id p4b-pilot-20261209 --workers 16 --compile-only --tag=-before
python -m data.p4_pilot --run-id p4b-pilot-20261209 --workers 16 --libs C:/MajorProject/corpus/libs --preprocess --tag=-after
```

## Unresolved
1. ~~Flattened bundles mostly do not compile~~ fixed in P4.1c (636 / 678). Remaining flattened failures: 42 of 678 (see P4.1c).
2. ~~Family counts 34 / 33 / 33 %~~ fixed in P4.1d (strata splits: families 69.99 / 15.00 / 15.01 %, scan set 69,845 /
   14,984 / 15,171). Residual: the 64 families of more than 1,000 sources are 47 / 27 / 27 % by family count (source shares
   69.7 / 15.2 / 15.1 %). The running P4.2 scan's `results.jsonl` carries the old split field (join by source_id instead).
3. Library resolution barely applies: 46 sources in the whole index are `resolvable`, because sanctuary stores dependencies inline.
   The libraries matter for other sources (DISL / Slither-Audited, if obtained).
4. DISL and Slither-Audited still not obtained (no `HF_TOKEN`). The tier-1 target is met without them.
5. Sanctuary chains declare no license: local research use only; nothing from them is committed or redistributed.
6. "flattened" is a name-based rule (imported file name = declared unit name). A file whose name does not match its unit
   (for example `Types.sol` holding structs) stays unresolved.
7. Class coverage per split is not adjusted (no class labels yet).

## Next
P4.2: run the scan set (`data/splits/p4-scan-set.json.gz`) with `data/p4_scan.py` (branch `blockchain/p4-scan`).
