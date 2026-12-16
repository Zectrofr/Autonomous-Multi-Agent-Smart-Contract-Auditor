# P4.2 corpus scan: handoff (branch `blockchain/p4-scan`)

From `main` at `800899e` (P4.1c merged). Code only; results stay outside the repository (`C:/MajorProject/corpus/scan/`).

## What
`data/p4_scan.py` compiles and scans the scan set (`data/splits/p4-scan-set.json.gz`, 100,000 sources):
- **Workers:** 16; the number in use drops by 2, down to a minimum of 4, when RAM goes above 85%.
- **Chunks:** 1,000 sources.
- **Per-source budget:** 180 s for compile and scan together.
- **Per source:**
  1. Read from the corpus and check against the normalised sha256.
  2. Build copy with the recorded preprocessing, plus a line map back to the original text.
  3. Compile with up to 3 pinned native solc versions. The EVM profile follows the major of the compiler tried.
  4. Run Slither 0.11.6 with that compiler.
  5. Store the raw Slither JSON gzipped under `scan/raw/`.
  6. Turn the detector results into Finding records (schema `0.1.0-proposal`, ids from `auditor.finding_records.identity`), with lines mapped back to the original text.
- **Results:** one line per source in `results.jsonl`, appended and flushed after every source.
  - Statuses: scanned, compile_failed, compile_blocked, compile_timeout, scan_failed, scan_timeout, source_mismatch, error, worker_crash.
  - Every status except scanned is an unknown, never a negative.
  - Slither results are unverified scanner observations, not labels.
- **Progress:** one line in `progress.log` after every chunk: done / total, compiled %, findings so far, workers, RAM, rate, ETA, statuses.
- **Resume:** on start, sources already in `results.jsonl` are skipped, and a half-written last line is cut first.
- **Extending past 100,000:** pass more scan-set files with `--scan-set` (the default file first, then the new ones). Their new ids join the work list under the same resume rule.

## Robustness (added after the 02:57 abort)
- **Self-healing pool:** when a worker process dies (BrokenProcessPool), results already returned are kept, the pool is rebuilt and the chunk continues. The sources that were in flight are re-run one at a time in a single-worker pool, so the culprit is identifiable. A source whose worker dies twice there is recorded as `worker_crash` (an unknown, never a negative) and skipped. Each rebuild and each isolated death is logged in `progress.log` (`POOL REBUILD n`, `ISOLATED worker died on <id> (crash k/2)`). After 200 rebuilds in one run the run exits non-zero.
- **Priority and Ctrl+C:** every worker runs at BelowNormal priority and ignores console Ctrl+C (`SetConsoleCtrlHandler(NULL, TRUE)` plus SIGINT ignored). solc and Slither inherit both. The supervisor also ignores Ctrl+C, and the run inherits that. Use the STOP file to stop.
- **Supervisor:** `start` now launches `python -m data.p4_scan supervise ...`, which runs `run` and starts it again after a non-zero exit (ABORT, Ctrl+C exit, crash), at most 20 times, with a 15 s delay. Each restart is logged (`SUPERVISOR RESTART k/20 after exit code X`), and the last one as `SUPERVISOR GIVE UP`. A clean END or STOPPED (exit 0) is not restarted, and neither is an exit after a STOP request. `status` also shows `supervisor.pid`.
- **Run end line:** `END` / `STOPPED` / `EXIT after an error`, plus the number of pool rebuilds.

### The 02:57 abort (what is known)
- `progress.log`: 02:53:58 done 7000/100000, RAM 60%; 02:57:53 `ABORT worker process died`. Restart at 04:35:39 aborted again at 04:35:48 (before any source finished); the 04:35:55 start ran normally.
- The sources in flight at 02:57 (scan-set positions 7450..7465) were all scanned normally (about 7 s each) by the 04:35:55 run, so no single source kills a worker deterministically.
- `runner.log`: the BrokenProcessPool traceback, then `OSError: handle is closed` from queue feeder threads (noise from the broken pool), and a literal `^C` before each following `run start`. cmd.exe prints `^C` when its child exits with STATUS_CONTROL_C_EXIT, and neither aborted run wrote its END line from the `finally` block. So the runner itself was ended by a console Ctrl+C (SIGINT) while it shut the pool down, and the workers most likely died from the same event.
- The runner, its 16 workers and every solc child share one hidden console (WmiPrvSE -> cmd -> venv python launcher -> runner -> workers). Slither children had their own process group; solc did not.
- No sender was found in the pipeline:
  - no `os.kill`, `GenerateConsoleCtrlEvent`, `CTRL_C_EVENT` or `send_signal` in the repository code, slither, crytic-compile or solc_select;
  - the `os.kill(pid, 0)` in filelock is the non-Windows branch;
  - timeouts use `taskkill /F`, which sends no console event.
