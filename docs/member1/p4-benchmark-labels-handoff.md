# P4.3b benchmark training labels: handoff (branch `blockchain/p4-benchmark-labels`)

Owner: Member 1. From `main` at `c3ef64f` (P4.1d strata splits merged). Label data stays outside the repository
(`C:/MajorProject/corpus/scan-bench/`); only code, tests, the rebuilt split files and this handoff are committed.

## What changed
- **SolidiFI is a train / validation label source.** `data/p4_corpus.FORCED_TEST` is now SmartBugs Curated and
  verification/cases only; SolidiFI families go through the strata 70/15/15 assignment. SmartBugs Curated and the
  verification cases stay TEST only.
- **Family overlap check (before the change):** SolidiFI has 678 indexed sources in 331 families; every one of those
  families holds only SolidiFI sources. **0 SolidiFI families share a family with a Curated or case source**, so no
  SolidiFI family had to be kept in TEST for that reason. (A shared family would still be TEST: the Curated / case
  dataset in it forces it.)
- **Benchmark labels** (`data/p4_bench_labels.py`): ReviewedLabel-shaped records from SolidiFI BugLogs and Curated
  `vulnerabilities.json`, matched against Slither Finding records from the P4.2 scanner.
- **`triage/ml_data.py`**: explicit label sources; default unchanged (verifier labels only).

## Files
- `data/p4_corpus.py`: `FORCED_TEST`, docstrings and the split-manifest rule text.
- `data/splits/p4-splits.json`, `data/splits/p4-scan-set.json.gz`: rebuilt (split labels only, see below).
- `data/p4_bench_labels.py` (new): `scanset` and `labels` steps, matching rule, mapping table, `validate_label`.
- `triage/ml_data.py`: `load_labels(records, label_sources, benchmark_unmatched)`, `parse_label_sources`,
  `check_no_test_leak` (called in `assemble`), `add_label_arguments`; `load_inputs` passes both options through.
- `triage/train_xgb.py`, `triage/gnn/train_gnn.py`: `--label-sources` and `--benchmark-unmatched` options.
- `tests/data/test_p4_bench_labels.py` (new, 15), `tests/ml/test_p43_label_sources.py` (new, 7),
  `tests/data/test_p4_corpus.py` (SolidiFI no longer forced; SolidiFI families assigned like others).
- `docs/member1/p4-corpus-handoff.md`: P4.3b split section.

## Splits after the change
`python -m data.p4_corpus splits && python -m data.p4_corpus scanset`

| split | families | families % | sources | sources % |
|---|---|---|---|---|
| train | 116,038 | 70.00 | 542,630 | 69.91 |
| validation | 24,835 | 14.98 | 116,830 | 15.05 |
| test | 24,898 | 15.02 | 116,741 | 15.04 |

Before (P4.1d): families 116,026 / 24,862 / 24,883; sources identical. Forced-TEST families 505 -> 174. 50,975 of
165,771 families changed split (seeded greedy fill inside each stratum shifts once the SolidiFI families join it).
Scan set checked old vs new: same 100,000 rows, same source ids in the same order, same normalised / raw hashes and
family ids, all header fields except the split counts equal; 31,088 rows changed split; split counts train 69,823 /
validation 15,045 / test 15,132; every row's split equals its family's manifest split; `<corpus>/index.jsonl` split
field equals the manifest for every record.
SolidiFI after: families train 231 / validation 48 / test 52; sources 467 / 104 / 107; the 343 annotated SolidiFI
sources (350 annotated files, some identical after normalisation) are 242 / 47 / 54. Curated: 107 families, 142
sources, all TEST. Cases: 82 families, 138 sources, all TEST.

The running P4.2 scan's `results.jsonl` still carries the split it was started with; join splits by source_id /
family_id from `data/splits/p4-splits.json`, never from `results.jsonl`.

## Benchmark scan
Sources already in `C:/MajorProject/corpus/scan/results.jsonl` (read only): 34 of the 820 SolidiFI + Curated sources.
The other 786 were scanned into a separate directory with the P4.2 scanner (`data/p4_scan.py` from PR #29, run from a
detached checkout of `origin/blockchain/p4-scan`), 4 workers, below-normal priority, foreground `run`:

    python -m data.p4_bench_labels scanset          # -> C:/MajorProject/corpus/scan-bench/bench-scan-set.json.gz (786 rows)
    python -m data.p4_scan run --workers 4 --out C:/MajorProject/corpus/scan-bench \
        --scan-set C:/MajorProject/corpus/scan-bench/bench-scan-set.json.gz --chunk 100

Run 04:59:27 -> 05:23:23 IST, `END done 786/786`, 0 pool rebuilds: scanned 543, compile_failed 239, scan_failed 3,
compile_blocked 1; 50,852 findings. Combined with the 34 earlier results:

