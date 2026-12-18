# P2.2 adjudication + negative universe, P2.3 pilot table: handoff (branch `blockchain/p2-labels`)

Owner: Member 1. From `main` at `9384815`. Inputs stay outside the repository (read only): the benchmark label
inputs under `C:/MajorProject/corpus` (annotated SolidiFI / Curated archives, `index.jsonl`, `scan/results.jsonl`,
`scan-bench/results.jsonl`), the P4.1c pilot `C:/MajorProject/AMASCA/artifacts/p4c-pilot-20261210/pilot/` and the
P4.2 `C:/MajorProject/corpus/scan/progress.log`.

## Files
- `data/p2_adjudication.py` (new): re-applies the P4.3b matcher (`data/p4_bench_labels.match_finding`,
  `line_map`), sorts units into strata derived from the matcher's branches, draws a seeded stratified sample and
  writes the sheet.
- `docs/member1/p2-adjudication-sheet.md`, `docs/member1/p2-adjudication-sample.csv`,
  `docs/member1/p2-adjudication-sample.jsonl` (generated, 99 rows, all UNREVIEWED, reviewer columns empty).
- `docs/negative-universe.md` (new): the unit, what can and what never can be a negative, metric rule.
- `data/p2_pilot_table.py` (new) and `docs/member1/p2-pilot-table.md` (generated): the pilot table, exclusions,
  status by solc major and the scale decision.
- `tests/data/test_p2_adjudication.py` (15 tests), `tests/data/test_p2_pilot_table.py` (7 tests).

## P2.2 adjudication sample
Command: `python -m data.p2_adjudication` (about 45 s; reruns are byte-identical, checked with md5).

Strata (exclusive; the matcher has no line tolerance, so "outside" means no line intersection):
`F_POS_MULTI_ANNOTATION` (POSITIVE over two or more distinct annotated locations), `F_UNMATCHED_SAME_TYPE`
(detector maps to an annotated type, no line intersection), `F_UNMATCHED_OVERLAP_OTHER` (line intersection, detector
of a type not annotated on the source), `A_MULTI_FINDING` (two or more POSITIVE findings on one location),
`A_NO_MATCH` (location of a type with Slither detectors, no POSITIVE), `A_LINES_DROPPED` (Curated lines the
difflib line map could not carry over), `S_NOT_SCANNED` (annotated source not scanned).

Sample size: per (stratum, benchmark) cell min(n, 15), seed 20261218. With 0 disagreements in 15 rows the exact
one-sided 95 % upper bound on a cell's disagreement rate is 18.1 %; 15 keeps the sheet to about 100 rows.

| stratum | Curated units / sampled | SolidiFI units / sampled |
|---|---|---|
| F_POS_MULTI_ANNOTATION | 1 / 1 | 1 / 1 |
| F_UNMATCHED_SAME_TYPE | 28 / 15 | 68 / 15 |
| F_UNMATCHED_OVERLAP_OTHER | 301 / 15 | 29,545 / 15 |
| A_MULTI_FINDING | 0 / 0 | 0 / 0 |
| A_NO_MATCH | 67 / 15 | 691 / 15 |
| A_LINES_DROPPED | 3 / 3 | 0 / 0 |
| S_NOT_SCANNED | 4 / 4 (3 scan_failed, 1 compile_blocked) | 0 / 0 |
| **total** | 404 / 53 | 30,305 / 46 |

Counted, not sampled: POSITIVE on one location 107 Curated / 5,662 SolidiFI (+164 SolidiFI where two identical
annotated files repeat the location), unmatched outside types without overlap 1,529 / 5,631, locations with no
Slither detector 35 / 2,594, findings without a line span 138 / 343, repeated SolidiFI annotation rows 256.
Reconciles with `scan-bench/labels/summary.json`: POSITIVE 108 Curated (107 + 1) and 5,827 SolidiFI
(5,662 + 164 + 1); BENCHMARK_UNMATCHED in-type 28 / 68, outside 1,830 (301 + 1,529) / 35,176 (29,545 + 5,631);
no line span 138 / 343.

Findings while building it:
- "Several findings per annotation" (`A_MULTI_FINDING`) occurs 0 times in the real data. The first draft showed
  165 SolidiFI multi-annotation positives; 164 of them are one location annotated twice because two SolidiFI files
  with the same normalised text map to one source (e.g. `tx.origin/BugLog_22.csv` and `BugLog_36.csv`). Those are now
  one location (refs kept), leaving 1 real multi-location case per benchmark.
