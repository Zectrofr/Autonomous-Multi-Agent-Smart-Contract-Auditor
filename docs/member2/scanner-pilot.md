# P2 Slither pilot

This is a 25-source local pilot, not the guide's 100-project pilot or completion
of P2. The exact guide at the supplied Desktop path was reread (SHA-256
`60601a84f45a2d254e622dac580a2aa8de1673ee70c34e2383283d387f684126`), particularly
its P2 build/scanner status and provenance requirements. Existing scanner,
ranker, annotation-report inputs and staging were preserved.

## Runtime and provisioning

`py -0p` found only Python **3.10.11** (Windows AMD64). The repository requests
3.11; it was unavailable. Official
[Slither 0.11.6 metadata](https://pypi.org/pypi/slither-analyzer/0.11.6/json)
declares Python `>=3.10`. This pilot therefore uses supported 3.10.11, but does
not validate a Python 3.11 environment. Dependency resolution/wheels are specific
to this runtime and platform.

The dedicated environment is
`artifacts/toolchains/slither-0.11.6-py310/venv/`; its configuration disables
system site packages. It was never activated and PATH was not changed. Only
`slither-analyzer==0.11.6`, the repository's `solc-select==1.2.0` pin and their
dependencies were installed, not the root ML requirements. No global packages
were installed and solc-select was never used to select a compiler.

Provisioning commands executed from the repository root:

```powershell
py -0p
py -3.10 -B -m venv artifacts/toolchains/slither-0.11.6-py310/venv
$python = 'artifacts/toolchains/slither-0.11.6-py310/venv/Scripts/python.exe'
& $python -B -m pip --isolated --disable-pip-version-check --log artifacts/toolchains/slither-0.11.6-py310/download.log download --index-url https://pypi.org/simple --no-cache-dir --only-binary=:all: --dest artifacts/toolchains/slither-0.11.6-py310/wheels slither-analyzer==0.11.6 solc-select==1.2.0
& $python -B -m pip --isolated --disable-pip-version-check --log artifacts/toolchains/slither-0.11.6-py310/install.log install --no-index --no-cache-dir --find-links artifacts/toolchains/slither-0.11.6-py310/wheels --report artifacts/toolchains/slither-0.11.6-py310/install-report.json slither-analyzer==0.11.6 solc-select==1.2.0
& $python -B -m pip check
& $python -B -m slither --version
& $python -B -m slither --help
```

The local toolchain directory retains official package metadata, install/download
logs, 49 wheels and their SHA-256 values, the pip installation report, a
hash-locked `scanner-requirements.lock`, `installed-packages.txt`, version output
and `pip-check.txt`. There are 51 installed distributions including pip and
setuptools. Actual versions include **Slither 0.11.6**, **crytic-compile 0.4.2**,
**solc-select 1.2.0**, **web3 7.16.0**, and **pip 23.0.1**.

Installation succeeded but logged optional bytecode-cache path errors in the
long Windows checkout path. Runs use `-B`/`PYTHONDONTWRITEBYTECODE=1`, import and
execute successfully, and `pip check` reports no broken requirements. For a
fresh offline replica, create a different venv and install from the retained
wheelhouse with `--no-compile --no-index --require-hashes -r` pointing to
`scanner-requirements.lock`. The 49-package lock excludes the venv's bootstrap
pip/setuptools, whose versions are recorded separately. Do not overwrite the
measured environment. Future fresh resolution from PyPI may select different
transitive versions; use the retained wheels/lock for this pilot's versions.

## Compiler and run commands

The existing official compiler and bundled file hashes were revalidated against
`artifacts/toolchains/solc-0.5.17-windows-amd64-verified/provenance.json` before
execution and before/after each scan. Executable SHA-256:
`4db1617288086bd995e058126dce9df19305460e75697e159e503a82bd36e0d2`.
Actual version: **0.5.17+commit.d19bba13.Windows.msvc**.

The new entry point reuses `auditor.scan` discovery/CSV writing and
`auditor.schema.parse_slither_json`. It avoids the legacy entry point's global
compiler selection and default `data/findings.csv` output.

Commands executed:

```powershell
py -B -m auditor.scanner_pilot --python artifacts/toolchains/slither-0.11.6-py310/venv/Scripts/python.exe --compiler-directory artifacts/toolchains/solc-0.5.17-windows-amd64-verified --run-id member2-slither-smoke-20261203 --limit 1 --timeout 120
py -B -m auditor.scanner_pilot --python artifacts/toolchains/slither-0.11.6-py310/venv/Scripts/python.exe --compiler-directory artifacts/toolchains/solc-0.5.17-windows-amd64-verified --run-id member2-slither-pilot-20261203 --timeout 120
py -B docs/member2/run_checks.py
```

Omit `--run-id` for a new generated ID. Existing run directories are rejected.
The smoke scan passed before the full pilot started. Each subprocess invokes
the venv Python with `-B -m slither`, a private source snapshot/working directory,
`--solc` with the absolute verified binary, `--solc-args "--evm-version petersburg
--optimize-runs 200"`, `--json`, `--disable-color` and `--fail-none`. Optimizer is
disabled (no `--optimize`), with runs=200 and no remappings. crytic-compile uses
the native combined-JSON compiler interface. This is a recorded scanner build
profile; the previous Standard JSON preflight is separate evidence.

## Measured results and artifacts

- Smoke: 1 source, successful scan, **84 findings**.
- Full pilot: **25 selected, 25 successful with findings, 0 successful with zero
  findings, 0 compilation failures, 0 scanner/infrastructure errors, 0 timeouts**.
- **3,212 raw detector records and 3,212 normalized CSV rows**, with no dropped
  records. Sum of scanner-attempt wall times: **86.108 seconds**, excluding
  provisioning, discovery and validation.
- Full Member 2 regression runner: **69 tests passed** (48 data, 1 ML,
  6 evaluation, 14 integration), including 8 scanner-pilot tests.

The full run is `artifacts/member2-slither-pilot-20261203/scanner/`.
`manifest.json` records per-source terminal statuses, commands, duration,
finding counts and CSV row offsets. It hashes `environment.json`, the aggregate
`findings.csv`, and each source's snapshot, `slither.json`, stdout/stderr,
normalized JSON/CSV and any other emitted files. Records link to the environment
hash containing all tool versions, installed packages and compiler settings.
These are local run bindings, not newly invented historical finding identities.
`validation.json` records independent reconciliation of all those hashes,
original source bytes, raw/normalized row counts and aggregate ordering.

`data/findings.csv` remained byte-identical, SHA-256
`642ec820941466b85fbf21712d2827a53179481385ffcc87ffc7e59ac19df5de`.
Existing annotation reports therefore continue using their original input.

A controlled invalid-source scan exposed a status-handling defect: crytic-compile
can raise `InvalidCompilation` before Slither writes JSON. The adapter now
classifies that known traceback as `compilation_failure`, preserving diagnostics,
instead of a generic scanner error. Evidence before and after the fix is retained
under `artifacts/member2-slither-failure-fixture-20261203/`. Regression coverage
also checks the JSON-wrapped `Invalid compilation:` variant. The fixture failure
is not counted as a corpus failure. The already-successful corpus results are
unaffected by this failure-only change; their original artifacts were preserved.

## Scope and commit boundary

Source files for this task: `auditor/scanner_pilot.py`,
`tests/data/test_scanner_pilot.py`, and this note. Earlier preflight/report work,
unrelated edits and the separately staged schema remain separate work. Venv,
wheels, compiler binaries and all generated pilot/fixture outputs are local
artifacts, not source files for this commit.

This adapter supports the current standalone corpus, not imported project
bundles. Hash checking detects changes against local provenance, not malicious
replacement of both metadata and binaries. Process timeouts bound the scanner
parent but do not guarantee descendant-process, memory/disk or OS security
isolation. Scan completion, zero findings, and benchmark proximity are never
security verdicts or training labels. No contract code was executed. This run
does not establish historical build identity, Mythril coverage, independent
labels, deduplicated vulnerability counts or the larger P2 pilot gate.
