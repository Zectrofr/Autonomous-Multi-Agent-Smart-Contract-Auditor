# P2 build preflight

This is a bounded P2.1 preparation step, not completion of P2 or the 100-project
pilot. Specification: AMASCA_Final_Implementation_Guide.pdf, 03 December 2026,
especially pages 3, 5 and 12. The exact Desktop copy read for this task has SHA-256
`60601a84f45a2d254e622dac580a2aa8de1673ee70c34e2383283d387f684126`.
No repository AGENTS.md or docs/status.md was found; this note records the bounded
step status within the requested Member 2 edit scope.

From the repository root in PowerShell:

```powershell
py -B -m auditor.build_preflight --timeout 30
py -B -m unittest discover -s tests/data -p test_build_preflight.py -v
py -B docs/member2/run_checks.py
```

The command generates a fresh run ID by default. To choose one, add
`--run-id YOUR_NEW_RUN_ID`. An existing run directory is rejected. Outputs live
under `artifacts/<run_id>/build_preflight/`. Previous runs and the source corpus
are never overwritten. A completed report command can exit zero even when all
builds are blocked: inspect `outcome_counts`, not the process exit code.

To use a locally provisioned native compiler, add
`--solc C:\path\to\solc.exe`; repeat the option for additional versions.
No installation or downloading occurs. Discovery checks PATH, the repository
`.venv`, the active Python Scripts directory, `.local/bin`, `.foundry/bin`, and
the `.solc-select/artifacts`, `.solcx` and `.svm` caches. Missing/probe-failed tools
remain in the report. Generic solc-select shims are not activated or used to
compile; direct native binaries are probed and hashed. Actual compiler versions
come from successful version probes, not filenames.

## Recorded evidence and supported scope

`report.json` records every source path and exact byte SHA-256, all declared
Solidity constraints, direct import edges, transitive build inputs, installed
tool paths/version responses, compiler settings, attempts, terminal outcomes and
reasons. `sources/` preserves exact source bytes, including pragmas and CRLF.
The existing inventory supplies the source snapshot; hashes and compilation
inputs use those same captured bytes. File reads are not an atomic filesystem
snapshot across the corpus.

For each attempted build, `attempts/<source-number>/<attempt-number>/` contains
the Standard JSON input, compiler stdout and stderr. The report records their
hashes, compiler binary hash/version/path, settings, exit code, diagnostics and
duration. Source-number directories are run-local locators, not finding IDs.
Canonical report/input JSON uses sorted keys, UTF-8 and LF. Runtime, paths and
run IDs can differ between machines; the report does not promise byte-identical
timing or tool-discovery metadata.

Supported constraints use three-part versions with exact pins, comparisons,
caret, tilde and OR alternatives. Multiple pragmas and dependency pragmas must
all match. Unsupported or absent pragmas block rather than trigger an assumed
default. The scanner's constraint comparison and ranking helpers are reused;
strict parsing and compatibility filtering remove its default-version fallback.
Its same-minor preference ranks open-ended ranges but does not change their
declared semantics. Compiler errors still decide whether a matching candidate
actually builds.

Only relative `./` or `../` imports resolving to snapshotted `.sol` files within
the corpus are supported, including transitive dependencies and cycles.
Missing imports, escapes, package names, remappings and unsupported import
syntax are explicit blockers. This is conservative lexical preflight, not a
general Solidity project/package resolver. No external imports are fetched.

Defaults are optimizer disabled (runs=200), EVM `petersburg`, empty remappings
and library addresses, and ABI/AST/bytecode/source-map output selection. Change
the EVM target explicitly with `--evm-version`. These are a declared preflight
profile, not recovered historical deployment settings. Each build attempts at
most three compatible installed binaries with a 30-second timeout each
(`--timeout` permits 1-300). Private working directories and direct compiler
paths prevent global compiler selection collisions. The implementation does
not provide a security sandbox, process-tree isolation, or hard memory/disk
quotas; use disposable isolated workers before accepting arbitrary untrusted
projects. Compiler JSON parsing is capped at 32 MiB after process completion.

`compiled` requires exit zero, no error-severity diagnostics and emitted
ABI/bytecode/source-map artifacts. Pragma compatibility or exit zero alone is
insufficient. Compilation does not prove deployability, resolve library linking,
execute contract code, establish scanner coverage, confirm vulnerabilities or
create training labels. Scanner/ranker interfaces remain unchanged. Later work
must bind findings to verified build identities; this report cannot establish
the historical build behind the existing findings.csv.

