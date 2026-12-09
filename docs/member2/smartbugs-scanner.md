# SmartBugs Slither pilot

From the repository root, run the following with the installed Python 3.10.11 and a fresh output ID. The measured run used m2-curated-slither-01.

```powershell
$python = 'C:\Users\DHRUTHI\AppData\Local\Programs\Python\Python310\python.exe'
& $python -B -m auditor.smartbugs_scanner --run-id m2-curated-slither-reproduction --timeout 90
& $python -B -m unittest discover -s tests/data -p test_smartbugs_scanner.py
& $python -B -m unittest discover -s tests/data -p test_scanner_pilot.py
& $python -B docs/member2/run_checks.py
```

The adapter revalidates the recovery selection, profile run 02 and the identity audit before scanning. It selects the terminal successful attempt by unit ID. Two workers each launch a private Slither process with an absolute compiler path. Each source snapshot uses the audited source.sol input name. Slither 0.11.6 uses crytic-compile 0.4.2 in the retained Slither environment. Optimization stays disabled. Explicit Byzantium is passed to the compiler when present in the build. Other profiles use their release default, whose effective fork remains unresolved. The 13 units built with the official 0.4.24 distribution keep the audited runtime identity 0.4.24+commit.6ae8fb59.Windows.msvc and executable fingerprint.

Crytic-compile requests additional combined JSON fields for static analysis, including the AST, and selects the JSON format supported by the compiler version. The build ID refers to the successful prior compilation. Scanner commands, snapshots and outputs are separate evidence for the analysis. No compiler substitution, retry or change to optimization or EVM selection was needed.

The run directory is artifacts/m2-curated-slither-01/scanner/. manifest.json links each selected unit to its path, build ID, successful build attempt, tool profile, command and per-file hashes. Each numbered directory under sources/ retains its snapshot, streams, raw slither.json, normalized findings.json and seven-column findings.csv. smoke.json and smoke/ cover the separate representative checks. The per-source timeout bounds the scanner process. The implementation does not enforce a process-tree memory quota.

All 75 selected units produced findings. Zero returned empty success, compilation failure, timeout, unsupported compiler/output or scanner/infrastructure error. The separate 14 representative scans produced 124 detector records. The full run produced 1,043 raw records and 1,043 normalized rows, with zero exclusions. Readback checked the source bytes, build link, output hashes, scanner envelope, individual normalized records and CSV counts. validation.json records the totals. These are scanner observations. Project independence, distinct root causes and reviewed labels remain unestablished.

Focused suites passed 5 expanded-pilot tests and 8 existing scanner tests. The full Member 2 regression suite passed 132 tests.
