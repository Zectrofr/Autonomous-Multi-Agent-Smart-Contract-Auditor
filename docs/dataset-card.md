# Dataset card: AMASCA P4 corpus, benchmark labels, verifier label snapshots and the paired case set

Guide deliverable P8.2 (dataset card). The corpus itself is **not in the repository** (`C:/MajorProject/corpus/` on
the development machine; size and licences in section 8); only ids, hashes, counts and the split files
(`data/splits/`) are committed. Every number below is copied from the handoff named next to it; nothing was
re-measured.

Sources: [p4-corpus-handoff.md](member1/p4-corpus-handoff.md) (P4.1-P4.1d, P4.3b split section),
[p4-benchmark-labels-handoff.md](member1/p4-benchmark-labels-handoff.md) (P4.3b),
[p42-scan-handoff.md](member1/p42-scan-handoff.md) (P4.2 scan, P4.2a funnel),
[case-positives-v5-handoff.md](member1/case-positives-v5-handoff.md), [status.md](status.md) (snapshots v3 / v4),
[auto-validation-14b-handoff.md](member1/auto-validation-14b-handoff.md),
[p6-variants-handoff.md](member1/p6-variants-handoff.md), corpus `provenance.json`.

## 1. Purpose

Source pool for the scanner (P4.2), training and evaluation pools for the rankers C1 / C2 (benchmark labels), and the
paired faulty / patched case set the verifier uses for confirmations and robustness work. Labels from the verifier are
written only as immutable snapshots (section 6).

## 2. Sources (pinned revisions)

| dataset | revision | `.sol` files read | unique raw sha256 | unique normalised | role |
|---|---|---|---|---|---|
| SmartBugs Wild | `91ec175` | 47,398 | 47,398 | 47,011 | corpus |
| sanctuary-ethereum `contracts/mainnet` | `015d010` | 344,250 | 308,492 | 299,083 | corpus |
| sanctuary-bsc `contracts/mainnet` | `74cf9ca` | 364,006 | 352,575 | 338,409 | corpus |
| sanctuary-polygon `contracts/mainnet` | `5e5bbae` | 144,061 | 131,930 | 126,992 | corpus (margin chain) |
| SmartBugs Curated | `230e649` | 143 | 143 | 142 | TEST only; benchmark labels |
| SolidiFI | `72ab2fc` | 1,700 | 680 | 678 | benchmark labels (train / validation / test by family) |
| verification/cases | repository | 138 | 138 | 138 | TEST only |
| sanctuary-avalanche | `ede8e9c` | downloaded, **not indexed** | - | - | bsc alone passed 500,000 |
| DISL decomposed | `2d5770a` | 0 (**not obtained**) | - | - | - |
| Slither-Audited | `1359410` | 0 (**not obtained**) | - | - | - |

Totals: 901,696 files read; **811,713 unique raw sha256; 776,201 unique normalised sources** (per-dataset columns
overlap; a source in two datasets counts once in each and once in the totals). Tier-1 target 500,000+ raw-unique: met.
Pinned OpenZeppelin library releases (5 `contracts`, 4 `contracts-upgradeable`, MIT) are used at build time only.

## 3. Deduplication, families and splits

- **Dedup:** raw sha256, then a normalised hash (normalisation in `data/p4_corpus.py`); the index keeps the hashes of
  the original text.
- **Families:** MinHash (5-token shingles, 128 permutations, 16 bands x 8 rows), representative rule: a source joins
  the family whose representative has estimated Jaccard >= 0.8, no chaining. 165,771 families; 100,436 singletons;
  64 families over 1,000 sources; largest five 15,854 / 13,340 / 11,740 / 11,182 / 9,803.
- **Splits** (`data/splits/p4-splits.json`, seed 20261209): families grouped into size strata (`1`, `2-5`, `6-50`,
  `51-1000`, `>1000`), each family one unit, filled towards 70 / 15 / 15 by source count. Forced TEST: SmartBugs
  Curated and `verification/cases` (174 families). Current split (P4.3b):

