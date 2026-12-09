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
  - Statuses: scanned, compile_failed, compile_blocked, compile_timeout, scan_failed, scan_timeout, source_mismatch, error.
  - Every status except scanned is an unknown, never a negative.
  - Slither results are unverified scanner observations, not labels.
- **Progress:** one line in `progress.log` after every chunk: done / total, compiled %, findings so far, workers, RAM, rate, ETA, statuses.
- **Resume:** on start, sources already in `results.jsonl` are skipped, and a half-written last line is cut first.
- **Extending past 100,000:** pass more scan-set files with `--scan-set` (the default file first, then the new ones). Their new ids join the work list under the same resume rule.

## Commands (PowerShell, from `C:\MajorProject\AMASCA`)
```powershell
.venv\Scripts\python.exe -m data.p4_scan start --workers 16     # detached (Win32_Process.Create via cmd /c), survives the terminal
.venv\Scripts\python.exe -m data.p4_scan status                 # running or not + last 5 progress lines
.venv\Scripts\python.exe -m data.p4_scan stop                   # STOP file: no new sources, in-flight ones finish (<= 180 s)
Get-Content C:\MajorProject\corpus\scan\progress.log -Tail 5
```
After a reboot, run the same `start` command; it resumes.

## Tests (real output)
- `tests/data/test_p4_scan.py` (4 tests), using a stand-in worker:
  - stop midway, then restart: 50 unique results, no duplicates;
  - a half-written last line is cut and redone;
  - an extra scan-set file extends the work list;
  - the STOP request works, and a new run clears an old STOP file.
- tests/data: Ran 137, OK (skipped=1).
- Real 50-source resume test (`--limit 50`, 8 workers):
  - stopped after 33 results; the 7 sources still in progress finished, so the stop was clean at 40/50;
  - restart did 10 more, giving 50 lines and 50 unique ids, the same set as the first 50 scan-set rows;
  - all 1,651 Finding records pass `validate_proposal`;
  - re-run after the EVM-profile change: 49 scanned, 1 blocked (no pragma).
- Detached test: 20 of 20 done, END line written.
- Full run started 2026-12-10 01:54:47 IST. First progress line (02:03:30): 1,000 / 100,000 done, 94.4% compiled, 943 scanned, 39,790 findings, rate 6,937/h, **ETA 14h16m**.

## Limitations
- If a worker process dies, the pool aborts with an ABORT line in `progress.log`. The sources it was processing stay unrecorded, and the next `start` retries them. There is no automatic restart.
- On timeout, Slither's whole process tree is killed with `taskkill /T`.
- Storage from the 50-source test: about 100 KB of raw gzip and 18 KB of results per source, so about 10 GB and 1.8 GB for 100,000.
- Pragma-less sources are blocked (no default compiler is assumed).

## Next
When the run ends: funnel counts (compiled / scanned / findings per split and per solc major) from `results.jsonl`, then a findings file for P4.2 labels and C1.