## Initial measured run (before compiler provisioning)

Executed:

```powershell
py -B -m auditor.build_preflight --run-id member2-p2-build-20261203 --timeout 30
```

Artifacts: `artifacts/member2-p2-build-20261203/build_preflight/`.
All 25 source snapshots and hashes were checked against the current corpus.
Outcomes reconcile: **0 compiled, 25 blocked_compiler_unavailable, 0 failed**.
There are zero imports. All 25 accept 0.5.17 under declared constraints; this
is compatibility evidence only. The README's compilation statement was not
independently reproduced in this environment.

Python 3.10.11 was executable at
`C:\Users\DHRUTHI\AppData\Local\Programs\Python\Python310\python.exe` through
`py`. No solc, solc-select, Slither, Mythril (`myth`) or Forge was found in the
documented search locations; no compiler version or successful compilation is
claimed. No tool was downloaded.

Validation: 12 focused preflight tests passed, including a real bounded Python
timeout fixture and controlled compiler output/error fixtures. These fixtures
test orchestration, not Solidity compiler correctness. The complete Member 2
runner passed 61 tests: 40 data, 1 ML, 6 evaluation and 14 integration.

The dependency at that point was to provision a trusted native solc 0.5.17 binary in an isolated
local toolchain, then rerun with `--solc` and a fresh run ID to obtain real
compilation evidence. Scanner provisioning and verified-build integration follow;
the broader P0 toolchain and P2 pilot gates remain incomplete.

## Verified official Windows compiler and actual builds