| split | families | families % | sources | sources % |
|---|---|---|---|---|
| train | 116,038 | 70.00 | 542,630 | 69.91 |
| validation | 24,835 | 14.98 | 116,830 | 15.05 |
| test | 24,898 | 15.02 | 116,741 | 15.04 |

0 families in more than one split. Residual imbalance: the 64 families of more than 1,000 sources are 47 / 27 / 27 %
by family count (source shares 69.7 / 15.2 / 15.1 %).

- **Import status** (index field): none 572,334; flattened 144,994; resolvable 46; unresolved 58,827. Flattened
  bundles are compiled with build-time preprocessing `strip_imports+dedupe_spdx+reorder_units+dedupe_pragmas`
  (length and line count kept; a line map maps scanner lines back to the indexed text).

## 4. Scan set and funnel (P4.2 / P4.2a)

Scan set `data/splits/p4-scan-set.json.gz`: 100,000 sources from 80,142 families (<= 3 per family, proportional over
solc major x size bucket, only none / resolvable / flattened sources). Split (P4.3b): train 69,823 / validation
15,045 / test 15,132. Scanner: Slither 0.11.6 with pinned native solc, 180 s per source; finished 2026-12-11 00:52.

| split | inventory | scan set | compiled | scanned | findings | compiled / scan set | findings / scanned |
|---|---|---|---|---|---|---|---|
| train | 542,630 | 69,823 | 66,460 | 66,278 | 2,833,699 | 95.2 % | 42.8 |
| validation | 116,830 | 15,045 | 14,315 | 14,278 | 617,376 | 95.1 % | 43.2 |
| test | 116,741 | 15,132 | 14,361 | 14,319 | 603,479 | 94.9 % | 42.1 |
| **total** | 776,201 | 100,000 | 95,136 | 94,875 | 4,054,554 | 95.1 % | 42.7 |

Status totals: scanned 94,875; compile_failed 3,476; compile_blocked 1,388; scan_failed 260; scan_timeout 1.
**Every non-scanned status is an unknown, never a negative.** Findings are unverified scanner observations, not labels
(every scanned source has at least one finding, e.g. `solc-version`). Per solc major: see
[p42-scan-handoff.md](member1/p42-scan-handoff.md). The `split` field inside `results.jsonl` is stale (the scan
started before the final split); join splits by `source_id` / `family_id` from `data/splits/p4-splits.json`.

## 5. Benchmark labels (P4.3b, training labels of C1 / C2)

Separate benchmark scan of the SolidiFI and Curated sources (`C:/MajorProject/corpus/scan-bench/`): SolidiFI 678
sources, 432 scanned (246 compile_failed, all among unannotated copies); Curated 142 sources, 138 scanned (3
scan_failed, 1 compile_blocked). 43,518 Finding records, 43,037 label records.

| split | source | findings | POSITIVE | BENCHMARK_UNMATCHED (in annotated type / outside) | no line span |
|---|---|---|---|---|---|
| train | SolidiFI | 29,199 | 4,325 | 24,632 (48 / 24,584) | 242 |
| validation | SolidiFI | 6,134 | 682 | 5,405 (11 / 5,394) | 47 |
| test | SolidiFI | 6,081 | 820 | 5,207 (9 / 5,198) | 54 |
| test | Curated | 2,104 | 108 | 1,858 (28 / 1,830) | 138 |

Rule: POSITIVE when the Slither detector maps to the annotated bug type **and** the finding's line span intersects
the annotated range (join by normalised sha256, never by file or contract name). BENCHMARK_UNMATCHED is not a
negative (benchmarks annotate only their own types); `label_value` BENCHMARK_UNMATCHED awaits a joint schema
extension. NEGATIVE_SCOPE is never written from benchmarks. Types without a Slither detector (TOD, overflow,
front running, short addresses) never yield POSITIVE.

A stratified adjudication sample of ambiguous matches and a written negative universe were added later (PR #68,
[p2-labels-handoff.md](member1/p2-labels-handoff.md), [negative-universe.md](negative-universe.md)); their numbers are
not repeated here.

