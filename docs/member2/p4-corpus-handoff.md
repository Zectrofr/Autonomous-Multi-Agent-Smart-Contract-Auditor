# P4.1 corpus, families, splits and scan set: handoff (branch `member2/p4-corpus`)

From `main` at `774497d`. Corpus data is outside the repository (`C:/MajorProject/corpus/`); only ids, hashes
and counts are committed (`data/splits/`). Every number below is read from the run outputs
(`index_stats.json`, `family_stats.json`, `data/splits/*.json`, `artifacts/p4-pilot-20261209/pilot/report.json`).

## Targets vs actual

| tier | target | actual | status |
|---|---|---|---|
| 1 inventory, unique by raw sha256 | 500,000+ | **335,218** | **short by 164,782** (DISL and Slither-Audited not obtained, see Unresolved) |
| 1 inventory, unique by normalised hash | (reported) | **323,951** | |
| splits | every family assigned | 81,827 of 81,827 families | met |
| 2 scan set | 100,000+ (≤3 per family) | **100,000** (73,332 families) | met |
| pilot | 2,000 from the scan set, TRAIN | 2,000 | run, results below |
| 3 findings | | pending P4.2 / verifier | no numbers yet |
| 4 verified labels | | pending P4.2 / verifier | no numbers yet |

## Sources (`C:/MajorProject/corpus/provenance.json`)

| dataset | revision | license | archive identity | `.sol` files read | unique raw sha256 | unique normalised |
|---|---|---|---|---|---|---|
| SmartBugs Wild | `91ec175` | Apache-2.0 | zip sha256 `8ec4ab0f9544…` | 47,398 | 47,398 | 47,011 |
| smart-contract-sanctuary-ethereum, `contracts/mainnet` | `015d010` | none declared (local research use, not redistributed) | git tree `198a8e8d4cee…` | 344,250 | 308,492 | 299,083 |
| SmartBugs Curated (benchmark, TEST only) | `230e649` | Apache-2.0 | zip sha256 `c983c17b62b9…` | 143 | 143 | 142 |
| SolidiFI (benchmark, TEST only) | `72ab2fc` | not declared (NOASSERTION) | zip sha256 `a0a9483ce1a2…` | 1,700 | 680 | 678 |
| verification/cases (TEST only) | repo | project | repo files | 138 | 138 | 138 |
| DISL decomposed | `2d5770a` | MIT | — | **0** (not obtained) | — | — |
| Slither-Audited | `1359410` | MIT | — | **0** (not obtained) | — | — |

Totals: 393,629 files read; **335,218 unique raw sha256; 323,951 unique normalised**. No source was excluded
for language or empty text. Sanctuary was added because the three planned large sources could not reach
500,000: with DISL and Slither-Audited unavailable, the count stayed under it even after adding sanctuary.
Per-dataset unique counts overlap (a source in two datasets counts once in each column, once in the totals).

## Method (`data/p4_corpus.py`)

- **Normalised text:** comments removed, string literals kept, whitespace runs collapsed. One inventory record per
  unique normalised sha256, keeping up to 5 raw sha256 values and raw paths, the dataset list and the occurrence
  count. Index: `C:/MajorProject/corpus/index.jsonl` with source_id, datasets, raw paths, pragma, solc constraint,
  solc major (from the pragma, else `compiler_version`), line count, size bucket, normalised hash, family, split.
- **Families:** union-find, as in `data/family_manifest.py`, over (a) identical normalised hash and
  (b) MinHash near-duplicates. Tokens: identifiers and keywords kept, string literals become `STR`, numbers
  become `NUM`. Shingles are 5 tokens long; 128 permutations; LSH with 16 bands of 8 rows. A candidate joins only if the estimated
  **Jaccard is ≥ 0.8**, and grouping does not depend on input order. Result: **81,827 families**, of which 57,781 are singletons. The largest has
  30,491 members, then 13,743, 11,631, 11,106 and 10,529. These are single-linkage chains across clones of common
  token templates; they stay in one split, so this costs split balance, not leakage.
- **Splits (`data/splits/p4-splits.json`):** seed 20261209. A family's value is u = sha256("seed:family_id") / 2^64:
  train if u < 0.70, validation if u < 0.85, otherwise test. A family containing a SmartBugs Curated, SolidiFI or
  verification/cases source goes to TEST (491 families). That pulled 210 sources from other datasets into TEST
  with them.

| | train | validation | test |
|---|---|---|---|
| families | 56,801 | 12,210 | 12,816 |
| sources | 220,810 | 32,402 | 70,739 |

  Gate check on the full index: 0 families in more than one split; all 941 benchmark / case sources are TEST.
- **Scan set (`data/splits/p4-scan-set.json`):** at most 3 sources per family (in seeded order), then proportional allocation over
  (solc major × size bucket) strata, seeded order within each stratum. **100,000 sources**, from 73,332 families.
  Split: train 69,361 / validation 14,906 / test 15,733. solc major: 0.8 52,317; 0.4 21,666; 0.6 12,211; 0.5 6,491; 0.7 6,038; unknown 1,263;
  malformed pragmas (`0.3`, `6.0`, `8.7`, `0.0`, `0.1`) 14. Size buckets by line count: under 100: 10,798; 100–299: 19,002;
  300–999: 31,006; 1000–2999: 33,289; 3000 and over: 5,905. Each row holds source_id, normalised sha256, raw sha256, family_id and split.

## Pilot (`artifacts/p4-pilot-20261209/`, gitignored)