- Windows logs (checked by the coordinator): Application has only Security-SPP 16394 "Offline downlevel migration succeeded" at 02:57:52 (1 s before the ABORT) and SPP 16384 at 02:58:23. System has nothing outside ESENT in 02:55-03:00 and 04:34-04:37. Defender Operational has no events since 01:50. There are no Resource-Exhaustion-Detector events and no WER / Application Error entries for python, solc or slither.
- **Cause: not determined.** The evidence points to a console Ctrl+C event from outside the pipeline. Its source is unknown. The SPP timing is a coincidence in time only and is not shown to be related. The changes above make the run survive both such an event and a genuine worker crash.

- **Priority fix (after the restart at 04:52):** the first version called `SetPriorityClass(GetCurrentProcess())` through untyped ctypes. The pseudo-handle was cut to 32 bits, the call failed with error 6 (invalid handle), and the workers stayed at Normal. The call is now typed, and the new test checks the priority.

## Commands (PowerShell, from `C:\MajorProject\AMASCA`)
```powershell
.venv\Scripts\python.exe -m data.p4_scan start --workers 16     # detached supervisor (Win32_Process.Create via cmd /c), survives the terminal
.venv\Scripts\python.exe -m data.p4_scan status                 # running or not + last 5 progress lines
.venv\Scripts\python.exe -m data.p4_scan stop                   # STOP file: no new sources, in-flight ones finish (<= 180 s)
Get-Content C:\MajorProject\corpus\scan\progress.log -Tail 5
```
After a reboot, run the same `start` command; it resumes. Do not `git pull` in this checkout while a scan runs: rebuilt pools and supervisor restarts re-import the code from disk.

## Tests (real output)
- `tests/data/test_p4_scan.py` (4 tests), using a stand-in worker:
  - stop midway, then restart: 50 unique results, no duplicates;
  - a half-written last line is cut and redone;
  - an extra scan-set file extends the work list;
  - the STOP request works, and a new run clears an old STOP file.
- Added tests (9 in the file now, after the priority fix below):
  - a stand-in worker that kills its own process (`os._exit`) on one id: the pool is rebuilt, the other 49 sources get results, the id ends as `worker_crash` after 2 isolated deaths, there are no duplicates, and a resume redoes nothing;
  - a pool worker started with the worker initializer runs at BelowNormal priority (Windows);
  - supervisor: exit code 3 with limit 3 gives 4 launches, `RESTART 1/3..3/3` and `GIVE UP`; exit 0 is not restarted; a STOP request is not restarted.
- tests/data: Ran 141, OK (skipped=1).
- Real 50-source resume test (`--limit 50`, 8 workers):
  - stopped after 33 results; the 7 sources still in progress finished, so the stop was clean at 40/50;
  - restart did 10 more, giving 50 lines and 50 unique ids, the same set as the first 50 scan-set rows;
  - all 1,651 Finding records pass `validate_proposal`;
  - re-run after the EVM-profile change: 49 scanned, 1 blocked (no pragma).
- Detached test: 20 of 20 done, END line written.
- Full run started 2026-12-10 01:54:47 IST. First progress line (02:03:30): 1,000 / 100,000 done, 94.4% compiled, 943 scanned, 39,790 findings, rate 6,937/h, **ETA 14h16m**.

## Limitations
- The cause of the 02:57 / 04:35:48 console Ctrl+C is not determined (see above).
- Isolation runs the in-flight sources one at a time, so after a worker death up to about 16 sources run serially (normally about 7 s each, at most 180 s each).
- On timeout, Slither's whole process tree is killed with `taskkill /T`.
- Storage from the 50-source test: about 100 KB of raw gzip and 18 KB of results per source, so about 10 GB and 1.8 GB for 100,000.
- Pragma-less sources are blocked (no default compiler is assumed).

## Next
When the run ends: funnel counts (compiled / scanned / findings per split and per solc major) from `results.jsonl`, then a findings file for P4.2 labels and C1.

## P4.2c: scheduled task and pool-rebuild hardening (2026-12-10)