## 6. Verifier label snapshots (`artifacts/labels/v<N>/`, immutable, gitignored)

| snapshot | POSITIVE | NEGATIVE_SCOPE | UNLABELED | note | source |
|---|---|---|---|---|---|
| v1, v2 | - | - | - | failed-run records (lock mismatch; variants unusable) | [status.md](status.md) |
| v3 | 15 | 0 | 214 | used by the promoted `p5-retrain-v3`; its evidence fails the current lock | [status.md](status.md) |
| v4 | 0 | 0 | 1,629 | v3 positives not carried over (evidence invalid under the current lock) | [status.md](status.md) |
| **v5** (latest) | **15** | **0** | **1,614** | 1,629 records, 2,949 attempts, 0 conflicts; built from 96 exports under the current lock (`batch-20261217c` 40 + `gen-batch-20261217` 56) | [case-positives-v5-handoff.md](member1/case-positives-v5-handoff.md) |

v5 hashes: `labels.jsonl` `5da44cd13f52238bb0a742644ba45ec387c064d5228ee4fb0e5f45cccb2f4169`, `manifest.json`
`e4d72c6072fcc635459b48a06683d0371cbb39dc7fb40d54b2bc2b15c7a286d6`. By split: test 8 POSITIVE / 82 UNLABELED;
unassigned 7 / 426; train 0 / 596; validation 0 / 510. So verifier labels add **0 training rows**.
A CONFIRMED attempt becomes POSITIVE only when its evidence manifest validates against the live trusted-set lock;
evidence is never re-labelled by hand. Any later trusted-file change invalidates v5 in the same way.

## 7. Paired case set (verification/cases)

- **23 base cases from 21 independent families** (guide target: 30), each with a faulty and a patched fixture and
  recipes. Classes: 14 access-control, 9 reentrancy (counted from the `class` field of `verification/cases/*/case.json`).
- **Variants:** 46 tried, 46 accepted (2 per base case; rewrites `split_function`, `inline_modifier`, `dead_code`,
  `reorder_members`, `rename`, `format`, applied identically to both sides). A negative control (two deliberately
  broken variants) was rejected. Variants share the base case's `family_id`, so they do not add independent samples.
- **Confirm-eligible:** 6 of 23 cases AUTO_VALIDATED (policy `automated-validation-v1`): `sb-multiowned`,
  `sb-unprotected0`, `eth-telephone`, `sb-simple-dao`, `sbe-delegatecall-1`, `swc-simple-ether-drain` (5
  access-control, 1 reentrancy), with 12 pinned variants. Reference-trigger re-run: 18 / 18 faulty targets
  CONFIRMED / PROPERTY_VIOLATION_REPLAYED, 18 / 18 patched targets UNCONFIRMED / NO_VIOLATION_ESTABLISHED.
  17 cases remain UNREVIEWED (all fail only the all-seeds criterion).
- All case families are TEST only; reference triggers stay out of training and generation context.

## 8. Known gaps and limitations

- **DISL and Slither-Audited not obtained** (no `HF_TOKEN`; resume command in
  [p4-corpus-handoff.md](member1/p4-corpus-handoff.md)). The tier-1 target is met without them.
- Sanctuary chains declare no licence: local research use only, nothing redistributed. SolidiFI host contracts have
  an ambiguous licence (backlog B4-6). See [licences.md](licences.md).
- Library resolution barely applies (46 resolvable sources; sanctuary stores dependencies inline).
- "flattened" is a name-based rule; a file whose name does not match its unit stays unresolved.
- Class coverage per split is not adjusted.
- Benchmark labels are an automated match, not a manual review; SolidiFI base contracts may hold real issues of
  other types; SolidiFI variants below the family threshold can sit in different splits (SolidiFI test is optimistic).
- Only Slither findings: the P4.2 corpus was not re-scanned with Mythril.
- Independent case families: 21 against a target of 30 (disclosed shortfall).
- Pragma-less sources are blocked (no default compiler is assumed).
