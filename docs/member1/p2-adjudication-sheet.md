# P2.2 adjudication sheet (UNREVIEWED)

Written by `data/p2_adjudication.py`; do not edit the generated parts by hand, fill only the reviewer columns (here or in the CSV).

Command: `python -m data.p2_adjudication`

Seed 20261218; per (stratum, benchmark) cell min(n, 15). With 0 disagreements in 15 rows the exact one-sided 95 % upper bound on a cell's disagreement rate is 18.1 %. Strata come from the branches of `data/p4_bench_labels.match_finding` (see the module docstring of `data/p2_adjudication.py`).

Machine-readable copies: `docs/member1/p2-adjudication-sample.csv` (review columns) and `docs/member1/p2-adjudication-sample.jsonl` (full rows, with snippets).

**Status: every row is UNREVIEWED. No reviewer decision is filled. No FPR or precision is computed from this sheet until it is reviewed** (see `docs/negative-universe.md`).

## Annotated sources by scan status

| benchmark | status | annotated sources |
|---|---|---|
| smartbugs-curated | compile_blocked | 1 |
| smartbugs-curated | scan_failed | 3 |
| smartbugs-curated | scanned | 138 |
| solidifi | scanned | 343 |

## Strata: population and sample

| stratum | benchmark | units | sampled | negative-eligible |
|---|---|---|---|---|
| F_POS_MULTI_ANNOTATION | smartbugs-curated | 1 | 1 | yes |
| F_POS_MULTI_ANNOTATION | solidifi | 1 | 1 | yes |
| F_UNMATCHED_SAME_TYPE | smartbugs-curated | 28 | 15 | yes |
| F_UNMATCHED_SAME_TYPE | solidifi | 68 | 15 | yes |
| F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | 301 | 15 | no |
| F_UNMATCHED_OVERLAP_OTHER | solidifi | 29,545 | 15 | no |
| A_MULTI_FINDING | smartbugs-curated | 0 | 0 | no |
| A_MULTI_FINDING | solidifi | 0 | 0 | no |
| A_NO_MATCH | smartbugs-curated | 67 | 15 | no |
| A_NO_MATCH | solidifi | 691 | 15 | no |
| A_LINES_DROPPED | smartbugs-curated | 3 | 3 | no |
| A_LINES_DROPPED | solidifi | 0 | 0 | no |
| S_NOT_SCANNED | smartbugs-curated | 4 | 4 | no |
| S_NOT_SCANNED | solidifi | 0 | 0 | no |
| **total** | | 30,709 | 99 | |

Counted, not sampled (unambiguous under the matcher):

| count | benchmark | n |
|---|---|---|
| annotation_location_repeated_by_identical_files | solidifi | 256 |
| annotation_no_slither_detector | smartbugs-curated | 35 |
| annotation_no_slither_detector | solidifi | 2,594 |
| finding_no_line_span | smartbugs-curated | 138 |
| finding_no_line_span | solidifi | 343 |
| positive_one_location_annotated_by_identical_files | solidifi | 164 |
| positive_single_annotation | smartbugs-curated | 107 |
| positive_single_annotation | solidifi | 5,662 |
| unmatched_outside_types_no_overlap | smartbugs-curated | 1,529 |
| unmatched_outside_types_no_overlap | solidifi | 5,631 |

## Reviewer decisions

One of: `CONFIRM_AUTO`, `REJECT_AUTO`, `NOT_A_VIOLATION_IN_SCOPE`, `VIOLATION_NOT_ANNOTATED`, `UNCLEAR`.

- `CONFIRM_AUTO` / `REJECT_AUTO`: the automatic decision is right / wrong.
- `NOT_A_VIOLATION_IN_SCOPE`: the Finding is not a violation of the annotated category at that location. Allowed only on rows with negative-eligible = yes; it is the only decision that can put a unit in the negative universe.
- `VIOLATION_NOT_ANNOTATED`: a real violation the benchmark does not annotate (never a negative).
- `UNCLEAR`: stays unlabeled.

Rows with negative-eligible = no can never become negatives, whatever the decision.

## Rows