| dataset | sources | scanned | compile_failed | scan_failed | compile_blocked |
|---|---|---|---|---|---|
| SolidiFI | 678 | 432 | 246 | 0 | 0 |
| SmartBugs Curated | 142 | 138 | 0 | 3 | 1 |

All 343 annotated SolidiFI sources were scanned; the 246 SolidiFI compile failures are among the unannotated
`results/*/analyzed_buggy_contracts` copies (first errors: `SyntaxError: Functions are not allowed ...`). Every
status other than scanned is unknown, never a negative; such sources get no labels.

## Matching rule
For each scanned source that an annotated file maps to (annotated text -> normalised sha256 -> index record; no
join by file or contract name), and each of its Finding records:
- **POSITIVE** (`label_source.kind` BENCHMARK_ADJUDICATION, i.e. source "benchmark"): the Finding's Slither detector
  (`scanner[0].rule_id`) is mapped to the annotation's bug type (table below) **and** its inclusive line span
  `[start_line, end_line]` intersects the annotated inclusive range (SolidiFI `loc .. loc+length-1`; Curated each
  listed line). Lines are on the original indexed text the scanner read (`raw_paths[0]`; Finding lines are already
  mapped back by the scanner). When the annotated file's text differs from that text (Curated: 66 files, same
  normalised hash but different comments / layout, e.g. the SmartBugs Wild copy), annotated lines are carried over
  through equal line blocks (difflib); 3 Curated annotated lines had no equal counterpart and were dropped.
- **BENCHMARK_UNMATCHED**: every other Finding with a line span on that source. `scope.property_id` is
  `<bench>:unmatched:<type>` when the detector maps to a bug type annotated on that source, else
  `<bench>:unmatched:outside-annotated-types`. A benchmark is complete only for the types it annotates, so these are
  not negatives; evaluation / training must include or exclude them explicitly.
- **No record**: Findings without a line span (one per scanned source here), unscanned or failed sources.
- **NEGATIVE_SCOPE** is never written here; the verifier stays its only source.
- Record fields are the 8 ReviewedLabel fields only; `review_status` APPROVED, `reviewer_id`
  `benchmark-annotation-match-v1` (automated match against the upstream annotations), `evidence_refs` the BugLog
  rows / `vulnerabilities.json` pointers, `attempt_ids` empty, scope `environment_id` `static:slither-<version>`,
  `attacker_model_ref` `benchmark-annotation:<bench>@<revision>`. Extra metadata (bug type, rule id, annotated
  types, split, family, lines) is in `labels-meta.jsonl` keyed by `label_id`.
- **Schema:** POSITIVE passes `schemas/proposal_validation.validate_proposal`. BENCHMARK_UNMATCHED is rejected by it
  (enum POSITIVE / NEGATIVE_SCOPE / UNLABELED). Member 2's schema was not edited: `data/p4_bench_labels.validate_label`
  runs the proposal validator with that one value swapped and admits BENCHMARK_UNMATCHED only for
  BENCHMARK_ADJUDICATION records. **Pending schema extension** (joint approval): add `BENCHMARK_UNMATCHED` to
  `label_value`, allowed only with `label_source.kind` BENCHMARK_ADJUDICATION.

## Category mapping (benchmark bug type -> SWC -> Slither 0.11.6 detectors)

| benchmark | bug type | SWC | Slither detectors |
|---|---|---|---|
| SolidiFI | Re-entrancy | SWC-107 | reentrancy-eth, reentrancy-no-eth, reentrancy-benign, reentrancy-events, reentrancy-unlimited-gas |
| SolidiFI | Timestamp-Dependency | SWC-116 | timestamp |
| SolidiFI | Unchecked-Send (unprotected ether transfer) | SWC-105 | arbitrary-send-eth, arbitrary-send |
| SolidiFI | Unhandled-Exceptions (unchecked send / call result) | SWC-104 | unchecked-lowlevel, unchecked-send, unchecked-transfer |
| SolidiFI | tx.origin | SWC-115 | tx-origin |
| SolidiFI | TOD | SWC-114 | none (no Slither detector; never POSITIVE) |
| SolidiFI | Overflow-Underflow | SWC-101 | none (never POSITIVE) |
| Curated | reentrancy | SWC-107 | reentrancy-eth, reentrancy-no-eth, reentrancy-benign, reentrancy-events, reentrancy-unlimited-gas |
| Curated | access_control | SWC-105/106/112/115 | tx-origin, suicidal, arbitrary-send-eth, arbitrary-send, controlled-delegatecall, unprotected-upgrade |
| Curated | unchecked_low_level_calls | SWC-104 | unchecked-lowlevel, unchecked-send, unchecked-transfer |
| Curated | bad_randomness | SWC-120 | weak-prng |
| Curated | time_manipulation | SWC-116 | timestamp |
| Curated | denial_of_service | SWC-113/128 | calls-loop, msg-value-loop |
| Curated | arithmetic | SWC-101 | none |
| Curated | front_running | SWC-114 | none |
| Curated | short_addresses | SWC-130 | none |
| Curated | other | - | none |

