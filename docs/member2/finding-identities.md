# Stable identities from the retained scanner pilot

The offline adapter reads the successful pilot without rerunning Slither or solc.
It leaves `data/findings.csv` and the seven-column CSV interface unchanged.
Finding records use the existing **0.1.0-proposal** schema, without extensions.
Identity policy: **amasca-observation-identity-v1**; package format: **1**.
These are scanner observations, not root-cause vulnerability counts, execution
verdicts, benchmark truth or training labels.

## Identity rules

All IDs use SHA-256 over ASCII JSON produced with sorted object keys, compact
separators, `ensure_ascii=True`, and `allow_nan=False`. Array order is retained.
The hashed envelope is `{"policy": POLICY, "kind": KIND, "value": INPUT}`.
IDs have the form `sha256:source:v1:<hex>`, `sha256:build:v1:<hex>` or
`sha256:finding:v1:<hex>`. The policy and kind provide domain separation.

- `source_id`: the bundle's repository-relative file path, exact byte SHA-256
  and byte length. This version supports one standalone Solidity source per
  bundle; imports are rejected explicitly. Different relative paths distinguish
  equal basenames. CRLF and LF are different bytes.
- `build_id`: source ID, compiler long version, verified extracted toolchain
  hashes, explicit compiler settings, combined-JSON output selection, empty
  import/library lists and crytic-compile version. Conservatively, all extracted
  files covered by compiler provenance are bound, including the unused soltest
  executable; none of these tools is executed by the adapter. Compiler identity
  therefore includes the executable and its recorded runtime DLL dependencies.
- `finding_id`: source/build IDs, Slither name/version and the canonical raw
  detector observation. This preserves rule, impact, confidence, description,
  reference, ordered elements, byte spans, lines, columns, parent/signature and
  additional fields. Source mappings use the logical repository path. Known
  snapshot absolute paths in text are replaced with that logical path; unknown
  Windows absolute paths and mappings outside the standalone bundle fail.
  Raw `id`, `markdown` and `first_markdown_element` are excluded from the hash.
  The latter two are presentation fields; raw Slither IDs are not unique warning
  identities and can depend on path rendering. All remain in copied raw evidence.

Timestamps, run IDs, temporary directories, machine absolute paths and CSV row
numbers do not enter identity inputs. Row numbers are snapshot locators only.
The native invocation's `--allow-paths` entries refer only to the private source
directory and working directory; their machine spellings are excluded. Imported
projects require a future versioned bundle/dependency resolver.

Distinct detailed observations retain distinct IDs even when normalized CSV
rows or raw Slither IDs coincide. Exact canonical duplicates share a finding ID,
with every occurrence retained in `observations.jsonl` and the Finding's scanner
evidence references. This is observation equivalence, not root-cause deduplication.
Consumers can join execution results to `finding_id` without guessing from names.
Changed material inputs intentionally require a different ID.

## Evidence required and exported

The adapter validates the pilot environment, raw output, source and per-source
artifact hashes, local compiler toolchain hashes, successful scanner envelopes,
saved normalized JSON, both per-source and aggregate CSV, and source/row counts.
It requires agreement between recorded compiler settings, saved Slither argv,
and the actual native solc invocation retained in `stdout.txt`. Unsupported or
missing settings fail; nothing is borrowed from build-preflight reports.

The retained scanner invocation establishes `--evm-version petersburg
--optimize-runs 200`, with **no `--optimize` flag**: optimization is disabled.
crytic-compile's internal substring-based optimization detection must not be
mistaken for the actual compiler argv. No remappings, libraries or imports were
used in this standalone profile. Other compiler defaults are those of the bound
binary; no historical build identity is asserted.

The fresh package contains:

- `findings.jsonl`: unique records, sorted by ID, validated by
  `schemas.proposal_validation.validate_proposal("Finding", record)`.
- `observations.jsonl`: every CSV position in order, raw Slither ID, normalized
  row, raw JSON-pointer evidence reference, location availability and complete
  finding identity preimage. Unavailable lines/function use null in Finding.
- `sources.json`, `builds.json`: source/build IDs mapped to their preimages.
- Content-addressed source snapshots, raw Slither JSON and stdout/stderr evidence;
  retained pilot manifest, environment and unchanged pilot CSV.
- `manifest.json`: versions, counts and SHA-256 of every other package file.

Publication uses a short temporary directory under `artifacts/` to avoid native
Windows path-length failures, and a same-volume directory rename after validation
and write/hash checks. Existing run directories are refused. Use short run IDs
in deeply nested Windows workspaces. A failed first attempt left an empty
`artifacts/member2-finding-identities-20261204/`; it was preserved.