| row | stratum | benchmark | split | source | status | annotation(s) | finding(s) | automatic decision | neg.-eligible | reviewer decision | note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | F_POS_MULTI_ANNOTATION | smartbugs-curated | test | `src-52f4d1b1a1512f0e` | scanned | access_control L12; access_control L13 | suicidal [SWC-106] L12-14 | POSITIVE (smartbugs-curated:access_control; lines intersect 2 distinct annotated locations) | yes | | |
| 2 | F_POS_MULTI_ANNOTATION | solidifi | train | `src-c895760e46957af7` | scanned | Unhandled-Exceptions L120-124; Unhandled-Exceptions L120-121 | unchecked-send [SWC-104] L121-121 | POSITIVE (solidifi:Unhandled-Exceptions; lines intersect 2 distinct annotated locations) | yes | | |
| 3 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-3e78e8130b74eb45` | scanned | reentrancy L37 | reentrancy-benign [SWC-107] L26-26 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; nearest annotated row of that type 11 lines away) | yes | | |
| 4 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-eecce48ec493410f` | scanned | unchecked_low_level_calls L20 | unchecked-transfer [SWC-104] L13-13 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:unchecked_low_level_calls; nearest annotated row of that type 7 lines away) | yes | | |
| 5 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | - | reentrancy-unlimited-gas [SWC-107] L524-524 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows) | yes | | |
| 6 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | - | reentrancy-benign [SWC-107] L793-796 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows) | yes | | |
| 7 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | - | reentrancy-unlimited-gas [SWC-107] L417-417 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows) | yes | | |
| 8 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-2e1d3d45a8393215` | scanned | unchecked_low_level_calls L1496; unchecked_low_level_calls L2467 | unchecked-transfer [SWC-104] L1961-1961 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:unchecked_low_level_calls; nearest annotated row of that type 465 lines away) | yes | | |
| 9 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | - | reentrancy-benign [SWC-107] L529-529 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows) | yes | | |
| 10 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-3efa0175226ef29b` | scanned | access_control L20 | arbitrary-send-eth [SWC-105] L21-21 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:access_control; nearest annotated row of that type 1 lines away) | yes | | |
| 11 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | - | reentrancy-benign [SWC-107] L439-439 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows) | yes | | |
| 12 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-582d349adf9ffd2b` | scanned | time_manipulation L35 | timestamp [SWC-116] L38-38 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:time_manipulation; nearest annotated row of that type 3 lines away) | yes | | |
| 13 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | - | reentrancy-events [SWC-107] L398-398 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows) | yes | | |
| 14 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | - | reentrancy-unlimited-gas [SWC-107] L788-788 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows) | yes | | |
| 15 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | - | reentrancy-no-eth [SWC-107] L463-463 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows) | yes | | |
| 16 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | - | reentrancy-events [SWC-107] L439-439 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows) | yes | | |
| 17 | F_UNMATCHED_SAME_TYPE | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | - | reentrancy-events [SWC-107] L417-417 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows) | yes | | |
| 18 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-83491ebd2859a402` | scanned | Re-entrancy L325-332; Re-entrancy L338-342 | reentrancy-benign [SWC-107] L317-317 | BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 8 lines away) | yes | | |
| 19 | F_UNMATCHED_SAME_TYPE | solidifi | test | `src-9f6583b762cde32f` | scanned | Re-entrancy L287-292; Re-entrancy L315-322 | reentrancy-unlimited-gas [SWC-107] L300-300 | BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 8 lines away) | yes | | |
| 20 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-83491ebd2859a402` | scanned | Re-entrancy L582-589; Re-entrancy L551-559 | reentrancy-events [SWC-107] L573-573 | BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 9 lines away) | yes | | |
| 21 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-91df35522a20a655` | scanned | Timestamp-Dependency L493-501; Timestamp-Dependency L516-524 | timestamp [SWC-116] L504-504 | BENCHMARK_UNMATCHED (solidifi:unmatched:Timestamp-Dependency; nearest annotated row of that type 3 lines away) | yes | | |
| 22 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-d0e9635ac4f2e6ae` | scanned | Re-entrancy L229-236; Re-entrancy L246-253 | reentrancy-benign [SWC-107] L241-241 | BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 5 lines away) | yes | | |
| 23 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-24748e11bcfcce11` | scanned | Unchecked-Send L75-76; Unchecked-Send L75-76 | arbitrary-send-eth [SWC-105] L78-78 | BENCHMARK_UNMATCHED (solidifi:unmatched:Unchecked-Send; nearest annotated row of that type 2 lines away) | yes | | |
| 24 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-98dbcb9ba178abf8` | scanned | Timestamp-Dependency L189-193; Timestamp-Dependency L205-213 | timestamp [SWC-116] L198-198 | BENCHMARK_UNMATCHED (solidifi:unmatched:Timestamp-Dependency; nearest annotated row of that type 5 lines away) | yes | | |
| 25 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-83491ebd2859a402` | scanned | Re-entrancy L551-559; Re-entrancy L523-528 | reentrancy-benign [SWC-107] L545-545 | BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 6 lines away) | yes | | |
| 26 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-ad110c477086c97b` | scanned | Unhandled-Exceptions L416-418; Unhandled-Exceptions L404-406 | unchecked-transfer [SWC-104] L413-413 | BENCHMARK_UNMATCHED (solidifi:unmatched:Unhandled-Exceptions; nearest annotated row of that type 3 lines away) | yes | | |
| 27 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-7ffad6ddefe47924` | scanned | Re-entrancy L339-346; Re-entrancy L378-383 | reentrancy-unlimited-gas [SWC-107] L361-361 | BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 15 lines away) | yes | | |
| 28 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-643e140c32caf400` | scanned | Unchecked-Send L113-114; Unchecked-Send L113-114 | arbitrary-send-eth [SWC-105] L116-116 | BENCHMARK_UNMATCHED (solidifi:unmatched:Unchecked-Send; nearest annotated row of that type 2 lines away) | yes | | |
| 29 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-b8248c73bbe18733` | scanned | Timestamp-Dependency L334-336; Timestamp-Dependency L351-355 | timestamp [SWC-116] L343-343 | BENCHMARK_UNMATCHED (solidifi:unmatched:Timestamp-Dependency; nearest annotated row of that type 7 lines away) | yes | | |
| 30 | F_UNMATCHED_SAME_TYPE | solidifi | test | `src-9f6583b762cde32f` | scanned | Re-entrancy L315-322; Re-entrancy L287-292 | reentrancy-benign [SWC-107] L308-308 | BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 7 lines away) | yes | | |
| 31 | F_UNMATCHED_SAME_TYPE | solidifi | validation | `src-7a5e324a5adeee27` | scanned | Re-entrancy L473-480; Re-entrancy L439-443 | reentrancy-unlimited-gas [SWC-107] L464-464 | BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 9 lines away) | yes | | |
| 32 | F_UNMATCHED_SAME_TYPE | solidifi | train | `src-83491ebd2859a402` | scanned | Re-entrancy L582-589; Re-entrancy L551-559 | reentrancy-benign [SWC-107] L573-573 | BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 9 lines away) | yes | | |
| 33 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-d18fe2a3e987edde` | scanned | unchecked_low_level_calls L22 | low-level-calls [SWC-104] L22-22 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 34 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-6b750f85e1b9ee98` | scanned | unchecked_low_level_calls L37 | external-function [slither:external-function] L32-38 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 35 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-030be1090458e5d9` | scanned | unchecked_low_level_calls L109 | reentrancy-unlimited-gas [SWC-107] L109-109 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 36 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-81d6257cc9c447e2` | scanned | unchecked_low_level_calls L37 | missing-zero-check [SWC-123] L37-37 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 37 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-a3036d6341a076a1` | scanned | unchecked_low_level_calls L10 | calls-loop [SWC-113] L10-10 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 38 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-a3036d6341a076a1` | scanned | unchecked_low_level_calls L10 | missing-zero-check [SWC-123] L10-10 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 39 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-e0a873368473876e` | scanned | unchecked_low_level_calls L26 | missing-zero-check [SWC-123] L26-26 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 40 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-eb425e0b6c53a0f4` | scanned | unchecked_low_level_calls L198 | reentrancy-events [SWC-107] L198-198 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 41 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-eecce48ec493410f` | scanned | unchecked_low_level_calls L20 | low-level-calls [SWC-104] L20-20 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 42 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-98dac106cbd2c3e7` | scanned | arithmetic L264 | external-function [slither:external-function] L261-274 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type arithmetic) | no | | |
| 43 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-a24534f41eb33842` | scanned | unchecked_low_level_calls L37 | naming-convention [slither:naming-convention] L32-38 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 44 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-033b1a14d1ef4478` | scanned | reentrancy L56 | low-level-calls [SWC-104] L56-56 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type reentrancy) | no | | |
| 45 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-68d9fd833e30dd3c` | scanned | unchecked_low_level_calls L7 | missing-zero-check [SWC-123] L7-7 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 46 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-eb425e0b6c53a0f4` | scanned | unchecked_low_level_calls L210 | reentrancy-benign [SWC-107] L210-210 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls) | no | | |
| 47 | F_UNMATCHED_OVERLAP_OTHER | smartbugs-curated | test | `src-4f1a5d986995e34b` | scanned | reentrancy L34 | naming-convention [slither:naming-convention] L3-44 | BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type reentrancy) | no | | |
| 48 | F_UNMATCHED_OVERLAP_OTHER | solidifi | train | `src-7eabede082705744` | scanned | Unhandled-Exceptions L281-289 | naming-convention [slither:naming-convention] L285-289 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Unhandled-Exceptions) | no | | |
| 49 | F_UNMATCHED_OVERLAP_OTHER | solidifi | test | `src-4537316657266c59` | scanned | TOD L104-121 | uninitialized-state [SWC-109] L105-105 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type TOD) | no | | |
| 50 | F_UNMATCHED_OVERLAP_OTHER | solidifi | train | `src-3752b7c9d93d77c6` | scanned | Unhandled-Exceptions L335-339; Unhandled-Exceptions L335-339 | naming-convention [slither:naming-convention] L335-339 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 2 annotation row(s) of type Unhandled-Exceptions) | no | | |
| 51 | F_UNMATCHED_OVERLAP_OTHER | solidifi | train | `src-7eabede082705744` | scanned | Unhandled-Exceptions L60-67 | uninitialized-local [SWC-109] L61-61 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Unhandled-Exceptions) | no | | |
| 52 | F_UNMATCHED_OVERLAP_OTHER | solidifi | validation | `src-9f580c7650c5c86a` | scanned | Overflow-Underflow L287-290 | naming-convention [slither:naming-convention] L287-290 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Overflow-Underflow) | no | | |
| 53 | F_UNMATCHED_OVERLAP_OTHER | solidifi | train | `src-06f6911003fd19e5` | scanned | tx.origin L501-503 | naming-convention [slither:naming-convention] L501-503 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type tx.origin) | no | | |
| 54 | F_UNMATCHED_OVERLAP_OTHER | solidifi | train | `src-7ffad6ddefe47924` | scanned | Re-entrancy L399-406 | naming-convention [slither:naming-convention] L400-406 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Re-entrancy) | no | | |
| 55 | F_UNMATCHED_OVERLAP_OTHER | solidifi | train | `src-91df35522a20a655` | scanned | Timestamp-Dependency L265-269 | naming-convention [slither:naming-convention] L265-265 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Timestamp-Dependency) | no | | |
| 56 | F_UNMATCHED_OVERLAP_OTHER | solidifi | validation | `src-dcd66f45bea3f1e0` | scanned | TOD L9-21 | naming-convention [slither:naming-convention] L10-16 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type TOD) | no | | |
| 57 | F_UNMATCHED_OVERLAP_OTHER | solidifi | test | `src-f56ef7a4bb3e8630` | scanned | Timestamp-Dependency L330-333 | incorrect-equality [SWC-132] L332-332 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Timestamp-Dependency) | no | | |
| 58 | F_UNMATCHED_OVERLAP_OTHER | solidifi | train | `src-2c92f41170f51bc3` | scanned | TOD L743-760 | constable-states [slither:constable-states] L744-744 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type TOD) | no | | |
| 59 | F_UNMATCHED_OVERLAP_OTHER | solidifi | test | `src-91ee098bab73b5d2` | scanned | TOD L142-154 | naming-convention [slither:naming-convention] L151-154 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type TOD) | no | | |
| 60 | F_UNMATCHED_OVERLAP_OTHER | solidifi | train | `src-51741b87e4a2f665` | scanned | Unhandled-Exceptions L265-273 | uninitialized-state [SWC-109] L266-266 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Unhandled-Exceptions) | no | | |
| 61 | F_UNMATCHED_OVERLAP_OTHER | solidifi | train | `src-b03f1c76bc95644c` | scanned | Timestamp-Dependency L482-486 | incorrect-equality [SWC-132] L485-485 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Timestamp-Dependency) | no | | |
| 62 | F_UNMATCHED_OVERLAP_OTHER | solidifi | train | `src-5fe61ebea99dfc14` | scanned | Timestamp-Dependency L392-396; Timestamp-Dependency L392-396 | incorrect-equality [SWC-132] L395-395 | BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 2 annotation row(s) of type Timestamp-Dependency) | no | | |
| 63 | A_NO_MATCH | smartbugs-curated | test | `src-699bb1f4b6fc31ed` | scanned | denial_of_service L17 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 64 | A_NO_MATCH | smartbugs-curated | test | `src-4f0cddc5efd7231b` | scanned | bad_randomness L42 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 65 | A_NO_MATCH | smartbugs-curated | test | `src-453250c0e38b49eb` | scanned | time_manipulation L27 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 66 | A_NO_MATCH | smartbugs-curated | test | `src-02e60d11a243e192` | scanned | bad_randomness L696 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 67 | A_NO_MATCH | smartbugs-curated | test | `src-582d349adf9ffd2b` | scanned | time_manipulation L35 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 68 | A_NO_MATCH | smartbugs-curated | test | `src-22a2125410463641` | scanned | denial_of_service L46 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 69 | A_NO_MATCH | smartbugs-curated | test | `src-ba40e90263f0a3aa` | scanned | access_control L30 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 70 | A_NO_MATCH | smartbugs-curated | test | `src-c31d9847631be66b` | scanned | unchecked_low_level_calls L89 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 71 | A_NO_MATCH | smartbugs-curated | test | `src-02e60d11a243e192` | scanned | bad_randomness L691 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 72 | A_NO_MATCH | smartbugs-curated | test | `src-7ddf915db13ca237` | scanned | access_control L226 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 73 | A_NO_MATCH | smartbugs-curated | test | `src-0b4bd482f982c896` | scanned | denial_of_service L19 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 74 | A_NO_MATCH | smartbugs-curated | test | `src-2d077337e6ca9792` | scanned | access_control L25 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 75 | A_NO_MATCH | smartbugs-curated | test | `src-55f086f4c42f6689` | scanned | access_control L20 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 76 | A_NO_MATCH | smartbugs-curated | test | `src-17bc74aa443af115` | scanned | denial_of_service L23 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 77 | A_NO_MATCH | smartbugs-curated | test | `src-182b862a2a1c8ba1` | scanned | bad_randomness L90 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 78 | A_NO_MATCH | solidifi | train | `src-7d86f4c0d605252a` | scanned | Unhandled-Exceptions L175-182 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 79 | A_NO_MATCH | solidifi | test | `src-dbd0303a5457df5e` | scanned | Unhandled-Exceptions L110-118 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 80 | A_NO_MATCH | solidifi | train | `src-2700feebc8004166` | scanned | Timestamp-Dependency L96 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 81 | A_NO_MATCH | solidifi | train | `src-4a2daa0f581c56e9` | scanned | Unhandled-Exceptions L473 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 82 | A_NO_MATCH | solidifi | train | `src-7851f8fc0902ebf9` | scanned | Unhandled-Exceptions L74-76 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 83 | A_NO_MATCH | solidifi | train | `src-4a2daa0f581c56e9` | scanned | Unhandled-Exceptions L95-99 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 84 | A_NO_MATCH | solidifi | train | `src-e4b66aa7fdf6a92d` | scanned | Unhandled-Exceptions L104-112 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 85 | A_NO_MATCH | solidifi | train | `src-9ebe5a4b33022dc5` | scanned | Unhandled-Exceptions L47-51 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 86 | A_NO_MATCH | solidifi | train | `src-303bbad68b61c464` | scanned | Timestamp-Dependency L54 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 87 | A_NO_MATCH | solidifi | train | `src-3efacca123cd023d` | scanned | Timestamp-Dependency L113 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 88 | A_NO_MATCH | solidifi | train | `src-d9e30ccad9171b2c` | scanned | Unhandled-Exceptions L68-70 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 89 | A_NO_MATCH | solidifi | train | `src-171d52896618292b` | scanned | Unhandled-Exceptions L578-582 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 90 | A_NO_MATCH | solidifi | train | `src-4a2daa0f581c56e9` | scanned | Unhandled-Exceptions L282-284 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 91 | A_NO_MATCH | solidifi | train | `src-d227a788b83f6e50` | scanned | Unhandled-Exceptions L97-101 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 92 | A_NO_MATCH | solidifi | train | `src-c96ab5d510ca2153` | scanned | Timestamp-Dependency L232 | - | no POSITIVE for this row (no Finding of a mapped detector on its lines) | no | | |
| 93 | A_LINES_DROPPED | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | reentrancy L426 (dropped [426]) | - | annotated line(s) [426] have no counterpart in the scanned text; not used | no | | |
| 94 | A_LINES_DROPPED | smartbugs-curated | test | `src-b18d76eb3ce4ade2` | scanned | reentrancy L430 (dropped [430]) | - | annotated line(s) [430] have no counterpart in the scanned text; not used | no | | |
| 95 | A_LINES_DROPPED | smartbugs-curated | test | `src-dbbc7b8606bf0798` | scanned | other L40 (dropped [40]) | - | annotated line(s) [40] have no counterpart in the scanned text; not used | no | | |
| 96 | S_NOT_SCANNED | smartbugs-curated | test | `src-95b4d989bbb982d8` | compile_blocked | access_control L223; access_control L437 | - | no label: source status compile_blocked (unknown, never a negative) | no | | |
| 97 | S_NOT_SCANNED | smartbugs-curated | test | `src-24448eb764dfa1fd` | scan_failed | unchecked_low_level_calls L155; unchecked_low_level_calls L167; unchecked_low_level_calls L171; unchecked_low_level_calls L182 | - | no label: source status scan_failed (unknown, never a negative) | no | | |
| 98 | S_NOT_SCANNED | smartbugs-curated | test | `src-f20cdcbe385f4ad7` | scan_failed | reentrancy L24 | - | no label: source status scan_failed (unknown, never a negative) | no | | |
| 99 | S_NOT_SCANNED | smartbugs-curated | test | `src-18af336f2a18e5ea` | scan_failed | reentrancy L28 | - | no label: source status scan_failed (unknown, never a negative) | no | | |

## Evidence per row

### Row 1 `p2u:cd5dbc22aedbddc0adef`