The next run provisioned the official Windows AMD64 0.5.17 release using the
[Solidity installation documentation](https://docs.soliditylang.org/en/latest/installing-solidity.html#static-binaries)
and the distribution's release mapping, not an inferred filename. This historical
Windows release is a ZIP containing `solc.exe` and supporting DLLs.

- Metadata: `https://binaries.soliditylang.org/windows-amd64/list.json`
- Exact archive: `https://binaries.soliditylang.org/windows-amd64/solc-windows-amd64-v0.5.17+commit.d19bba13.zip`
- Published and locally calculated archive SHA-256 (identical):
  `b70623f47c66d24ad1aadcdce755d2788fe9cb7000d5c9059e44d5e7fa0060f1`
- Downloaded metadata SHA-256:
  `869b32f275c349294ebc0b4cdd1acfb269185ed4d4996c1a0989228a42894ceb`
- Extracted `solc.exe` local SHA-256:
  `4db1617288086bd995e058126dce9df19305460e75697e159e503a82bd36e0d2`
- Actual version response: `0.5.17+commit.d19bba13.Windows.msvc` (exit 0).

The published hash authenticates equality to the **archive**, not a separately
published executable checksum. The archive was verified before extraction;
all extracted files were hashed and rechecked before execution. The executable
was also checked for AMD64 PE format. The first metadata request without a
User-Agent returned HTTP 403; a retry with `Mozilla/5.0` succeeded. This did not
require another distribution, compiler version, WSL or containers.

Toolchain evidence is in
`artifacts/toolchains/solc-0.5.17-windows-amd64-verified/`: original `list.json`,
archive, `provenance.json`, extracted `bin/` files and version stdout/stderr.
The archive also includes `soltest.exe`; it was not executed. PATH and global
compiler selection were not changed.

### Provisioning reproduction

Run this PowerShell block from the repository root with `py` (Python 3.10+).
It creates a new local toolchain directory, records checksums before execution,
and rejects mismatches or unsupported platforms. The recorded metadata may
grow over time; the pinned release/archive checksum must remain the same.

```powershell
@'
import hashlib, io, json, platform, re, struct, subprocess, sys, urllib.request, zipfile
from pathlib import Path, PurePosixPath
if sys.platform != 'win32' or platform.machine().lower() not in ('amd64', 'x86_64'):
    raise SystemExit('Unsupported platform: Windows AMD64 required')
base = 'https://binaries.soliditylang.org/windows-amd64/'
out = Path('artifacts/toolchains/solc-0.5.17-windows-amd64-reproduction')
out.mkdir(parents=True, exist_ok=False)
def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()
metadata = fetch(base + 'list.json')
(out / 'list.json').write_bytes(metadata)
doc = json.loads(metadata)
name = doc['releases']['0.5.17']
entries = [b for b in doc['builds'] if b['path'] == name and b['version'] == '0.5.17']
if len(entries) != 1 or Path(name).name != name or not name.endswith('.zip'):
    raise SystemExit('Official native Windows archive unavailable or ambiguous')
expected = entries[0]['sha256'].removeprefix('0x').lower()
if expected != 'b70623f47c66d24ad1aadcdce755d2788fe9cb7000d5c9059e44d5e7fa0060f1':
    raise SystemExit('Published release checksum changed; investigate before execution')
raw = fetch(base + name)
actual = hashlib.sha256(raw).hexdigest()
record = {'metadata_url': base + 'list.json', 'binary_url': base + name,
          'version': entries[0]['longVersion'], 'published_sha256': expected,
          'local_sha256': actual, 'checksum_verified': actual == expected,
          'metadata_sha256': hashlib.sha256(metadata).hexdigest()}
(out / 'provenance.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
(out / name).write_bytes(raw)
if actual != expected:
    raise SystemExit('CHECKSUM MISMATCH: rejected; no extraction or execution')
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    for info in archive.infolist():
        p = PurePosixPath(info.filename)
        if p.is_absolute() or '..' in p.parts or ':' in info.filename or '\\' in info.filename:
            raise SystemExit('Unsafe archive member')
    archive.extractall(out / 'bin')
exe = out / 'bin/solc.exe'
binary = exe.read_bytes()
pe = struct.unpack_from('<I', binary, 0x3c)[0]
if binary[:2] != b'MZ' or binary[pe:pe+4] != b'PE\0\0' or struct.unpack_from('<H', binary, pe+4)[0] != 0x8664:
    raise SystemExit('Unsupported executable platform')
record['extracted_sha256'] = {p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in sorted((out / 'bin').rglob('*')) if p.is_file()}
(out / 'provenance.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
result = subprocess.run([str(exe.resolve()), '--version'], capture_output=True, timeout=10)
(out / 'version.stdout.txt').write_bytes(result.stdout)
(out / 'version.stderr.txt').write_bytes(result.stderr)
if result.returncode != 0 or b'0.5.17+commit.d19bba13' not in result.stdout:
    raise SystemExit('Compiler version check failed')
print(result.stdout.decode())
'@ | py -B -
```

### Actual build and validation

Commands executed with the verified original download:

```powershell
py -B -m auditor.build_preflight --help
$solcPath = (Resolve-Path 'artifacts/toolchains/solc-0.5.17-windows-amd64-verified/bin/solc.exe').Path
py -B -m auditor.build_preflight --run-id member2-p2-solc0517-20261203 --solc $solcPath --timeout 30 --evm-version petersburg
py -B docs/member2/run_checks.py
```

For another run, omit `--run-id` to generate a fresh ID. After using the
provisioning reproduction block, point `--solc` to its `-reproduction/bin/solc.exe`.
Do not reuse or overwrite either prior run directory.

Artifacts: `artifacts/member2-p2-solc0517-20261203/build_preflight/`.
Outcomes: **25 selected, 25 compiled, 0 blocked, 0 failed, 0 timeouts**.
There were 25 compilation attempts and 83 emitted contract/interface/library
entries, not 83 independent source files. Compiler JSON contained zero error
or warning diagnostics. Summed compilation-attempt wall time was **6.124 seconds**;
this excludes download, discovery, report preparation and validation.

Settings: optimizer disabled, runs=200, EVM Petersburg, empty remappings and
library addresses, and the documented ABI/AST/bytecode/source-map selection.
Every source snapshot and compiler input was independently checked against the
original bytes. Every attempt's artifact hashes, compiler exit status, absence
of error diagnostics and emitted AST/ABI/bytecode/source-map structures were
checked; the reconciliation is saved as `validation.json` alongside `report.json`.
Raw Standard JSON inputs, outputs and stderr remain under `attempts/`.

No preflight implementation defect was exposed; no source-code fix or additional
regression test was needed. All **61 existing Member 2 tests passed** (40 data,
1 ML, 6 evaluation, 14 integration). The prior unavailable-compiler report remains
intact as historical evidence.

Only this documentation file changed in this provisioning task. It is suitable
for source review; the executable, DLLs, archive, metadata snapshots, provenance
and generated build outputs are **local artifacts**, separate from source files
to commit. The earlier preflight implementation/tests remain separate existing
uncommitted work, as do the report/export milestone and staged schema.

Remaining limitations: these builds establish compatibility with the recorded
current sources and settings, not historical deployed identity, deployability,
scanner coverage or security. Slither, Mythril and Forge remain unavailable in
the documented search locations. The next dependency is scanner provisioning
and integration that binds new findings to the verified build inputs; this run
does not complete the broader P2 pilot or sandbox/resource-isolation work.