Hashes provide integrity and reproducibility, not signed attestations that tools
were executed honestly. The saved environment/raw evidence retains original host
paths for provenance; they are excluded from identity inputs, not redacted from
the review package. This adapter supports the evidenced native-solc Slither
0.11.6 profile, not arbitrary scanner versions or project builds.

## Measured run and reproduction

From the repository root in PowerShell:

```powershell
py -B -m auditor.finding_records --pilot artifacts/member2-slither-pilot-20261203/scanner --compiler-directory artifacts/toolchains/solc-0.5.17-windows-amd64-verified --run-id m2-ids-20261204
py -B -m unittest discover -s tests/data -p test_finding_records.py -v
py -B docs/member2/run_checks.py
```

The export command above is the exact completed run. To repeat, replace its run
ID with a fresh short name; existing destinations are never overwritten.
Artifact: `artifacts/m2-ids-20261204/finding_records/`.

Measured results: **25 sources, 25 builds, 3,212 observations, 3,212 unique Finding
records**. There are 2,867 distinct raw Slither IDs and 195 duplicate normalized
rows beyond their first occurrence. All observations are accounted for;
3,187 have locations and 25 explicitly lack them. Exact semantic duplicates are
covered by fixtures even though none occurred in this retained corpus export.

Independent readback verified all 107 package file hashes, all source/build/
finding identity preimages, all Finding schema records, contiguous CSV positions
1–3,212, and equality with a repeat adaptation of the original pilot. No scans,
compiler operations, installations or network calls were needed. Legacy CSV
SHA-256 remains `642ec820941466b85fbf21712d2827a53179481385ffcc87ffc7e59ac19df5de`.

Tools recorded by the retained pilot: Python 3.10.11, Slither 0.11.6,
crytic-compile 0.4.2, Solidity 0.5.17+commit.d19bba13.Windows.msvc. Compiler
executable SHA-256: `4db1617288086bd995e058126dce9df19305460e75697e159e503a82bd36e0d2`.
The previous Python 3.10 versus repository 3.11 deviation is unchanged.

Regression runner: **82 passing tests** (61 data, 1 ML, 6 evaluation,
14 integration), including 13 new identity tests. Tests cover repeat and
relocated-machine stability, changed source/settings/compiler identities,
distinct warnings, duplicate observations, unavailable locations, schema checks,
missing evidence, traversal, tampering and short Windows staging.

New source files for this milestone are `auditor/finding_records.py`,
`tests/data/test_finding_records.py` and this note. Required earlier dependencies
include scanner-pilot/preflight and their existing imports, plus
`schemas/proposal_validation.py` and `schemas/proposals/0.1.0/Finding.schema.json`.
Review/commit those milestones first or together. No schema file was changed by
this task; the separately staged ReviewedLabel schema remains independent work.
All `artifacts/` packages, toolchains and environments are local generated assets,
not source files recommended for commit.

## SmartBugs multi-compiler adaptation

The SmartBugs adapter uses the same SHA-256 identity envelope and 0.1.0-proposal Finding schema. Source IDs bind dataset-relative paths and exact bytes. Build IDs preserve the actual runtime version, executable SHA-256, distribution identity, archive checksum, successful prior build ID and recorded settings. Compiler-default EVM selection retains a null effective fork. The 0.4.24 distribution e67f0147 and runtime 6ae8fb59 remain separate fields.

The prior build requests ABI, bytecode and source maps. Slither additionally requests AST and documentation, with hashes/compact format where supported. These extraction fields and crytic-compile version are included conservatively in the scanner build identity. Consequently the Finding build ID describes the scanner configuration and references the earlier compilation identity. No equality of those two invocations is assumed. Absolute machine paths are retained only in evidence. Source mappings use the logical dataset path in identity inputs.

Run from the repository root with a fresh ID:

```powershell
$python = 'C:\Users\DHRUTHI\AppData\Local\Programs\Python\Python310\python.exe'
& $python -B -m auditor.smartbugs_findings --run-id m2-curated-ids-reproduction
& $python -B -m unittest discover -s tests/data -p test_finding_records.py
& $python -B -m unittest discover -s tests/data -p test_smartbugs_findings.py
& $python -B docs/member2/run_checks.py
```

The current export is artifacts/m2-curated-ids-final/finding_records/. Its sibling combined-index.json records package fingerprints and cohorts. Both packages pass the existing ranking package validator. SmartBugs contributes 1,043 observations and 1,043 unique Finding IDs. SolidiFI contributes 3,212 of each. Combined totals are 4,255 of each over 100 source/build units. Repeated normalized locations remain in observations.jsonl, with one reference per raw detector. Root-cause counts and project independence remain unresolved.

The offline input audit still requires the retained local build artifacts and compiler archive bytes for validation, but invokes no tool executable. Exported packages include hashed raw scanner evidence and source snapshots and can be moved independently. Tests of the retained SmartBugs package require the local artifacts described above.