- source: `src-52f4d1b1a1512f0e`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/access_control/simple_suicide.sol`, raw sha256 `07ab4f0b502c4d91859f2446f4dd3edf8330000c9e21ddb9940bb70580526300`
- annotation: access_control lines 12-12 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/13/vulnerabilities/0)
- annotation: access_control lines 13-13 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/13/vulnerabilities/0)
- finding: `suicidal` SWC-106 lines 12-14 in `SimpleSuicide.sudicideAnyone()` (`sha256:finding:v1:212d32fb7fd0eeb37dd74768c80501d9ec3cb1049d8e7be3a507433c98a02789`)
- automatic decision: POSITIVE (smartbugs-curated:access_control; lines intersect 2 distinct annotated locations)

```solidity
   10: contract SimpleSuicide {
   11:   // <yes> <report> ACCESS_CONTROL
   12:   function sudicideAnyone() {
   13:     selfdestruct(msg.sender);
   14:   }
   15: 
   16: }
```

### Row 2 `p2u:fbb35c9c6f787f118f7a`

- source: `src-c895760e46957af7`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_12.sol`, raw sha256 `0018abe74f5bfb9eea5ddb83dfeacb1a6c738d44a9bed0276890a5cd9845eff2`
- annotation: Unhandled-Exceptions lines 120-124 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_12.csv#row=3)
- annotation: Unhandled-Exceptions lines 120-121 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_12.csv#row=25)
- finding: `unchecked-send` SWC-104 lines 121-121 in `ERC20.bug_unchk3(address)` (`sha256:finding:v1:a110607f2a3a2863b1ec1ea40f4714775811301cc004daa69c54140b0a55fa09`)
- automatic decision: POSITIVE (solidifi:Unhandled-Exceptions; lines intersect 2 distinct annotated locations)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 3 `p2u:02f4200c7d80d470d90b`

- source: `src-3e78e8130b74eb45`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x941d225236464a25eb18076df7da6a91d0f95e9e.sol`, raw sha256 `0769f337c6299f6c4115c265e26f3fa27c2c43d28bd827bb3baed9df673c7956`
- annotation: reentrancy lines 37-37 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/65/vulnerabilities/0)
- finding: `reentrancy-benign` SWC-107 lines 26-26 in `ETH_FUND.Deposit()` (`sha256:finding:v1:a0e21a9f07190ccb40a588c6732c9d21e3a6927091d574011aedbcdc2be19395`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; nearest annotated row of that type 11 lines away)

```solidity
   24:         {
   25:             balances[msg.sender]+=msg.value;
   26:             TransferLog.AddMessage(msg.sender,msg.value,"Deposit");
   27:             lastBlock = block.number;
   28:         }
...
   35:         if(_am<=balances[msg.sender]&&block.number>lastBlock)
   36:         {
   37:             if(msg.sender.call.value(_am)())
   38:             {
   39:                 balances[msg.sender]-=_am;
```

### Row 4 `p2u:0b5b3ff25627d4ce9c66`

- source: `src-eecce48ec493410f`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x52d2e0f9b01101a59b38a3d05c80b7618aeed984.sol`, raw sha256 `3e2f8ad888e177ac8704acf106df993fe1d7779f250c41485d5e4425871ab432`
- annotation: unchecked_low_level_calls lines 20-20 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/103/vulnerabilities/0)
- finding: `unchecked-transfer` SWC-104 lines 13-13 in `EtherGet.withdrawTokens(address)` (`sha256:finding:v1:a688a9b47bc369cfdc726f004036d94b37a52d0fe847d53692ff0d4ea9a523e3`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:unchecked_low_level_calls; nearest annotated row of that type 7 lines away)

```solidity
   11:     function withdrawTokens(address tokenContract) public {
   12:         Token tc = Token(tokenContract);
   13:         tc.transfer(owner, tc.balanceOf(this));
   14:     }
   15:     function withdrawEther() public {
...
   18:     function getTokens(uint num, address addr) public {
   19:         for(uint i = 0; i < num; i++){
   20:             addr.call.value(0 wei)();
   21:         }
   22:     }
```

### Row 5 `p2u:1e4a95f7f928779e0b98`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- finding: `reentrancy-unlimited-gas` SWC-107 lines 524-524 in `LedgerChannel.consensusCloseChannel(bytes32,uint256,uint256[4],string,string)` (`sha256:finding:v1:6a645290864aa02a68126be27cc9bb21dd405b2e7c90ddd449206df469d48f32`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows)

```solidity
  522: 
  523:         if(_balances[0] != 0 || _balances[1] != 0) {
  524:             Channels[_lcID].partyAddresses[0].transfer(_balances[0]);
  525:             Channels[_lcID].partyAddresses[1].transfer(_balances[1]);
  526:         }
```

### Row 6 `p2u:2051c61abe0c72974478`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- finding: `reentrancy-benign` SWC-107 lines 793-796 in `LedgerChannel.byzantineCloseChannel(bytes32)` (`sha256:finding:v1:aec75fc230631c39cfdcdda4a5bc2f9c969c7094c140e2486960d27472196ad0`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows)

```solidity
  791: 
  792:         if(tokenbalanceA != 0 || tokenbalanceI != 0) {
  793:             require(
  794:                 channel.token.transfer(channel.partyAddresses[0], tokenbalanceA),
  795:                 "byzantineCloseChannel: token transfer failure"
  796:             );
  797:             require(
  798:                 channel.token.transfer(channel.partyAddresses[1], tokenbalanceI),
```

### Row 7 `p2u:23e9e570b211745cd688`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- finding: `reentrancy-unlimited-gas` SWC-107 lines 417-417 in `LedgerChannel.LCOpenTimeout(bytes32)` (`sha256:finding:v1:cea69c3d0d29153fd6cb5f825095992cecbda0e08ba0d35c2598318f5ecf4b1d`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows)

```solidity
  415: 
  416:         if(Channels[_lcID].initialDeposit[0] != 0) {
  417:             Channels[_lcID].partyAddresses[0].transfer(Channels[_lcID].ethBalances[0]);
  418:         }
  419:         if(Channels[_lcID].initialDeposit[1] != 0) {
```

### Row 8 `p2u:2c185e4190c696c1751c`

- source: `src-2e1d3d45a8393215`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/unchecked_low_level_calls/0x663e4229142a27f00bafb5d087e1e730648314c3.sol`, raw sha256 `bfb5d42d860bb8831dbf7306694ec37d88032747a8621dd099777b142662e403`
- annotation: unchecked_low_level_calls lines 1496-1496 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/107/vulnerabilities/1)
- annotation: unchecked_low_level_calls lines 2467-2467 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/107/vulnerabilities/2)
- finding: `unchecked-transfer` SWC-104 lines 1961-1961 in `SaleClockAuctionERC20.withdrawERC20Balance(address,address)` (`sha256:finding:v1:10c2b5d4fb640de81090ad7364874562d05e5022fef0f4dae8844f247ed6b001`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:unchecked_low_level_calls; nearest annotated row of that type 465 lines away)

```solidity
 1494:         // We are using this boolean method to make sure that even if one fails it will still work
 1495:         // <yes> <report> UNCHECKED_LL_CALLS
 1496:         bool res = nftAddress.send(this.balance);
 1497:     }
 1498: 
...
 1959:         require (balances[_erc20Address] > 0);
 1960:         require(msg.sender == address(nonFungibleContract));
 1961:         ERC20(_erc20Address).transfer(_to, balances[_erc20Address]);
 1962:     }
 1963: 
...
 2465:         if (balance > subtractFees) {
 2466:              // <yes> <report> UNCHECKED_LL_CALLS
 2467:             cfoAddress.send(balance - subtractFees);
 2468:         }
 2469:     }
```

### Row 9 `p2u:3f176b97d71f1395b260`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- finding: `reentrancy-benign` SWC-107 lines 529-529 in `LedgerChannel.consensusCloseChannel(bytes32,uint256,uint256[4],string,string)` (`sha256:finding:v1:27770b4ba25cf711fb9cc326eebe8d171dbf83ed6e5488d887cd436dd1eb268e`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows)

```solidity
  527: 
  528:         if(_balances[2] != 0 || _balances[3] != 0) {
  529:             require(Channels[_lcID].token.transfer(Channels[_lcID].partyAddresses[0], _balances[2]),"happyCloseChannel: token transfer failure");
  530:             require(Channels[_lcID].token.transfer(Channels[_lcID].partyAddresses[1], _balances[3]),"happyCloseChannel: token transfer failure");
  531:         }
```

### Row 10 `p2u:420fad614b2890c46cb3`

- source: `src-3efa0175226ef29b`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/access_control/phishable.sol`, raw sha256 `8525b9c841c6378acc4771ef8e5139aee074c1b508b68f1129120b4d19b79e8a`
- annotation: access_control lines 20-20 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/10/vulnerabilities/0)
- finding: `arbitrary-send-eth` SWC-105 lines 21-21 in `Phishable.withdrawAll(address)` (`sha256:finding:v1:5ec4e7e49e1d68594d130a90a46bbb4495f0858fc98bc31262468f79f98736f4`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:access_control; nearest annotated row of that type 1 lines away)

```solidity
   18:     function withdrawAll(address _recipient) public {
   19:         // <yes> <report> ACCESS_CONTROL
   20:         require(tx.origin == owner);
   21:         _recipient.transfer(this.balance);
   22:     }
   23: }
```

### Row 11 `p2u:4805967a6b925daf5978`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- finding: `reentrancy-benign` SWC-107 lines 439-439 in `LedgerChannel.joinChannel(bytes32,uint256[2])` (`sha256:finding:v1:1e06d79070734aa3713e6e4327ea4c9e206f873fefd9dd4b9c6af52ad816b793`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows)

```solidity
  437:         }
  438:         if(_balances[1] != 0) {
  439:             require(Channels[_lcID].token.transferFrom(msg.sender, this, _balances[1]),"joinChannel: token transfer failure");
  440:             Channels[_lcID].erc20Balances[1] = _balances[1];
  441:         }
```

### Row 12 `p2u:68ec01412064295fe4cc`