## Label counts (`python -m data.p4_bench_labels labels`, output `C:/MajorProject/corpus/scan-bench/labels/`)
43,037 label records over 43,518 Finding records (`findings.jsonl`, `labels.jsonl`, `labels-meta.jsonl`,
`source-families.json`, `summary.json`). Split by family from `data/splits/p4-splits.json`.

| split | source | annotated sources scanned | findings | POSITIVE | BENCHMARK_UNMATCHED (in annotated type / outside) | no line span | NEGATIVE_SCOPE |
|---|---|---|---|---|---|---|---|
| train | SolidiFI | 242 | 29,199 | 4,325 | 24,632 (48 / 24,584) | 242 | 0 |
| validation | SolidiFI | 47 | 6,134 | 682 | 5,405 (11 / 5,394) | 47 | 0 |
| test | SolidiFI | 54 | 6,081 | 820 | 5,207 (9 / 5,198) | 54 | 0 |
| test | Curated | 138 (+3 scan_failed, 1 compile_blocked) | 2,104 | 108 | 1,858 (28 / 1,830) | 138 | 0 |
| any | verifier | - | - | 0 | - | - | 0 |

Verifier: no ReviewedLabel records exist on the P4 corpus yet (no producer writes them; `evidence/export.py` writes
attempt evidence, not labels), so verifier POSITIVE / NEGATIVE_SCOPE are 0. Train therefore has benchmark POSITIVE
and, only with `--benchmark-unmatched annotated-types|all`, class 0; with the default it has no negatives and the
sufficiency guard refuses training.

## ml_data usage
    python -m triage.train_xgb --findings F --labels L --splits data/splits/p4-splits.json --source-families M \
        --run-id RUN [--label-sources verifier,benchmark] [--benchmark-unmatched exclude|annotated-types|all]
Default `--label-sources verifier --benchmark-unmatched exclude`: benchmark records are counted
(`source_not_selected:benchmark`) and ignored. Included BENCHMARK_UNMATCHED count as 0. `assemble` places every
row by its family's manifest split and `check_no_test_leak` refuses any train / validation row whose family is not
in that split, so labels on TEST families (all Curated, the TEST SolidiFI families) never enter training.

## Tests (real output)
- `python -m unittest discover -s tests/data` -> `Ran 154 tests in 11.060s` / `OK (skipped=1)` (the SmartBugs pilot
  class without local pilot data; the built-labels check runs because labels exist locally).
- `OMP_NUM_THREADS=1 python -m unittest discover -s tests/ml` -> `Ran 46 tests in 2.723s` / `OK`.
- New: matching (category + inclusive line range, Curated single line inside a function span, TOD / overflow never
  positive), unmatched in-type vs outside-type, no-span findings get no label, difflib line map, POSITIVE passes the
  proposal validator, BENCHMARK_UNMATCHED fails it but passes `validate_label` (and fails for EXECUTION_REVIEW or extra
  fields), deterministic label ids, SolidiFI not forced while SolidiFI+Curated / SolidiFI+case families stay TEST,
  built labels follow the manifest; ml_data default verifier-only, benchmark flag, unmatched modes, TEST-family labels
  only in test rows, leak check rejects a TEST family in train, CLI defaults.

## Limitations
- The match is automated (line overlap + detector mapping), not a manual review; APPROVED here means "matched the
  upstream annotation". SolidiFI annotations cover only the injected type of each file; the base contracts may hold
  real issues of other types (hence BENCHMARK_UNMATCHED, not negative).
- Slither has no detector for TOD, integer overflow, front running or short addresses: those annotations never yield
  POSITIVE (recall for those types cannot be measured with Slither findings).
- reentrancy-unlimited-gas counts as a Re-entrancy match (SolidiFI re-entrancy snippets use `send`).
- SolidiFI injects bugs into a small set of base contracts (678 sources in 331 families); variants of one base
  contract that fall below the 0.8 Jaccard family threshold land in different families and can sit in different
  splits. Not measured here.
- `data/p4_scan.py` is still on the open PR #29; the bench scan used that branch's code.
- BENCHMARK_UNMATCHED awaits the joint schema extension.

## Next
Merge PR #29 (scanner) into main; then C1 trial with `--label-sources verifier,benchmark --benchmark-unmatched
annotated-types` on the bench labels (train SolidiFI, select on validation SolidiFI, report TEST SolidiFI and Curated
separately); propose the `BENCHMARK_UNMATCHED` schema extension to Member 2.