### 08:29 stop: what was found
- progress.log: `08:29:02 POOL REBUILD 1: a worker process died; 16 in-flight sources retried one at a time`, then nothing until a manual START at 08:47:12. results.jsonl stopped at 29,642 lines. No END / EXIT line, no SUPERVISOR line.
- runner.log after the rebuild holds only `OSError: handle is closed` feeder-thread tracebacks (30), no traceback of the runner itself, no `^C`. Runner and supervisor were both gone.
- No command in the working session ran taskkill / Stop-Process on python or sent a console Ctrl+C (checked the session's task logs). The event logs for 08:27-08:32 show only a .NET runtime profiler message for a process (pid 129220, probably a PowerShell) starting at 08:28:34; System, Task Scheduler and PowerShell logs show nothing. What ended the supervisor is not determined.
- Found while testing: the self-healing test failed on unchanged main 3 out of 3 times (`PermissionError: [WinError 5]`, `EOFError`, `OSError: handle is closed` raised by `pool.submit` / worker spawn while a pool is breaking). Those errors were not `BrokenProcessPool`, so they escaped the rebuild path and ended the runner. This explains a runner exit after a rebuild; it does not explain the supervisor disappearing.

### Changes (`data/p4_scan.py`)
- Pool errors during submit / spawn / rebuild (`OSError`, `EOFError`, `RuntimeError`, `BrokenProcessPool`) are all handled as a broken pool. The old pool is shut down fully before the new one starts. In isolation, a worker that fails to start is retried (3 tries) and never recorded as a result of that source; after 3 failures the run exits non-zero and is restarted.
- Self-healing test after the change: 5 out of 5 OK.
- `run` writes `DONE` when the whole scan set is recorded, so nothing restarts a finished scan.
- `stop` writes `STOP` and also `HOLD`: the scheduled task does not relaunch while `HOLD` exists. `start` and `schedule` clear `HOLD`.
- New commands: `schedule` (register and start the scheduled task), `task-run` (the task's action), `unschedule` (remove the task). `status` also prints the task state.

### Scheduled task
- Name `AMASCA-P4-Scan`, current user, logon type S4U (runs whether or not a terminal or session is open; falls back to Interactive if S4U is refused, reported by `schedule`).
- Action: `cmd /c python -m data.p4_scan task-run --workers 16 >> runner.log 2>&1 < NUL`, working directory the main checkout.
- Triggers: every 5 minutes (new instance ignored while one runs) and at logon. Settings: restart on failure every 1 minute up to 99 times, no time limit, runs on battery, task priority 7. Workers set themselves to BelowNormal.
- `task-run` exits at once when `HOLD` or `DONE` exists or a supervisor / runner python process is alive; otherwise it starts the supervisor, which resumes the run.

```powershell
.venv\Scripts\python.exe -m data.p4_scan schedule --workers 16   # register + start (clears HOLD)
.venv\Scripts\python.exe -m data.p4_scan status                  # runner, supervisor, task state, last progress lines
.venv\Scripts\python.exe -m data.p4_scan stop                    # clean stop; HOLD keeps the task from relaunching
.venv\Scripts\python.exe -m data.p4_scan unschedule              # remove the task
Get-ScheduledTask AMASCA-P4-Scan | Get-ScheduledTaskInfo
```
Never stop the scan by killing python processes by name; use `stop`.

### Tests (real output)
- `tests.data.test_p4_scan`: Ran 15 tests, OK (6 new: task-run launch / HOLD / DONE / live supervisor / stale pid / stop writes HOLD, plus the DONE marker).
- `tests/data`: Ran 169 tests, OK (skipped=1).

## P4.2a funnel (2026-12-11, branch `blockchain/p42a-funnel`)

Built by `data/p4_funnel.py` from `<corpus>/index.jsonl`, `data/splits/p4-scan-set.json.gz` and the finished
`<corpus>/scan/results.jsonl` (DONE 2026-12-11 00:52). Split and solc major come from the corpus index, joined by
`source_id` (current P4.3b split: scan set train 69,823 / validation 15,045 / test 15,132); the stale `split`
field in results.jsonl is not used. Solc major is the pragma major (else compiler_version), `unknown` when neither
exists.

- **inventory**: unique normalised sources in the corpus index (776,201).
- **scan set**: the 100,000 scan-set sources; all 100,000 have exactly one result (0 missing, 0 duplicates).
- **compiled**: compile succeeded (status scanned, scan_failed or scan_timeout).
- **scanned**: Slither finished (status scanned).
- **findings**: Finding records from scanned sources. These are unverified scanner observations, not labels.
- Status totals: scanned 94,875; compile_failed 3,476; compile_blocked 1,388; scan_failed 260; scan_timeout 1.
  Every non-scanned status is an unknown, never a negative.

| split | inventory | scan set | compiled | scanned | sources with findings | findings | compiled / scan set | scanned / scan set | findings / scanned |
|---|---|---|---|---|---|---|---|---|---|
| test | 116,741 | 15,132 | 14,361 | 14,319 | 14,319 | 603,479 | 94.9 % | 94.6 % | 42.1 |
| train | 542,630 | 69,823 | 66,460 | 66,278 | 66,278 | 2,833,699 | 95.2 % | 94.9 % | 42.8 |
| validation | 116,830 | 15,045 | 14,315 | 14,278 | 14,278 | 617,376 | 95.1 % | 94.9 % | 43.2 |
| **total** | 776,201 | 100,000 | 95,136 | 94,875 | 94,875 | 4,054,554 | 95.1 % | 94.9 % | 42.7 |

| solc major | inventory | scan set | compiled | scanned | sources with findings | findings | compiled / scan set | scanned / scan set | findings / scanned |
|---|---|---|---|---|---|---|---|---|---|
| 0.1 | 57 | 5 | 5 | 5 | 5 | 210 | 100.0 % | 100.0 % | 42.0 |
| 0.3 | 5 | 1 | 0 | 0 | 0 | 0 | 0.0 % | 0.0 % | n/a |
| 0.4 | 63,612 | 13,383 | 12,948 | 12,923 | 12,923 | 546,703 | 96.7 % | 96.6 % | 42.3 |
| 0.5 | 44,684 | 5,254 | 4,828 | 4,813 | 4,813 | 208,739 | 91.9 % | 91.6 % | 43.4 |
| 0.6 | 103,582 | 12,419 | 11,857 | 11,818 | 11,818 | 609,821 | 95.5 % | 95.2 % | 51.6 |
| 0.7 | 37,953 | 5,067 | 4,917 | 4,907 | 4,907 | 222,283 | 97.0 % | 96.8 % | 45.3 |
| 0.8 | 522,459 | 63,046 | 60,580 | 60,408 | 60,408 | 2,466,784 | 96.1 % | 95.8 % | 40.8 |
| 0.9 | 10 | 1 | 1 | 1 | 1 | 14 | 100.0 % | 100.0 % | 14.0 |
| 6.0 | 10 | 5 | 0 | 0 | 0 | 0 | 0.0 % | 0.0 % | n/a |
| unknown | 3,825 | 819 | 0 | 0 | 0 | 0 | 0.0 % | 0.0 % | n/a |
| **total** | 776,201 | 100,000 | 95,136 | 94,875 | 94,875 | 4,054,554 | 95.1 % | 94.9 % | 42.7 |
Notes:
- Every scanned source has at least one finding (Slither always reports informational detectors such as
  `solc-version`), so "sources with findings" equals "scanned" and says nothing about vulnerabilities.
- The 0.3 (1), 6.0 (5) and unknown (819) rows compiled 0: no supported compiler for that pragma, or no pragma
  (compile_blocked; no default compiler is assumed).
- Among the large majors, 0.5 has the lowest compile rate (91.9 %).

Command and test (real output):
```
.venv\Scripts\python.exe -B -m data.p4_funnel --corpus C:/MajorProject/corpus --out artifacts/p42a-funnel
{"total": {"inventory": 776201, "scan_set": 100000, "compiled": 95136, "scanned": 94875, "sources_with_findings": 94875, "findings": 4054554}, "statuses": {"compile_blocked": 1388, "compile_failed": 3476, "scan_failed": 260, "scan_timeout": 1, "scanned": 94875}, "scan_set_without_result": 0}
.venv\Scripts\python.exe -B -m unittest tests.data.test_p4_funnel   ->  Ran 3 tests, OK
```
Next: a findings file for P4.2 labels and C1 (train-split verifier labels, P5.1+).

## Second scanner: bounded Mythril adapter (2026-12-16, branch `blockchain/mythril`)
The P2.1 Mythril adapter (`auditor/mythril_scan.py`) has its own handoff: [mythril-handoff.md](mythril-handoff.md). The P4.2 corpus was **not** re-scanned with Mythril; every count in this file is Slither only.