- source: `src-582d349adf9ffd2b`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xa11e4ed59dc94e69612f3111942626ed513cb172.sol`, raw sha256 `299c6fcc28ea3d4d0d26abdb76fe69dd8ddba33e37c54223259055308962d785`
- annotation: time_manipulation lines 35-35 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/86/vulnerabilities/0)
- finding: `timestamp` SWC-116 lines 38-38 in `EtherLotto.play()` (`sha256:finding:v1:afd46968c4904ae7f7a5b2a34c2a342a4094cc262cd8ffffbec6e4609b1c237b`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:time_manipulation; nearest annotated row of that type 3 lines away)

```solidity
   33: 
   34:         // Compute some *almost random* value for selecting winner from current transaction.
   35:         var random = uint(sha3(block.timestamp)) % 2;
   36: 
   37:         // Distribution: 50% of participants will be winners.
   38:         if (random == 0) {
   39: 
   40:             // Send fee to bank account.
```

### Row 13 `p2u:6a0f8a6efb9d43f6e4ba`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- finding: `reentrancy-events` SWC-107 lines 398-398 in `LedgerChannel.createChannel(bytes32,address,uint256,address,uint256[2])` (`sha256:finding:v1:b3e36de882c188d34dded1622f08a94f5992494364b0680a6421d891307912e5`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows)

```solidity
  396:         if(_balances[1] != 0) {
  397:             Channels[_lcID].token = HumanStandardToken(_token);
  398:             require(Channels[_lcID].token.transferFrom(msg.sender, this, _balances[1]),"CreateChannel: token transfer failure");
  399:             Channels[_lcID].erc20Balances[0] = _balances[1];
  400:         }
```

### Row 14 `p2u:6a56a85e5630858081d0`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- finding: `reentrancy-unlimited-gas` SWC-107 lines 788-788 in `LedgerChannel.byzantineCloseChannel(bytes32)` (`sha256:finding:v1:7f6cb3030bc50192c02aca98154b8ae63ce6d1439129691c74f26e46feb6e88f`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows)

```solidity
  786: 
  787:         if(ethbalanceA != 0 || ethbalanceI != 0) {
  788:             channel.partyAddresses[0].transfer(ethbalanceA);
  789:             channel.partyAddresses[1].transfer(ethbalanceI);
  790:         }
```

### Row 15 `p2u:7763322a9c376d4f66f6`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- finding: `reentrancy-no-eth` SWC-107 lines 463-463 in `LedgerChannel.deposit(bytes32,address,uint256,bool)` (`sha256:finding:v1:680f92655fba0fce9eeb4c962ac311dd34b0926d2afa62b5107d5eb3c682a91c`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows)

```solidity
  461:         if (Channels[_lcID].partyAddresses[0] == recipient) {
  462:             if(isToken) {
  463:                 require(Channels[_lcID].token.transferFrom(msg.sender, this, _balance),"deposit: token transfer failure");
  464:                 Channels[_lcID].erc20Balances[2] += _balance;
  465:             } else {
```

### Row 16 `p2u:c05d648d2a88640985f4`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- finding: `reentrancy-events` SWC-107 lines 439-439 in `LedgerChannel.joinChannel(bytes32,uint256[2])` (`sha256:finding:v1:176d4900dae6374626004e46a3ca32076673a1f78a4855f12e12f4a64b62df83`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows)

```solidity
  437:         }
  438:         if(_balances[1] != 0) {
  439:             require(Channels[_lcID].token.transferFrom(msg.sender, this, _balances[1]),"joinChannel: token transfer failure");
  440:             Channels[_lcID].erc20Balances[1] = _balances[1];
  441:         }
```

### Row 17 `p2u:f0037267f2ff3f3d2cd3`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- finding: `reentrancy-events` SWC-107 lines 417-417 in `LedgerChannel.LCOpenTimeout(bytes32)` (`sha256:finding:v1:48574d2c2eea5c67c781e429c504bdf397b4c061fa68c4ccb8f6362d718ae09c`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:reentrancy; type annotated, no mapped rows)

```solidity
  415: 
  416:         if(Channels[_lcID].initialDeposit[0] != 0) {
  417:             Channels[_lcID].partyAddresses[0].transfer(Channels[_lcID].ethBalances[0]);
  418:         }
  419:         if(Channels[_lcID].initialDeposit[1] != 0) {
```

### Row 18 `p2u:00126d850810845a0c3b`

- source: `src-83491ebd2859a402`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Re-entrancy/buggy_30.sol`, raw sha256 `e980c9dc84521ae5f3b610bd5eb94b6114a2cddc6b77ea9b4c498582caf23464`
- annotation: Re-entrancy lines 325-332 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_30.csv#row=42)
- annotation: Re-entrancy lines 338-342 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_30.csv#row=41)
- finding: `reentrancy-benign` SWC-107 lines 317-317 in `ERC777.transfer(address,uint256)` (`sha256:finding:v1:bc77ddc0a60a2cba938495fc3804505ab43179de4eb84c20ab90241469fc90fb`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 8 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 19 `p2u:2269440a7410fed8229d`

- source: `src-9f6583b762cde32f`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Re-entrancy/buggy_21.sol`, raw sha256 `7a25559a3b3670044bb18db38c2450a7ad4a2df3b88436a436922d79f4591355`
- annotation: Re-entrancy lines 287-292 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_21.csv#row=20)
- annotation: Re-entrancy lines 315-322 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_21.csv#row=21)
- finding: `reentrancy-unlimited-gas` SWC-107 lines 300-300 in `StableDEX.withdraw(uint8,address,uint256)` (`sha256:finding:v1:30512614d27d199a9b9b936c6c3c458777d6e0428be88cfaf4c031535fbf836e`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 8 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 20 `p2u:30f2eaea9950db7c0d7a`

- source: `src-83491ebd2859a402`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Re-entrancy/buggy_30.sol`, raw sha256 `e980c9dc84521ae5f3b610bd5eb94b6114a2cddc6b77ea9b4c498582caf23464`
- annotation: Re-entrancy lines 582-589 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_30.csv#row=29)
- annotation: Re-entrancy lines 551-559 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_30.csv#row=30)
- finding: `reentrancy-events` SWC-107 lines 573-573 in `ERC777._burn(address,address,uint256,bytes,bytes)` (`sha256:finding:v1:d46641b75ca4207cd4fb33d155b9f2491ee2fc30dffc994d8d1753d98cb1cb2e`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 9 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 21 `p2u:5a2d8cc8f7ee988735ff`

- source: `src-91df35522a20a655`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_24.sol`, raw sha256 `5362fad8ffd80cd469a4d0b43a2bec0fc20c91abc0666940fb7514c427c58d0f`
- annotation: Timestamp-Dependency lines 493-501 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_24.csv#row=22)
- annotation: Timestamp-Dependency lines 516-524 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_24.csv#row=21)
- finding: `timestamp` SWC-116 lines 504-504 in `FomoFeast.getAvaliableStaticCommissionAmount(FomoFeast.User)` (`sha256:finding:v1:c48e6ea86381dbace19271c0c73af3296b1c12f7aa5b219b55988f82468aa84c`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Timestamp-Dependency; nearest annotated row of that type 3 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 22 `p2u:6a81666eebc815d18efa`

- source: `src-d0e9635ac4f2e6ae`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Re-entrancy/buggy_33.sol`, raw sha256 `d60056a49d134698a9237e03297539263ca6c42d3963f1abf6c2a7678260393c`
- annotation: Re-entrancy lines 229-236 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_33.csv#row=11)
- annotation: Re-entrancy lines 246-253 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_33.csv#row=10)
- finding: `reentrancy-benign` SWC-107 lines 241-241 in `Staking.startStaking(uint256)` (`sha256:finding:v1:5a2c78b7fdca0cd30c76f453e21aa8569e80d3c03d6e2f33104eb6bfa331bede`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 5 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 23 `p2u:6b550eee05d42e475a18`

- source: `src-24748e11bcfcce11`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unchecked-Send/buggy_18.sol`, raw sha256 `9ffca898b4586eccb5befa7d16cd187d830b9ede9f5ce5b53e3011cc9e552585`
- annotation: Unchecked-Send lines 75-76 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unchecked-Send/BugLog_18.csv#row=4)
- annotation: Unchecked-Send lines 75-76 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unchecked-Send/BugLog_18.csv#row=28)
- finding: `arbitrary-send-eth` SWC-105 lines 78-78 in `ERC20Interface.bug_unchk_send8()` (`sha256:finding:v1:2c80ec88dd55a51ed3ebe828e5e7b24ef1fe66e30f4a91bb805369ca14025809`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Unchecked-Send; nearest annotated row of that type 2 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 24 `p2u:6ddc0c1a3c291015e8be`

- source: `src-98dbcb9ba178abf8`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_42.sol`, raw sha256 `fe1e7f619e1ea4adcbb93af5f41d9954248c6b0a3ce6cb4c9399aaf516a3ca5d`
- annotation: Timestamp-Dependency lines 189-193 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_42.csv#row=11)
- annotation: Timestamp-Dependency lines 205-213 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_42.csv#row=10)
- finding: `timestamp` SWC-116 lines 198-198 in `Staking.redeem()` (`sha256:finding:v1:103c96cb647d2e83cb4889b9d07dd8cd55a22e0032bb34c03c5656f8cdb79f85`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Timestamp-Dependency; nearest annotated row of that type 5 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 25 `p2u:8d0569dc59a452320cbe`

- source: `src-83491ebd2859a402`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Re-entrancy/buggy_30.sol`, raw sha256 `e980c9dc84521ae5f3b610bd5eb94b6114a2cddc6b77ea9b4c498582caf23464`
- annotation: Re-entrancy lines 551-559 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_30.csv#row=30)
- annotation: Re-entrancy lines 523-528 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_30.csv#row=31)
- finding: `reentrancy-benign` SWC-107 lines 545-545 in `ERC777._send(address,address,address,uint256,bytes,bytes,bool)` (`sha256:finding:v1:77f12e961ef1f7d33cb9ae078b728a0d3c29e618b52792cb359f2b70dcefae8d`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 6 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 26 `p2u:a46804f7d049f034bd83`

- source: `src-ad110c477086c97b`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_35.sol`, raw sha256 `6fb0757e5a280bc4bd877b6e1ade0f9f9d922c7a9c8a5bbf0ae8e2e86767fd5e`
- annotation: Unhandled-Exceptions lines 416-418 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_35.csv#row=13)
- annotation: Unhandled-Exceptions lines 404-406 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_35.csv#row=14)
- finding: `unchecked-transfer` SWC-104 lines 413-413 in `BitpayerDEX.withdrawToken(address,uint256)` (`sha256:finding:v1:36b08ef8098677e35845fde13c686f4e51e0e66e2dd283cfd5a99749b19aafb3`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Unhandled-Exceptions; nearest annotated row of that type 3 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 27 `p2u:a4c7a5f6bdc7adccf028`

- source: `src-7ffad6ddefe47924`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Re-entrancy/buggy_29.sol`, raw sha256 `118efce476d6db982437b4440bfa9dd7e7bd210c252a46c2d9c80f35f8c47bfe`
- annotation: Re-entrancy lines 339-346 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_29.csv#row=10)
- annotation: Re-entrancy lines 378-383 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_29.csv#row=9)
- finding: `reentrancy-unlimited-gas` SWC-107 lines 361-361 in `RaffleTokenExchange.buyRaffle(uint256[],uint256[])` (`sha256:finding:v1:a7686d7aaf5b7741cd0521fe81182b788d2feb008d89faaf5cf782345c2cabe1`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 15 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 28 `p2u:a4dd1e85f1d0ef51a55d`

- source: `src-643e140c32caf400`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unchecked-Send/buggy_12.sol`, raw sha256 `d7ad48e99ccb650a8f4449cd915b176602e72e4edbe769093816431cc0ec455c`
- annotation: Unchecked-Send lines 113-114 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unchecked-Send/BugLog_12.csv#row=3)
- annotation: Unchecked-Send lines 113-114 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unchecked-Send/BugLog_12.csv#row=25)
- finding: `arbitrary-send-eth` SWC-105 lines 116-116 in `ERC20.bug_unchk_send27()` (`sha256:finding:v1:43ee63707eb4fb781ffb15a803d8ffddb09669be81cf79a178852f0aa88f2b7c`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Unchecked-Send; nearest annotated row of that type 2 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 29 `p2u:ac2bb0ddc6dde86a375d`

- source: `src-b8248c73bbe18733`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_47.sol`, raw sha256 `e03c10130ca63f3c21910a0d4a9d80e8080eeafaefa193353edd85aecb8b6d82`
- annotation: Timestamp-Dependency lines 334-336 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_47.csv#row=9)
- annotation: Timestamp-Dependency lines 351-355 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_47.csv#row=8)
- finding: `timestamp` SWC-116 lines 343-343 in `AcunarIEO.getCurrentState()` (`sha256:finding:v1:bc7a103651bf67028aaf9b74ca8862b1c5fdf9af4bdb117fbf6dd39b0c2a17f9`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Timestamp-Dependency; nearest annotated row of that type 7 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 30 `p2u:df3a0f692538d8cec059`

- source: `src-9f6583b762cde32f`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Re-entrancy/buggy_21.sol`, raw sha256 `7a25559a3b3670044bb18db38c2450a7ad4a2df3b88436a436922d79f4591355`
- annotation: Re-entrancy lines 315-322 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_21.csv#row=21)
- annotation: Re-entrancy lines 287-292 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_21.csv#row=20)
- finding: `reentrancy-benign` SWC-107 lines 308-308 in `StableDEX.withdraw(uint8,address,uint256)` (`sha256:finding:v1:fd025c090a248468c7ef3d00fe7cd1626666e3ddb03a599f3c7de351bbefba31`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 7 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 31 `p2u:f1d430fed4270e65af9b`

- source: `src-7a5e324a5adeee27`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Re-entrancy/buggy_47.sol`, raw sha256 `e883200a181e6df6fb29e78558d591c539fc59d55d766c97b9174576fe67b37a`
- annotation: Re-entrancy lines 473-480 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_47.csv#row=6)
- annotation: Re-entrancy lines 439-443 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_47.csv#row=7)
- finding: `reentrancy-unlimited-gas` SWC-107 lines 464-464 in `AcunarIEO.invest()` (`sha256:finding:v1:60bad0e6d74433d8497d77c89a80bd7565e4a2bca423641a09580e9d1bc55a11`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 9 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 32 `p2u:fc43ca02ff5a91c272e5`

- source: `src-83491ebd2859a402`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Re-entrancy/buggy_30.sol`, raw sha256 `e980c9dc84521ae5f3b610bd5eb94b6114a2cddc6b77ea9b4c498582caf23464`
- annotation: Re-entrancy lines 582-589 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_30.csv#row=29)
- annotation: Re-entrancy lines 551-559 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_30.csv#row=30)
- finding: `reentrancy-benign` SWC-107 lines 573-573 in `ERC777._burn(address,address,uint256,bytes,bytes)` (`sha256:finding:v1:8c90dba1cd74131fe7c277fe3a9245466c9407b0b1cc3194c82016c4e8979eb7`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:Re-entrancy; nearest annotated row of that type 9 lines away)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 33 `p2u:163daa0391c9d762b0bb`

- source: `src-d18fe2a3e987edde`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x3e013fc32a54c4c5b6991ba539dcd0ec4355c859.sol`, raw sha256 `6ed8efe5754209202c4d5b2d09c097659d284f6a8371fcf73d8b206540c1834c`
- annotation: unchecked_low_level_calls lines 22-22 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/97/vulnerabilities/0)
- finding: `low-level-calls` SWC-104 lines 22-22 in `MultiplicatorX4.Command(address,bytes)` (`sha256:finding:v1:5a88e1bca634785fe03565bbe6703a2588242e8e421b461792b9ce218f8fcfdd`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
   20:     {
   21:         require(msg.sender == Owner);
   22:         adr.call.value(msg.value)(data);
   23:     }
   24: 
```

### Row 34 `p2u:1db16ebb6e9b9809c687`

- source: `src-6b750f85e1b9ee98`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf70d589d76eebdd7c12cc5eec99f8f6fa4233b9e.sol`, raw sha256 `27c589f8fde9e6d0d72879b7c5b269351d38b0115a9af14d7eb763ccdcb34dcd`
- annotation: unchecked_low_level_calls lines 37-37 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/137/vulnerabilities/0)
- finding: `external-function` slither:external-function lines 32-38 in `WhaleGiveaway2.Command(address,bytes)` (`sha256:finding:v1:e36417e4f1da52f6c892dff076d961e201603ebde9e9029d517b719d595e251d`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
   30:     }
   31: 
   32:     function Command(address adr,bytes data)
   33:     payable
   34:     public
   35:     {
   36:         require(msg.sender == Owner);
   37:         adr.call.value(msg.value)(data);
   38:     }
   39: }
```

### Row 35 `p2u:383ca31ae14218d3f302`

- source: `src-030be1090458e5d9`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/unchecked_low_level_calls/etherpot_lotto.sol`, raw sha256 `42df68b79df9483a424dc0ce1aba6fd2382b20339ca23a62e881c52a52575b2f`
- annotation: unchecked_low_level_calls lines 109-109 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/138/vulnerabilities/0)
- finding: `reentrancy-unlimited-gas` SWC-107 lines 109-109 in `Lotto.cash(uint256,uint256)` (`sha256:finding:v1:ca22f51b23a0614ac2714e607eff3d29ee79ad8b0728fae87596962547328ded`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
  107: 
  108:          // <yes> <report> UNCHECKED_LL_CALLS
  109:          winner.send(subpot);
  110: 
  111:          rounds[roundIndex].isCashed[subpotIndex] = true;
```

### Row 36 `p2u:5188897493dffd31c76a`

- source: `src-81d6257cc9c447e2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x7a4349a749e59a5736efb7826ee3496a2dfd5489.sol`, raw sha256 `49d98c1c537b35c638cb3a6e027c5bb0b4016361de15b0acda78bac0ec4182f3`
- annotation: unchecked_low_level_calls lines 37-37 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/110/vulnerabilities/0)
- finding: `missing-zero-check` SWC-123 lines 37-37 in `WhaleGiveaway1.Command(address,bytes)` (`sha256:finding:v1:d4f86166d9eea24599d8c4fe2c77a396788580b51c5f69eb4bcb87ae4afadf20`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
   35:     {
   36:         require(msg.sender == Owner);
   37:         adr.call.value(msg.value)(data);
   38:     }
   39: }
```

### Row 37 `p2u:6eb619d3df62487f7f68`

- source: `src-a3036d6341a076a1`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xe894d54dca59cb53fe9cbc5155093605c7068220.sol`, raw sha256 `8c3f7a9b5a6590bbd1a66d1ceed591620ba00f1078185b345b5592a06c131868`
- annotation: unchecked_low_level_calls lines 10-10 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/133/vulnerabilities/0)
- finding: `calls-loop` SWC-113 lines 10-10 in `airDrop.transfer(address,address,address[],uint256,uint256)` (`sha256:finding:v1:024647fac05801558fe1fa1ce2bf116d7dfe3c2336eea1c02bbdd89fd0a99ffd`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
    8:         uint _value = v * 10 ** _decimals;
    9:         for(uint i=0;i<_tos.length;i++){
   10:             caddress.call(id,from,_tos[i],_value);
   11:         }
   12:         return true;
```

### Row 38 `p2u:7c282eb0436d7064e973`

- source: `src-a3036d6341a076a1`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xe894d54dca59cb53fe9cbc5155093605c7068220.sol`, raw sha256 `8c3f7a9b5a6590bbd1a66d1ceed591620ba00f1078185b345b5592a06c131868`
- annotation: unchecked_low_level_calls lines 10-10 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/133/vulnerabilities/0)
- finding: `missing-zero-check` SWC-123 lines 10-10 in `airDrop.transfer(address,address,address[],uint256,uint256)` (`sha256:finding:v1:19c5fa4175cc603cfc203dbef58b8fc06ba85ab10d740843c126c1e120fab419`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
    8:         uint _value = v * 10 ** _decimals;
    9:         for(uint i=0;i<_tos.length;i++){
   10:             caddress.call(id,from,_tos[i],_value);
   11:         }
   12:         return true;
```

### Row 39 `p2u:8ec47a296bce628a90c4`

- source: `src-e0a873368473876e`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xb37f18af15bafb869a065b61fc83cfc44ed9cc27.sol`, raw sha256 `5d17ecbeba6fdff14b4d3b02e7e73f7e1b98a9a6064626f8fdbf0459a6922f8d`
- annotation: unchecked_low_level_calls lines 26-26 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/122/vulnerabilities/0)
- finding: `missing-zero-check` SWC-123 lines 26-26 in `SimpleWallet.sendMoney(address,uint256)` (`sha256:finding:v1:40c2b41413502ca4a57566b19ce5340dc8ce21261c0363960fff039556581266`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
   24: 
   25:     function sendMoney(address _target, uint _value) public onlyOwner {
   26:         _target.call.value(_value)();
   27:     }
   28: }
```

### Row 40 `p2u:969dc2649ba70e38ab5b`

- source: `src-eb425e0b6c53a0f4`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/unchecked_low_level_calls/0x7d09edb07d23acb532a82be3da5c17d9d85806b4.sol`, raw sha256 `bbf1dd05a6ff65c4c73313271ec59f58ae60c51ccf7d9dd4debafaab63b0b3cc`
- annotation: unchecked_low_level_calls lines 198-198 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/111/vulnerabilities/0)
- finding: `reentrancy-events` SWC-107 lines 198-198 in `PoCGame.donateToWhale(uint256)` (`sha256:finding:v1:006eb74abff6eadd3a41e60aeb52e652f23597209707a1d33d6750eb58ce3d95`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
  196:     {
  197:         // <yes> <report> UNCHECKED_LL_CALLS
  198:         whale.call.value(amount)(bytes4(keccak256("donate()")));
  199:         totalDonated += amount;
  200:         emit Donate(amount, whale, msg.sender);
```

### Row 41 `p2u:cf2ca60988900ab95dd1`

- source: `src-eecce48ec493410f`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x52d2e0f9b01101a59b38a3d05c80b7618aeed984.sol`, raw sha256 `3e2f8ad888e177ac8704acf106df993fe1d7779f250c41485d5e4425871ab432`
- annotation: unchecked_low_level_calls lines 20-20 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/103/vulnerabilities/0)
- finding: `low-level-calls` SWC-104 lines 20-20 in `EtherGet.getTokens(uint256,address)` (`sha256:finding:v1:ed69b4bf8f7ad48f3eb3101254ae84ff98e1e0000cd18f3cf0ae4a8583458252`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
   18:     function getTokens(uint num, address addr) public {
   19:         for(uint i = 0; i < num; i++){
   20:             addr.call.value(0 wei)();
   21:         }
   22:     }
```

### Row 42 `p2u:d17b573c68f66c5f5623`

- source: `src-98dac106cbd2c3e7`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/arithmetic/BECToken.sol`, raw sha256 `5765dccd66c76ce39da689c314364dc380e0b6a984ad351c5f81eb8e35e749b9`
- annotation: arithmetic lines 264-264 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/18/vulnerabilities/0)
- finding: `external-function` slither:external-function lines 261-274 in `PausableToken.batchTransfer(address[],uint256)` (`sha256:finding:v1:55c66603ea5755c35790e5a0196a339c0152475bd2ca464ee906957373faecff`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type arithmetic)

```solidity
  259:   }
  260: 
  261:   function batchTransfer(address[] _receivers, uint256 _value) public whenNotPaused returns (bool) {
  262:     uint cnt = _receivers.length;
  263:     // <yes> <report> ARITHMETIC
  264:     uint256 amount = uint256(cnt) * _value;
  265:     require(cnt > 0 && cnt <= 20);
  266:     require(_value > 0 && balances[msg.sender] >= amount);
  267: 
  268:     balances[msg.sender] = balances[msg.sender].sub(amount);
```

### Row 43 `p2u:d44fd0ebf742bf522246`

- source: `src-a24534f41eb33842`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xd2018bfaa266a9ec0a1a84b061640faa009def76.sol`, raw sha256 `b08bb042b63b9e09df3a665c4fddfb39443c2f0a9a61dbe02c4e4fabebc3353e`
- annotation: unchecked_low_level_calls lines 37-37 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/127/vulnerabilities/0)
- finding: `naming-convention` slither:naming-convention lines 32-38 in `Pie.Command(address,bytes)` (`sha256:finding:v1:25c86acea47d7cdee08a104dbe9f7c752c60e4b6a60c50b06a92e21a0f3855a2`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
   30:     }
   31: 
   32:     function Command(address adr,bytes data)
   33:     payable
   34:     public
   35:     {
   36:         require(msg.sender == Owner);
   37:         adr.call.value(msg.value)(data);
   38:     }
   39: }
```

### Row 44 `p2u:e403031f87bb31eb5dbb`

- source: `src-033b1a14d1ef4478`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x96edbe868531bd23a6c05e9d0c424ea64fb1b78b.sol`, raw sha256 `3aede6faab00a34b61e629618c6f591727252a67a744cebecbd2a4658716290c`
- annotation: reentrancy lines 56-56 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/66/vulnerabilities/0)
- finding: `low-level-calls` SWC-104 lines 56-56 in `PENNY_BY_PENNY.Collect(uint256)` (`sha256:finding:v1:7e6018099ddc7a796e8fa700d53647cd80d8779581447f8c4ed798df63939465`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type reentrancy)

```solidity
   54:         if( acc.balance>=MinSum && acc.balance>=_am && now>acc.unlockTime)
   55:         {
   56:             if(msg.sender.call.value(_am)())
   57:             {
   58:                 acc.balance-=_am;
```

### Row 45 `p2u:f0dea1193184c9f6e5b1`

- source: `src-68d9fd833e30dd3c`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xbebbfe5b549f5db6e6c78ca97cac19d1fb03082c.sol`, raw sha256 `4c5f65db46c075faad146b0f70901ae2c964f30d42e17263570137e65154d73a`
- annotation: unchecked_low_level_calls lines 7-7 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/126/vulnerabilities/0)
- finding: `missing-zero-check` SWC-123 lines 7-7 in `Proxy.proxy(address,bytes)` (`sha256:finding:v1:f07eb325291ed8a508b850b05c27dddfa510adb1682395ae04743ba6d43a5f6a`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
    5:     function transferOwner(address _owner) public onlyOwner { Owner = _owner; }
    6:     function proxy(address target, bytes data) public payable {
    7:         target.call.value(msg.value)(data);
    8:     }
    9: }
```

### Row 46 `p2u:f18b587ec35a53d7b793`

- source: `src-eb425e0b6c53a0f4`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/unchecked_low_level_calls/0x7d09edb07d23acb532a82be3da5c17d9d85806b4.sol`, raw sha256 `bbf1dd05a6ff65c4c73313271ec59f58ae60c51ccf7d9dd4debafaab63b0b3cc`
- annotation: unchecked_low_level_calls lines 210-210 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/111/vulnerabilities/1)
- finding: `reentrancy-benign` SWC-107 lines 210-210 in `PoCGame.loseWager(uint256)` (`sha256:finding:v1:4c3e562e7c5104dd917ba908e9a12703653c5f0f3dae1e6a6d44b7a6737d4cec`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type unchecked_low_level_calls)

```solidity
  208:     {
  209:         // <yes> <report> UNCHECKED_LL_CALLS
  210:         whale.call.value(amount)(bytes4(keccak256("donate()")));
  211:         totalDonated += amount;
  212:         emit Lose(amount, msg.sender);
```

### Row 47 `p2u:ff8fa5bf00b9d0785d58`

- source: `src-4f1a5d986995e34b`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xb5e1b1ee15c6fa0e48fce100125569d430f1bd12.sol`, raw sha256 `4df5a9ed5f4465a491c4646e2fde889c95606f0a800e34ae5790dd7736087352`
- annotation: reentrancy lines 34-34 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/68/vulnerabilities/0)
- finding: `naming-convention` slither:naming-convention lines 3-44 in `Private_Bank` (`sha256:finding:v1:523c1fd8ca6a0d888f7adaf95ffe11562fe29dd8a3d25bd356908f367e7776fb`)
- automatic decision: BENCHMARK_UNMATCHED (smartbugs-curated:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type reentrancy)

```solidity
    1: pragma solidity ^0.4.19;
    2: 
    3: contract Private_Bank
    4: {
    5:     mapping (address => uint) public balances;
    6: 
    7:     uint public MinDeposit = 1 ether;
    8: 
    9:     Log TransferLog;
   10: 
...
   32:         {
   33: 
   34:             if(msg.sender.call.value(_am)())
   35:             {
   36:                 balances[msg.sender]-=_am;
```

### Row 48 `p2u:15712bdb994b5c7d2bd9`

- source: `src-7eabede082705744`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_16.sol`, raw sha256 `b330232626dd9cd80f589284d7d471c9657102f305102168e4e0dd82ded7ba68`
- annotation: Unhandled-Exceptions lines 281-289 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_16.csv#row=19)
- finding: `naming-convention` slither:naming-convention lines 285-289 in `ExclusivePlatform.sendToWinner_unchk32()` (`sha256:finding:v1:4b5489fd5db6df04cd90bcbd881f6804b51ac0d3af4d462e2a37607e9bc4f1e5`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Unhandled-Exceptions)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 49 `p2u:1c5bbb1e05601eace2a3`

- source: `src-4537316657266c59`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/TOD/buggy_16.sol`, raw sha256 `08f33f7e1dbdfa80084cb94abce057d3f37d46e178f294d9bd37a06e0b201d4c`
- annotation: TOD lines 104-121 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/TOD/BugLog_16.csv#row=30)
- finding: `uninitialized-state` SWC-109 lines 105-105 in `ERC20Interface` (`sha256:finding:v1:a231172d19d3b0448c74f1b056ad11b7a0f3d0020a92db7745193cf3794f8ca0`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type TOD)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 50 `p2u:24881d26570923abd959`

- source: `src-3752b7c9d93d77c6`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_22.sol`, raw sha256 `0e1a5c1f6c13a24348243ed4cd101acd3cbacfa5374873a421ac9f399a1cea5c`
- annotation: Unhandled-Exceptions lines 335-339 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_22.csv#row=15)
- annotation: Unhandled-Exceptions lines 335-339 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_36.csv#row=15)
- finding: `naming-convention` slither:naming-convention lines 335-339 in `MindsyncPlatform.bug_unchk7()` (`sha256:finding:v1:4e5627be47abf6f853698e36e594996769d964f2a6ffccc5dba1b9ca2cffd6b3`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 2 annotation row(s) of type Unhandled-Exceptions)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 51 `p2u:4aa29c8da1eefd239d9d`

- source: `src-7eabede082705744`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_16.sol`, raw sha256 `b330232626dd9cd80f589284d7d471c9657102f305102168e4e0dd82ded7ba68`
- annotation: Unhandled-Exceptions lines 60-67 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_16.csv#row=31)
- finding: `uninitialized-local` SWC-109 lines 61-61 in `ERC20Interface.bug_unchk42()` (`sha256:finding:v1:90ca4c81e7e23f5756412766a32044f408ff1451b98e77d7346f624208fc2ef7`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Unhandled-Exceptions)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 52 `p2u:5183cec195a9dca6c9ce`

- source: `src-9f580c7650c5c86a`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Overflow-Underflow/buggy_35.sol`, raw sha256 `9377e088266b5ace691c5139905b570413b143d20d487e53946c04b2d2130cef`
- annotation: Overflow-Underflow lines 287-290 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Overflow-Underflow/BugLog_35.csv#row=3)
- finding: `naming-convention` slither:naming-convention lines 287-290 in `BitpayerDEX.bug_intou27()` (`sha256:finding:v1:3962081894eda5fa8c218b599fe8fe70cdb594c1df18e0eae86d8c5e943a7e76`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Overflow-Underflow)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 53 `p2u:599b72bd920b0114de49`

- source: `src-06f6911003fd19e5`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/tx.origin/buggy_34.sol`, raw sha256 `afe641e5e3e75ae90778bb8e27ca9b0af76c4d3f30ec4615b051a718f4646eb2`
- annotation: tx.origin lines 501-503 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/tx.origin/BugLog_34.csv#row=33)
- finding: `naming-convention` slither:naming-convention lines 501-503 in `LollypopToken.bug_txorigin36(address)` (`sha256:finding:v1:a37f3f5130f0d823cdb626717c9254c4612a03491edd86c19eb826d4fcc76f59`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type tx.origin)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 54 `p2u:5cf770c46832de50c1f7`

- source: `src-7ffad6ddefe47924`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Re-entrancy/buggy_29.sol`, raw sha256 `118efce476d6db982437b4440bfa9dd7e7bd210c252a46c2d9c80f35f8c47bfe`
- annotation: Re-entrancy lines 399-406 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Re-entrancy/BugLog_29.csv#row=8)
- finding: `naming-convention` slither:naming-convention lines 400-406 in `RaffleTokenExchange.claimReward_re_ent39()` (`sha256:finding:v1:0fe2bf31107c93e0ad9ae8a07119375ee07244a14f8f129a5257763ab57f75b4`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Re-entrancy)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 55 `p2u:7fae7682506cd34cf9d9`

- source: `src-91df35522a20a655`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_24.sol`, raw sha256 `5362fad8ffd80cd469a4d0b43a2bec0fc20c91abc0666940fb7514c427c58d0f`
- annotation: Timestamp-Dependency lines 265-269 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_24.csv#row=39)
- finding: `naming-convention` slither:naming-convention lines 265-265 in `FomoFeast` (`sha256:finding:v1:a9a45529e2aced823e79dd26dc2d35595421d1582d454f8193413640340536dc`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Timestamp-Dependency)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 56 `p2u:8c77772b45b79db218a5`

- source: `src-dcd66f45bea3f1e0`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/TOD/buggy_45.sol`, raw sha256 `a5cc4e1d44dd2084bc6c7ef2e4ac362b42a429e369ee497692473384e373dfc2`
- annotation: TOD lines 9-21 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/TOD/BugLog_45.csv#row=8)
- finding: `naming-convention` slither:naming-convention lines 10-16 in `StockBet.play_TOD39(bytes32)` (`sha256:finding:v1:42305807d38352ecf517dfa426925beec86ecca2fef43e79963f48bb4c3dc2d0`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type TOD)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 57 `p2u:9b6f642f040787300974`

- source: `src-f56ef7a4bb3e8630`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_16.sol`, raw sha256 `ff886ca25f78b56141c66bdae0d9a32e4ace8750566b11cca4461b5f6b8235ab`
- annotation: Timestamp-Dependency lines 330-333 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_16.csv#row=16)
- finding: `incorrect-equality` SWC-132 lines 332-332 in `ExclusivePlatform.play_tmstmp14(uint256)` (`sha256:finding:v1:b27e1478ec92900f7bd434c7a25e5a7511475d637d4708dbc24f4bb650310dc4`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Timestamp-Dependency)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 58 `p2u:ecb147a39ed32fbea4f7`

- source: `src-2c92f41170f51bc3`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/TOD/buggy_20.sol`, raw sha256 `ff19ff4b84245868ab0b97837fe05e7dfa31a84cb96312585e4525e4eafe5939`
- annotation: TOD lines 743-760 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/TOD/BugLog_20.csv#row=7)
- finding: `constable-states` slither:constable-states lines 744-744 in `RampInstantEthPool` (`sha256:finding:v1:0d9aa6588d61c547d2d9f34801b5fe674758ded46cb55d828165cf22c76c898e`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type TOD)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 59 `p2u:f3e458a9dc91fbf6643e`

- source: `src-91ee098bab73b5d2`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/TOD/buggy_41.sol`, raw sha256 `441a01564c75fe6fa9ac4f0edab4676da09168c9f4b339371d5983b51291fb67`
- annotation: TOD lines 142-154 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/TOD/BugLog_41.csv#row=2)
- finding: `naming-convention` slither:naming-convention lines 151-154 in `AO.getReward_TOD31()` (`sha256:finding:v1:ab4f1ee1d2b37a123b8befa8b824e4fa015393c1bfd6de2bef6fcf42125ab9e7`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type TOD)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 60 `p2u:f6c3fa6c9f07569aba91`

- source: `src-51741b87e4a2f665`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_38.sol`, raw sha256 `8be9af0db9d6c218fb7d3be731f479ffe79f2a0edb92490ad9461eca06b6ea6b`
- annotation: Unhandled-Exceptions lines 265-273 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_38.csv#row=7)
- finding: `uninitialized-state` SWC-109 lines 266-266 in `BIGBOMBv2` (`sha256:finding:v1:01a216a8079d2ed8a20a93dcefc3eb6be8d914f21c7784ab525576e284a718a8`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Unhandled-Exceptions)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 61 `p2u:f9061087814e235ba41b`

- source: `src-b03f1c76bc95644c`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_18.sol`, raw sha256 `bf37b76cee6ffb3caf2463684f93f3d53956b00047890b6578b8fd63c0692a04`
- annotation: Timestamp-Dependency lines 482-486 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_18.csv#row=13)
- finding: `incorrect-equality` SWC-132 lines 485-485 in `_Yesbuzz.play_tmstmp39(uint256)` (`sha256:finding:v1:33a844edab9eff7f0b5702d7a90f8dc78964bcb5db1ac1037aa83f1b035ab27f`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 1 annotation row(s) of type Timestamp-Dependency)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 62 `p2u:fd19cc40f2b4b7350799`

- source: `src-5fe61ebea99dfc14`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_22.sol`, raw sha256 `82cf79b9605a537334be6891e502acbf48930364ceb8720bfaf190d0e63c35e7`
- annotation: Timestamp-Dependency lines 392-396 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_22.csv#row=13)
- annotation: Timestamp-Dependency lines 392-396 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_36.csv#row=13)
- finding: `incorrect-equality` SWC-132 lines 395-395 in `MindsyncPlatform.play_tmstmp39(uint256)` (`sha256:finding:v1:7cbdb4c367b2332230db826128c62f4d7ec3fa8d4473cefe1d76cc533a15dcff`)
- automatic decision: BENCHMARK_UNMATCHED (solidifi:unmatched:outside-annotated-types; lines intersect 2 annotation row(s) of type Timestamp-Dependency)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 63 `p2u:0dd725c721aa81d81bf9`

- source: `src-699bb1f4b6fc31ed`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/denial_of_service/dos_simple.sol`, raw sha256 `53dcfd96beb66caaefc66373d6cef836a0b1f0320d3e4421426cb26590fc2c0c`
- annotation: denial_of_service lines 17-17 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/44/vulnerabilities/0)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   15:         if(listAddresses.length<1500) {
   16:             // <yes> <report> DENIAL_OF_SERVICE
   17:             for(uint i=0;i<350;i++) {
   18:                 listAddresses.push(msg.sender);
   19:             }
```

### Row 64 `p2u:1675eafac44391cf72b2`

- source: `src-4f0cddc5efd7231b`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/bad_randomness/lottery.sol`, raw sha256 `597dbc64af9d2e88da7a2b6f60e38b13e326d34ea3096e7f84e236f95cc645cc`
- annotation: bad_randomness lines 42-42 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/36/vulnerabilities/1)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   40:          // Record the bet with an event
   41:          // <yes> <report> BAD_RANDOMNESS
   42:          bets.push(Bet(msg.value, block.number, won));
   43: 
   44:          // Payout if the user won, otherwise take their money
```

### Row 65 `p2u:1b1d1028196948deeb11`

- source: `src-453250c0e38b49eb`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/time_manipulation/governmental_survey.sol`, raw sha256 `290568dbb9906178725fada7e522a98d0c353753c4873ab14d8cad26a42bdbb3`
- annotation: time_manipulation lines 27-27 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/87/vulnerabilities/0)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   25:     jackpot += msg.value/2;
   26:     // <yes> <report> TIME_MANIPULATION
   27:     lastInvestmentTimestamp = block.timestamp;
   28:   }
   29: 
```

### Row 66 `p2u:1e9727d3467b74d91f29`

- source: `src-02e60d11a243e192`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x5ace17f87c7391e5792a7683069a8025b83bbd85.sol`, raw sha256 `3e382b3685081a728d6e4e0abc95c6dcf03875dd20d599d5cfe1bc633ec1fab3`
- annotation: bad_randomness lines 696-696 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/40/vulnerabilities/7)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
  694:             | ( ( uint(block.blockhash(_lastb+3)) & 0xFFFFFF ) << 72 )
  695:             | ( ( uint(block.blockhash(_lastb+4)) & 0xFFFFFF ) << 96 )
  696:             | ( ( uint(block.blockhash(_lastb+5)) & 0xFFFFFF ) << 120 )
  697:             | ( ( uint(block.blockhash(_lastb+6)) & 0xFFFFFF ) << 144 )
  698:             | ( ( uint(block.blockhash(_lastb+7)) & 0xFFFFFF ) << 168 )
```

### Row 67 `p2u:43b77c4330a7959ec621`

- source: `src-582d349adf9ffd2b`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xa11e4ed59dc94e69612f3111942626ed513cb172.sol`, raw sha256 `299c6fcc28ea3d4d0d26abdb76fe69dd8ddba33e37c54223259055308962d785`
- annotation: time_manipulation lines 35-35 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/86/vulnerabilities/0)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   33: 
   34:         // Compute some *almost random* value for selecting winner from current transaction.
   35:         var random = uint(sha3(block.timestamp)) % 2;
   36: 
   37:         // Distribution: 50% of participants will be winners.
```

### Row 68 `p2u:502f0c987ee581d74042`

- source: `src-22a2125410463641`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/denial_of_service/list_dos.sol`, raw sha256 `d0d1d9c65414feae0e9181d2a9353a5e19389fa4904e713ca43d173f1d0e0c90`
- annotation: denial_of_service lines 46-46 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/45/vulnerabilities/0)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   44:              profitFromCrash = 0;
   45:             // <yes> <report> DENIAL_OF_SERVICE
   46:              creditorAddresses = new address[](0);
   47:             // <yes> <report> DENIAL_OF_SERVICE
   48:              creditorAmounts = new uint[](0);
```

### Row 69 `p2u:5748262dc920a763111a`

- source: `src-ba40e90263f0a3aa`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/access_control/wallet_04_confused_sign.sol`, raw sha256 `5ec3d85c76b1f1a15ec1295085087f1d969742bdc2aaf9c6fb1a79bfffa8735d`
- annotation: access_control lines 30-30 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/17/vulnerabilities/0)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   28:      function withdraw(uint256 amount) public {
   29:          // <yes> <report> ACCESS_CONTROL
   30:          require(amount >= balances[msg.sender]);
   31:          msg.sender.transfer(amount);
   32:          balances[msg.sender] -= amount;
```

### Row 70 `p2u:7367bdbb156a66e34131`

- source: `src-c31d9847631be66b`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x39cfd754c85023648bf003bea2dd498c5612abfa.sol`, raw sha256 `fa71ae2afa1bd1cc64eec3111717b97731e086eb9c9a4e7ec4665d19edc3ad03`
- annotation: unchecked_low_level_calls lines 89-89 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/95/vulnerabilities/1)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   87:             if(Holders[_addr]>=_wei)
   88:             {
   89:                 _addr.call.value(_wei);
   90:                 Holders[_addr]-=_wei;
   91:             }
```

### Row 71 `p2u:777725f9d00c5d36647b`

- source: `src-02e60d11a243e192`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x5ace17f87c7391e5792a7683069a8025b83bbd85.sol`, raw sha256 `3e382b3685081a728d6e4e0abc95c6dcf03875dd20d599d5cfe1bc633ec1fab3`
- annotation: bad_randomness lines 691-691 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/40/vulnerabilities/2)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
  689: 
  690:     function calcHashes(uint32 _lastb, uint32 _delta) constant private returns (uint) {
  691:         return( ( uint(block.blockhash(_lastb  )) & 0xFFFFFF )
  692:             | ( ( uint(block.blockhash(_lastb+1)) & 0xFFFFFF ) << 24 )
  693:             | ( ( uint(block.blockhash(_lastb+2)) & 0xFFFFFF ) << 48 )
```

### Row 72 `p2u:7830ab116f1f1a991b4c`

- source: `src-7ddf915db13ca237`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/access_control/parity_wallet_bug_2.sol`, raw sha256 `3026bd9ff80d0a4b7d166c0d4d2aad07063d05a67e3df9267d9580933d1a529e`
- annotation: access_control lines 226-226 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/9/vulnerabilities/0)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
  224:   // the limit to daylimit
  225:   // <yes> <report> ACCESS_CONTROL
  226:   function initWallet(address[] _owners, uint _required, uint _daylimit) only_uninitialized {
  227:     initDaylimit(_daylimit);
  228:     initMultiowned(_owners, _required);
```

### Row 73 `p2u:88ac74f4a459c756e620`

- source: `src-0b4bd482f982c896`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/denial_of_service/dos_number.sol`, raw sha256 `3ea414a7d2826634670730c75f983ee8cefc26a6a34fdda57844c0e897d362b0`
- annotation: denial_of_service lines 19-19 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/43/vulnerabilities/0)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   17:         // <yes> <report> DENIAL_OF_SERVICE
   18:         for(uint i=0;i<numbers;i++) {
   19:             if(numElements == array.length) {
   20:                 array.length += 1;
   21:             }
```

### Row 74 `p2u:8df3d46acdea1b443a1c`

- source: `src-2d077337e6ca9792`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/access_control/unprotected0.sol`, raw sha256 `8cfc8702a1a0afe407c2ea83e0c48e97909f66af1955ee5e1321f1dc2818a045`
- annotation: access_control lines 25-25 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/14/vulnerabilities/0)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   23:      // This function should be protected
   24:      // <yes> <report> ACCESS_CONTROL
   25:      function changeOwner(address _newOwner)
   26:          public
   27:      {
```

### Row 75 `p2u:c0b51d02972f39762dcd`

- source: `src-55f086f4c42f6689`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/access_control/wallet_03_wrong_constructor.sol`, raw sha256 `6f5e18f2dbfb404c4bece60b475d17bd49d66ad3da34cffee8a47f7326ae0aa9`
- annotation: access_control lines 20-20 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/16/vulnerabilities/0)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   18:      // <yes> <report> ACCESS_CONTROL
   19:      function initWallet() public {
   20:          creator = msg.sender;
   21:      }
   22: 
```

### Row 76 `p2u:de1cf128e240a73065c4`

- source: `src-17bc74aa443af115`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/denial_of_service/auction.sol`, raw sha256 `85952d4855d88d2870b14816dddd238c13f5b70bea0950564c1563e1a80f2438`
- annotation: denial_of_service lines 23-23 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/41/vulnerabilities/0)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   21:       //E.g. if recipients fallback function is just revert()
   22:       // <yes> <report> DENIAL_OF_SERVICE
   23:       require(currentFrontrunner.send(currentBid));
   24:     }
   25: 
```

### Row 77 `p2u:ff720de00b5d1e5397a9`

- source: `src-182b862a2a1c8ba1`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xcc88937f325d1c6b97da0afdbb4ca542efa70870.sol`, raw sha256 `b621394917de184c137a119e4d9d5d9d0ef090113d182feece83eb9b3ef0c5d0`
- annotation: bad_randomness lines 90-90 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/34/vulnerabilities/1)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)

```solidity
   88: 
   89:     function chooseWinner() private {
   90:         address seed1 = contestants[uint(block.coinbase) % totalTickets].addr;
   91:         address seed2 = contestants[uint(msg.sender) % totalTickets].addr;
   92:         uint seed3 = block.difficulty;
```

### Row 78 `p2u:00fc234534ea3fbb321c`

- source: `src-7d86f4c0d605252a`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_17.sol`, raw sha256 `391fc2b4a92a4f15f102bcd37b493194ef897a8ca89451814d85c4c78ae5f6c4`
- annotation: Unhandled-Exceptions lines 175-182 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_17.csv#row=12)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 79 `p2u:1ff9182c0727e78381ce`

- source: `src-dbd0303a5457df5e`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_14.sol`, raw sha256 `a82698f33c1e156d64e4b1355a2eed883ad2d36b975080675b7337095929f0c1`
- annotation: Unhandled-Exceptions lines 110-118 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_14.csv#row=16)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 80 `p2u:2c766e95c56ab6bad451`

- source: `src-2700feebc8004166`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_8.sol`, raw sha256 `43d289deb699c91fcaa5312b8dd18f3fa46697eb752e674e8c40d2e22f24adbe`
- annotation: Timestamp-Dependency lines 96-96 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_8.csv#row=3)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 81 `p2u:3d6bea95ed98bc7b1044`

- source: `src-4a2daa0f581c56e9`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_18.sol`, raw sha256 `6da795b471816bf4814356990620bec5f64178d03fd7626e043b6ccb335b50b8`
- annotation: Unhandled-Exceptions lines 473-473 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_18.csv#row=43)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 82 `p2u:49c77e4c7f5e7199fcf4`

- source: `src-7851f8fc0902ebf9`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_13.sol`, raw sha256 `a9e9eaab018b50ebde77e5942247e7c8f3a6d2a769675e597f31ed3afa6e4c0c`
- annotation: Unhandled-Exceptions lines 74-76 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_13.csv#row=1)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 83 `p2u:5f3bdc2820c9ed0b3023`

- source: `src-4a2daa0f581c56e9`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_18.sol`, raw sha256 `6da795b471816bf4814356990620bec5f64178d03fd7626e043b6ccb335b50b8`
- annotation: Unhandled-Exceptions lines 95-99 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_18.csv#row=8)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 84 `p2u:715c27ad7c221255221e`

- source: `src-e4b66aa7fdf6a92d`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_1.sol`, raw sha256 `fe93fcde4182059398eb620dbf5492bec6417374ccedc6e8270a2ac610ef0049`
- annotation: Unhandled-Exceptions lines 104-112 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_1.csv#row=10)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 85 `p2u:792b2030e2d182f3142a`

- source: `src-9ebe5a4b33022dc5`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_33.sol`, raw sha256 `b77308946ff2f375df3bf49d6d160779a1cba70c3811f3a931498eac956beee5`
- annotation: Unhandled-Exceptions lines 47-51 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_33.csv#row=15)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 86 `p2u:79f094b5ea0623455963`

- source: `src-303bbad68b61c464`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_27.sol`, raw sha256 `84affba2f6762839f2f3f2f3675bbc389de847e34187311e3a5c845caf43e5f2`
- annotation: Timestamp-Dependency lines 54-54 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_27.csv#row=5)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 87 `p2u:ba76c095454fa617b564`

- source: `src-3efacca123cd023d`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_37.sol`, raw sha256 `3ec55d8e376fd86d1325d5c9cb903bcaccf1f64ec57423f93950f1143965535b`
- annotation: Timestamp-Dependency lines 113-113 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_37.csv#row=2)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 88 `p2u:c669578b1f52c6568d13`

- source: `src-d9e30ccad9171b2c`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_49.sol`, raw sha256 `48928f001d0849ee4c302c91554dbe047b383bd6477046a7136270a718fd1950`
- annotation: Unhandled-Exceptions lines 68-70 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_49.csv#row=1)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 89 `p2u:d4434faae5b6a079ca17`

- source: `src-171d52896618292b`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_30.sol`, raw sha256 `2e3348f37a5dd6e2c019669243538e57d0823baa616931371e4f372ca7551db0`
- annotation: Unhandled-Exceptions lines 578-582 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_30.csv#row=29)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 90 `p2u:e527c0ca977f3730a489`

- source: `src-4a2daa0f581c56e9`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_18.sol`, raw sha256 `6da795b471816bf4814356990620bec5f64178d03fd7626e043b6ccb335b50b8`
- annotation: Unhandled-Exceptions lines 282-284 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_18.csv#row=29)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 91 `p2u:f094f35a79103224ec90`

- source: `src-d227a788b83f6e50`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Unhandled-Exceptions/buggy_25.sol`, raw sha256 `46a6ba80803726f58ed778e453bb74ed2c428d801cc98ee0cc4175151ebead55`
- annotation: Unhandled-Exceptions lines 97-101 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Unhandled-Exceptions/BugLog_25.csv#row=3)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 92 `p2u:faef2dd9cb5b758021a4`

- source: `src-c96ab5d510ca2153`, path `solidifi/72ab2fc54b3f69f86692bbbd327b42659fb73612.zip!SolidiFI-benchmark-72ab2fc54b3f69f86692bbbd327b42659fb73612/buggy_contracts/Timestamp-Dependency/buggy_7.sol`, raw sha256 `2206d674c7c0b126595c535335a02ecf342fee7c3f4f1717f6cc0febee957a18`
- annotation: Timestamp-Dependency lines 232-232 (solidifi@72ab2fc54b3f69f86692bbbd327b42659fb73612:buggy_contracts/Timestamp-Dependency/BugLog_7.csv#row=1)
- automatic decision: no POSITIVE for this row (no Finding of a mapped detector on its lines)
- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the listed lines.

### Row 93 `p2u:28cb55f647b3537ec8f6`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- annotation: reentrancy lines 426-426 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/84/vulnerabilities/0), dropped lines [426]
- automatic decision: annotated line(s) [426] have no counterpart in the scanned text; not used

```solidity
  424: 
  425:         // only safe to delete since no action was taken on this channel
  426:         delete Channels[_lcID];
  427:     }
  428: 
```

### Row 94 `p2u:4a295d9342c38ac0c726`

- source: `src-b18d76eb3ce4ade2`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0xf91546835f756da0c10cfa0cda95b15577b84aa7.sol`, raw sha256 `298b64f79574616d107eb17e08a9d2aae27c07b114570490fcdfc256594def18`
- annotation: reentrancy lines 430-430 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/84/vulnerabilities/1), dropped lines [430]
- automatic decision: annotated line(s) [430] have no counterpart in the scanned text; not used

```solidity
  428: 
  429:     function joinChannel(bytes32 _lcID, uint256[2] _balances) public payable {
  430:         // require the channel is not open yet
  431:         require(Channels[_lcID].isOpen == false);
  432:         require(msg.sender == Channels[_lcID].partyAddresses[1]);
```

### Row 95 `p2u:8656ff16a063a4348353`

- source: `src-dbbc7b8606bf0798`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x94602b0e2512ddad62a935763bf1277c973b2758.sol`, raw sha256 `85a2ff34c11408c13d566f7764a68bea82e41d7a9362488d08cad370ab7e1240`
- annotation: other lines 40-40 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/51/vulnerabilities/0), dropped lines [40]
- automatic decision: annotated line(s) [40] have no counterpart in the scanned text; not used

```solidity
   38:         game.number = number;
   39:         gamesPlayed.push(game);
   40: 
   41:         if (number == secretNumber) {
   42:             // win!
```

### Row 96 `p2u:036a559f1d5c9c9f976c`

- source: `src-95b4d989bbb982d8`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/access_control/parity_wallet_bug_1.sol`, raw sha256 `ca6d797c809ab8f67d8833e1208a16d7f284307ed0418fdd29a171d0b6e7cec9`
- annotation: access_control lines 223-223 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/8/vulnerabilities/0)
- annotation: access_control lines 437-437 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/8/vulnerabilities/1)
- automatic decision: no label: source status compile_blocked (unknown, never a negative)

```solidity
  221:   // the limit to daylimit
  222:   // <yes> <report> ACCESS_CONTROL
  223:   function initWallet(address[] _owners, uint _required, uint _daylimit) {
  224:     initDaylimit(_daylimit);
  225:     initMultiowned(_owners, _required);
...
  435:     else if (msg.data.length > 0)
  436:      // <yes> <report> ACCESS_CONTROL
  437:       _walletLibrary.delegatecall(msg.data); //it should have whitelisted specific methods that the user is allowed to call
  438:   }
  439: 
```

### Row 97 `p2u:9538f325a7fcbe5db909`

- source: `src-24448eb764dfa1fd`, path `smartbugs-wild/91ec17573d3e0f42cc7d4a6d2883b941901c26e5.zip!smartbugs-wild-91ec17573d3e0f42cc7d4a6d2883b941901c26e5/contracts/0x89c1b3807d4c67df034fffb62f3509561218d30b.sol`, raw sha256 `c1598e195a9871faa04e37ea60734dcd6b709d6ff3323b391c426130ce8295b4`
- annotation: unchecked_low_level_calls lines 155-155 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/114/vulnerabilities/0)
- annotation: unchecked_low_level_calls lines 167-167 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/114/vulnerabilities/1)
- annotation: unchecked_low_level_calls lines 171-171 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/114/vulnerabilities/2)
- annotation: unchecked_low_level_calls lines 182-182 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/114/vulnerabilities/3)
- automatic decision: no label: source status scan_failed (unknown, never a negative)

```solidity
  153:             // fee goes to the SGX account and set the request as having
  154:             // been responded to.
  155:             SGX_ADDRESS.send(CANCELLATION_FEE);
  156:             requests[requestId].fee = DELIVERED_FEE_FLAG;
  157:             unrespondedCnt--;
...
  165:             // Either no error occurs, or the requester sent an invalid query.
  166:             // Send the fee to the SGX account for its delivering.
  167:             SGX_ADDRESS.send(fee);
  168:         } else {
  169:             // Error in TC, refund the requester.
  170:             externalCallFlag = true;
  171:             requests[requestId].requester.call.gas(2300).value(fee)();
  172:             externalCallFlag = false;
  173:         }
...
  180: 
  181:         externalCallFlag = true;
  182:         requests[requestId].callbackAddr.call.gas(callbackGas)(requests[requestId].callbackFID, requestId, error, respData); // call the callback function in th
  183:         externalCallFlag = false;
  184:     }
```

### Row 98 `p2u:b585e8f6301bd4fe7827`

- source: `src-f20cdcbe385f4ad7`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/reentrancy/reentrancy_cross_function.sol`, raw sha256 `438fda72fcc67ddfe7d949357720537dd07915f90c147db44428d876f5d5f692`
- annotation: reentrancy lines 24-24 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/79/vulnerabilities/0)
- automatic decision: no label: source status scan_failed (unknown, never a negative)

```solidity
   22:         uint amountToWithdraw = userBalances[msg.sender];
   23:         // <yes> <report> REENTRANCY
   24:         (bool success, ) = msg.sender.call.value(amountToWithdraw)(""); // At this point, the caller's code is executed, and can call transfer()
   25:         require(success);
   26:         userBalances[msg.sender] = 0;
```

### Row 99 `p2u:c2bafc4617bb33be3d52`

- source: `src-18af336f2a18e5ea`, path `smartbugs-curated/230e649123477eff332742a59a1c7cc6dc286cab.zip!smartbugs-curated-230e649123477eff332742a59a1c7cc6dc286cab/dataset/reentrancy/reentrancy_bonus.sol`, raw sha256 `32a61297b7da193126a3ffb5863305bc69433ee62fd3ee8c391df57c77fad3d0`
- annotation: reentrancy lines 28-28 (smartbugs-curated@230e649123477eff332742a59a1c7cc6dc286cab:vulnerabilities.json#/78/vulnerabilities/0)
- automatic decision: no label: source status scan_failed (unknown, never a negative)

```solidity
   26:         rewardsForA[recipient] += 100;
   27:         // <yes> <report> REENTRANCY
   28:         withdrawReward(recipient); // At this point, the caller will be able to execute getFirstWithdrawalBonus again.
   29:         claimedBonus[recipient] = true;
   30:     }
```

