# P2.3 pilot table (P4.1c pilot, 2,000 sources)

Written by `data/p2_pilot_table.py` from the recorded pilot outputs only (nothing re-run, nothing estimated).

Command: `python -m data.p2_pilot_table`

Pilot: run `p4c-pilot-20261210`, frozen selection of 2,000 single-file sources (seed 20261209, 37 dataset x solc-major strata), compile + Slither 0.11.6 scan, 16 workers, run once. One project = one indexed source.

## Pilot table

| measure | value |
|---|---|
| selected sources | 2,000 |
| terminal status `scanned` | 1,896 (94.80 %) |
| terminal status `compiler_failed` | 73 (3.65 %) |
| terminal status `blocked_dependencies_or_constraints` | 30 (1.50 %) |
| terminal status `scan_failed` | 1 (0.05 %) |
| **reconciliation** (status counts sum to selected; one result per selected id) | **OK**: 2,000 = 2,000; duplicates 0, missing 0, extra 0 |
| compile yield (compiled / selected) | 1,897 / 2,000 = 94.85 % |
| scan yield (scanned / selected) | 1,896 / 2,000 = 94.80 % |
| scan yield (scanned / compiled) | 1,896 / 1,897 = 99.95 % |
| warning density: Slither results per scanned source | mean 43.32, median 32.0 (82,128 in total) |
| warning density: Slither results per kLOC (scanned sources, line_count recorded for 1,896) | 42.52 (1,931.7 kLOC) |
| compile time per source (all selected), n = 2,000 | p50 0.484 s, p95 1.032 s |
| scan time per compiled source, n = 1,897 | p50 6.734 s, p95 8.875 s |
| compile + scan per source, n = 2,000 | p50 7.234 s, p95 9.640 s |
| wall time (pilot report) | compile 319.7 s + scan 843.7 s = 1,163.4 s |
| peak memory | not recorded |

Slither results are unverified scanner observations, not labels. Every terminal status other than `scanned` is an unknown, never a negative.

Cross-check against the pilot's own report: all recomputed counts and p95 times agree.

## Exclusions (sources without a scan result)

| reason | sources |
|---|---|
| compiler_failed: Compiler exited unsuccessfully, reported errors, or emitted no contract artifacts | 73 |
| blocked_dependencies_or_constraints: No supported Solidity pragma; no default compiler is assumed | 17 |
| blocked_dependencies_or_constraints: Unsupported compiler constraint (pragma not resolvable to a pinned solc) | 13 |
| scan: slither produced no JSON (TypeError: unhashable type: 'list') | 1 |
| **total** | 104 |

## Terminal status by solc major (pragma)

| solc major | scanned | compiler_failed | blocked_dependencies_or_constraints | scan_failed | total |
|---|---|---|---|---|---|
| 0.4 | 249 | 9 | 4 | 0 | 262 |
| 0.5 | 98 | 6 | 0 | 0 | 104 |
| 0.6 | 241 | 12 | 0 | 0 | 253 |
| 0.7 | 97 | 3 | 0 | 0 | 100 |
| 0.8 | 1,211 | 43 | 10 | 1 | 1,265 |
| unknown | 0 | 0 | 16 | 0 | 16 |

## Scale decision (measured pilot rates vs the recorded P4.2 scan)

Declared budget: one machine (the pilot machine), at most 16 workers (the runner lowers the count under RAM pressure; worker counts seen in the log: 4, 6, 8, 12, 15, 16), the 100,000-source scan set finished within 24 h of active scanning, every source with a terminal status. This budget is written down here, after the run; before the run only the pilot projection was recorded (docs/member1/p4-corpus-handoff.md).

| measure | pilot (measured) | projection for P4.2 | P4.2 actual (progress.log) |
|---|---|---|---|
| sources | 2,000 | 100,000 | 100,000 |
| wall time | 1,163.4 s | 16.2 h (pilot wall per source x 100,000) | 21.0 h active in 7 sessions (23.0 h first to last log line) |
| compiled / selected | 94.85 % | same rate | 95.14 % |
| scanned / selected | 94.80 % | same rate | 94.88 % |
| terminal status recorded | 2,000 / 2,000 | all | 100,000 / 100,000 (END line written) |
| peak memory | not recorded | - | per-process peak not recorded; max system RAM in progress lines 87 % |

P4.2 final statuses: compile_blocked 1,388, compile_failed 3,476, scan_failed 260, scan_timeout 1, scanned 94,875.

Sessions (start -> end, kind, hours): 12-10 01:54:51 -> 12-10 02:57:53 ABORT 1.05; 12-10 04:35:39 -> 12-10 04:35:48 ABORT 0.00; 12-10 04:35:55 -> 12-10 04:52:27 STOPPED 0.28; 12-10 04:52:48 -> 12-10 05:05:12 STOPPED 0.21; 12-10 05:05:27 -> 12-10 08:29:02 no end line 3.39; 12-10 08:47:12 -> 12-10 09:04:12 STOPPED 0.28; 12-10 09:07:17 -> 12-11 00:52:27 END 15.75

**Decision:** the projected scale fits the declared budget. The pilot's compile / scan yield matched the full run within 0.08 percentage points (scanned / selected). The pilot wall-time projection was 16.2 h and the run needed 21.0 h active, i.e. 1.30 x the projection (restarts after aborts, the pool rebuild and in-flight sources re-run are inside the active time). Supported scope stays: single-file sources with a pragma resolvable to a pinned solc; sources without a pragma or with an unresolvable constraint stay compile_blocked (unknown), not excluded silently. Further scale-out (past 100,000) should budget with the measured full-run rate (4,770 sources / active hour), not the pilot rate.