- `F_UNMATCHED_OVERLAP_OTHER` is large for SolidiFI (29,545 of 35,176 outside-type findings): Slither's other
  detectors (naming, solc version, low-level style) fire on the injected snippet lines.
- SolidiFI rows carry path, sha256 and line numbers only (licence, backlog B4-6); Curated rows carry a short
  snippet of the scanned text.

Negative universe (`docs/negative-universe.md`): a unit is (scanned source, category annotated on that source,
finding line span); it becomes a negative only after a reviewer marks a negative-eligible row (strata
`F_UNMATCHED_SAME_TYPE`, `F_POS_MULTI_ANNOTATION`) `NOT_A_VIOLATION_IN_SCOPE`. Unmatched, outside-type,
timeout / failed / blocked, no-span, unlabeled and unreviewed rows never count. The universe is empty today; FPR is
not reported until the sheet is reviewed, and even then only reviewed-subset precision is supported (true negatives
are not enumerated).

## P2.3 pilot table
Command: `python -m data.p2_pilot_table` (exit 0 only when the counts reconcile).

Pilot `p4c-pilot-20261210`, 2,000 sources (37 dataset x solc-major strata, seed 20261209), 16 workers:
- Terminal status: scanned 1,896, compiler_failed 73, blocked_dependencies_or_constraints 30, scan_failed 1.
  **Reconciliation OK**: 2,000 = 2,000, 0 duplicates, 0 missing, 0 extra. Recomputed counts and p95 times agree
  with the pilot's `report-after.json`.
- Yield: compiled 94.85 %, scanned 94.80 % of selected (99.95 % of compiled).
- Warning density: 43.32 Slither results per scanned source (median 32), 42.52 per kLOC (1,931.7 kLOC).
- Time per source: compile p50 0.484 s / p95 1.032 s; scan p50 6.734 s / p95 8.875 s; total p50 7.234 s /
  p95 9.640 s; wall 1,163.4 s.
- Peak memory: **not recorded** (no memory field in the pilot outputs).
- Exclusions: compiler errors 73; no pragma 17; unresolvable pragma constraint 13; Slither crash 1.

Scale decision (budget written down in this task, after the run: one machine, at most 16 workers, 100,000 sources
within 24 h of active scanning, all with a terminal status): pilot projection 16.2 h; P4.2 actual 21.0 h active
over 7 sessions (23.0 h first to last log line), 1.30 x the projection; 100,000 / 100,000 terminal (END written);
compiled 95.14 % and scanned 94.88 % vs pilot 94.85 % / 94.80 %. The scale fits the budget. Scale-out past
100,000 should use the measured full-run rate (4,770 sources per active hour). Per-process peak memory was not
recorded in P4.2 either; the progress log only has system RAM % (max 87 %).

## PR #33 (Member 2)
`gh pr view 33`: "Reconcile Member 2 verifier, static pilot and pipeline evidence", state **MERGED**
(2026-12-11T05:09:36Z, merge commit a5cf783). No keep/close decision is needed; it is already in main.
Its 17-origin static follow-up (16 scanned, 471 findings) and 100-build-unit reconciliation stay
Member 2's evidence. This table uses the 2,000-source P4.1c pilot, which has the frozen selection and per-source
timings that table needs.

## Tests (real output)
- `python -m unittest tests.data.test_p2_adjudication tests.data.test_p2_pilot_table` -> `Ran 22 tests`, `OK`.
- `python -m unittest discover -s tests/data -v` -> `Ran 212 tests in 33.028s`, `OK (skipped=1)`. The skip is
  `test_smartbugs_findings.SmartBugsIdentityTests` (local SmartBugs pilot data absent in the worktree).

## Limitations
- The pilot unit is one indexed single-file source, not a multi-file project; the guide's "100-project pilot" is
  covered by the 2,000-source pilot over 37 strata.
- The 24 h budget was declared after the P4.2 run; before it only the 16.2 h projection was recorded.
- Active time includes restarts and in-flight sources re-run after the aborts / pool rebuild; one session
  (05:05:27 -> 08:29:02) has no end line, its end is the last log line before the next START.
- Sample cells with fewer than 15 units are taken whole; strata weights must be applied if per-cell results are
  ever combined.
- The sheet depends on the local corpus and scan results; rerunning after a rescan changes it.

## Next
Review the 99 rows (fill `reviewer_decision` in the CSV or sheet, set `review_status`), then compute
reviewed-subset precision per (benchmark, category) under `docs/negative-universe.md`. Add a per-process peak
memory field to the scanner before any further scale-out.

## Unresolved
None.
