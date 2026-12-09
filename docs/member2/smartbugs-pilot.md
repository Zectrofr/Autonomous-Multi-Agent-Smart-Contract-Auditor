# SmartBugs Curated corpus pilot

## Scope and provenance

This is an inventory and selection package, not a compilation or scanner run.
The upstream SmartBugs Curated repository is pinned to commit
`230e649123477eff332742a59a1c7cc6dc286cab`. The official README describes
taxonomy annotations and says the contract source files retain their original
licenses; the repository's root Apache-2.0 license applies to other materials.
No SPDX identifier was found in the 143 Solidity files, so their individual
license status remains unresolved. See the [official README](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/README.md)
and [root license](https://github.com/smartbugs/smartbugs-curated/blob/230e649123477eff332742a59a1c7cc6dc286cab/LICENSE).

Acquisition is bounded to 300 files, 2 MB per file, and 8 MB total. The retained
snapshot is `artifacts/m2-smartbugs-acquisition-20261209/data/`; its provenance
manifest records immutable raw URLs, revision, Git blob SHA-1, byte length and
SHA-256 for each retrieved file. The snapshot contains 158 repository files
(143 Solidity files) and 627,362 bytes. Source bytes, the taxonomy directory
layout, `vulnerabilities.json`, `versions.csv`, README and LICENSE are retained.

## Units and cohort policy

A **build-input unit** is one annotated Solidity entry file and its transitive
in-snapshot import closure. All 143 Curated files have zero imports, so this
snapshot contains 143 such units. A file, vulnerability annotation, build-input
unit and independent project are different counts. The metadata does not
establish 100 independent projects. Seventeen explicit upstream origin keys
are available; 92 files have no such key, and shared origin keys do not prove
clone or project independence.

The existing 25 SolidiFI sources remain together as the `solidiFI-25-development`
cohort and are excluded from held-out ML evaluation. No final train/validation/
test split is created. The pilot selection therefore consists of 75 Curated
build-input units plus the 25 development units: **100 build-input units**, not
100 projects. Upstream vulnerability categories remain benchmark annotations;
they are neither execution outcomes nor reviewed labels. No class labels are
created here.

The importer checks exact-byte and CRLF-to-LF-normalized SHA-256 equality across
the two datasets before selection. The retained run found **zero duplicate
groups** across SolidiFI and SmartBugs. The within-Curated lineage link file
preserves shared explicit-origin relationships; those relationships are not
presented as confirmed independent projects. Selected sources are copied into
`selected-corpus/` so the existing build preflight can consume their exact
bytes later.

Selection is deterministic: greedily maximize newly covered original taxonomy
categories and raw Solidity pragma strings, prefer less-represented categories,
then break ties with SHA-256 of `seed + NUL + unit_id`. Default SmartBugs count
is 75 and default seed is `20261209`. The retained package selects all ten
observed categories and covers 19 distinct pragma strings.

## Recovery and validation

The restricted shell denied access to the Python executable and showed an empty launcher registry view. With approved access, the same launcher listed Python 3.10 and both the installed interpreter and retained Slither environment ran Python 3.10.11 and imported standard-library modules. Recovery used the installed interpreter directly.

The validated package is `artifacts/m2-smartbugs-recovery-20261209/data/`. All 75 selected paths and source hashes matched the pinned acquisition. All 116 selected annotation references matched their upstream record, category and lines. The ordering matched the selection manifest. The inventory contained 168 units, including 25 SolidiFI development units, and zero normalized duplicate groups.

Of 143 SmartBugs sources, 142 had incompatible pragmas and one matched Solidity 0.5.17. Twelve versions.csv records differed from the declared pragma. The selected-corpus preflight compiled the compatible unit, blocked the remaining 74 on compiler version, and recorded zero failures. The report is `artifacts/m2-smartbugs-recovery-build-20261209/build_preflight/report.json`. The verified compiler version was 0.5.17+commit.d19bba13 and its executable SHA-256 was `4db1617288086bd995e058126dce9df19305460e75697e159e503a82bd36e0d2`.

## Reproduction

Run from the repository root. Each invocation below uses the retained acquisition and fresh output IDs.

```powershell
$python = 'C:\Users\DHRUTHI\AppData\Local\Programs\Python\Python310\python.exe'
$toolchain = 'artifacts/toolchains/solc-0.5.17-windows-amd64-verified'
$id = 'm2-smartbugs-' + [guid]::NewGuid().ToString('N')
& $python -B -m unittest discover -s tests/data -p test_smartbugs_pilot.py
& $python -B -m unittest discover -s tests/data -p test_build_preflight.py
& $python -B docs/member2/run_checks.py
& $python -B -m data.smartbugs_pilot plan --snapshot artifacts/m2-smartbugs-acquisition-20261209/data --solc-directory $toolchain --run-id $id --smartbugs-count 75 --seed 20261209
& $python -B -m data.smartbugs_pilot validate --directory "artifacts/$id/data"
& $python -B -m auditor.build_preflight --run-id "$id-build" --solc "$toolchain/bin/solc.exe" --corpus "artifacts/$id/data/selected-corpus" --timeout 30 --evm-version petersburg
```

The recovery run passed 7 SmartBugs and 14 preflight tests. The full runner passed 118 tests, including those focused checks.