2,000 TRAIN sources from the scan set, stratified by dataset × pragma major. Compile ran `auditor/build_preflight.py`
unchanged, over shards, with an EVM profile per major (0.4 byzantium, 0.5 petersburg, other majors istanbul). Scan ran
`auditor.scan.run_slither` with `SOLC_VERSION` set to the compiler that compiled the source. **8 worker processes.**

| solc major | selected | compiled | rate | main blocker |
|---|---|---|---|---|
| 0.4 | 426 | 397 | 93.2% | |
| 0.5 | 127 | 96 | 75.6% | imports |
| 0.6 | 247 | 155 | 62.8% | imports |
| 0.7 | 121 | 52 | 43.0% | imports |
| 0.8 | 1,054 | 360 | 34.2% | imports (685 blocked) |
| unknown | 25 | 0 | 0% | no pragma |
| **all** | **2,000** | **1,060** | **53.0%** | |

Outcomes: compiled 1,060; blocked on dependencies or constraints 906 (mostly unresolved `@openzeppelin/...` and relative imports, because multi-file
projects are stored one file per source; 26 had no pragma); compiler failed 32; incompatible compiler 2.
Scan: **1,060 of 1,060 compiled sources scanned (100%), 53.0% of the selected sources.** Findings: 45,183 Slither detector results; mean
42.63 and median 28 per scanned contract. These are unverified scanner observations, not labels.

Time per contract: compile mean 0.444 s (p95 1.141 s). Scan, over scanned sources: mean 16.3 s (p95 27.1 s). Total per selected
contract: mean 9.09 s (p95 21.8 s). Pilot wall time: compile phase 533 s, scan phase 2,171 s, **total 2,704 s for 2,000 sources**.

**Projection at the same parallelism (8 workers):**

| set | scaling the pilot wall time | task-seconds / 8 |
|---|---|---|
| scan set, 100,000 | 135,195 s ≈ **37.6 h** | 113,637 s ≈ 31.6 h |
| full unique corpus, 323,951 | 437,966 s ≈ **121.7 h** | 368,130 s ≈ 102.3 h |

The pilot-wall figure includes per-shard compiler discovery and is the safer one. Both assume the pilot's compile
rate. Resolving imports would raise the compile rate and, with it, scan time.

## Tests

`tests/data/test_p4_corpus.py` (18 tests, synthetic fixtures, no network): comment and whitespace variants dedupe;
comment markers inside strings are kept; pragma and major parsing; numpy and pure-Python MinHash agree; near-duplicates
group, distinct code does not, grouping is order-independent; splits are deterministic, seeded and near 70/15/15;
benchmark families go to TEST; one split per family; the scan-set cap, determinism and allocation hold; the pilot is TRAIN-only;
the committed split and scan-set files are consistent and hold ids and hashes only.

| suite | result |
|---|---|
| tests/data | Ran 118 tests, OK (skipped=1: SmartBugs identity tests, local pilot data absent) |
| tests/ml | Ran 14 tests, OK |
| tests/evaluation | Ran 6 tests, OK |
| tests/integration | Ran 14 tests, OK |

## Commands
```bash
python -m data.p4_download --out C:/MajorProject/corpus [--only DATASET ...]      # pinned, one retry per file
python -m data.p4_corpus index --datasets smartbugs-wild smartbugs-curated solidifi amasca-cases sanctuary-ethereum   # needs pyarrow only for parquet sources
python -m data.p4_corpus families && python -m data.p4_corpus splits && python -m data.p4_corpus scanset
python -m data.p4_corpus pilot --run-id p4-pilot-20261209
python -m data.p4_pilot --run-id p4-pilot-20261209 --workers 8
```

## Environment changes (local, not committed)
- solc-select cache: 94 of the 95 releases from 0.4.11 up are installed. 0.4.20 failed because the file was locked during rename.
- `.venv` launchers for `slither`, `solc` and `solc-select` returned "uv trampoline failed to canonicalize script path".
  Fixed by reinstalling the same pinned versions (slither-analyzer 0.11.6, solc-select 1.2.0, crytic-compile 0.4.2)
  with `uv pip install --reinstall --no-deps`.
- The parquet reader needs pyarrow, which is not a project dependency. It ran from a separate tool environment
  (`C:/MajorProject/corpus/.toolenv`).

## Unresolved
1. **Tier 1 target not met: 335,218 unique by raw sha256, against 500,000.** DISL (18 parquet files, about 2.4 GB) and Slither-Audited
   (10 files, about 1.7 GB) could not be downloaded. The Hugging Face CDN gave this connection about 25–115 KB/s; GitHub gave about 8 MB/s
   on the same link. DISL `part.0` failed after one retry, and the run was stopped at 90 minutes with 0 files complete. To resume:
   `python -m data.p4_download --out C:/MajorProject/corpus --only disl slither-audited` (a Hugging Face token or another
   network may help), then re-run index → families → splits → scanset. Families, splits and the scan set will change after that re-run.
2. The pilot compiles only 34% of 0.8 sources, because imports are not resolved. Rebuilding multi-file projects (the guide's "complete build units") is not done.
3. The largest families (up to 30,491 members) come from single-linkage chaining. A stricter rule, such as average linkage or a
   higher threshold, would trade leakage safety for balance. Not tuned.
4. sanctuary-ethereum declares no license. It is used locally only and nothing from it is committed or redistributed.
5. Class coverage per split is not adjusted (the guide suggests adjusting 70/15/15 to preserve class coverage), because there are no class labels yet.

## Next
P4.2: run the scan set (`data/splits/p4-scan-set.json`); findings and labels come from there and from the verifier.
