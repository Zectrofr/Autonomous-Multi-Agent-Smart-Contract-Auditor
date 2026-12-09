# SmartBugs compiler coverage

The pinned 75-unit selection compiled in 82 attempts. Seven initial attempts failed and succeeded with 0.4.26. The 17 representative smoke builds produced 15 successes and two failures. Each attempt retains unchanged source bytes, raw combined JSON and stderr. Compilation requires exit zero, parsed contract entries, ABI and creation/runtime bytecode and source-map fields. Abstract contracts can emit empty bytecode.

The plan compares the actual source constraints to the compiled-version hint. All 75 numeric hints satisfy the source constraints. The inventory has 12 original-pragma metadata disagreements, six selected. See plan.json for every disagreement. The source takes precedence. Six hints specify 0.4.0, absent from the official Windows release index. The policy tries a published compatible hint first, then the highest compatible release in the pinned index, skipping repeated versions. Timeout is 30 seconds per attempt.

The release index and each ZIP are SHA-256 checked before compiler execution. profiles.json records exact archive URLs, checksums, executable hashes, runtime versions and CLI arguments. Each archive hash below binds the actual official bytes. The Windows 0.4.24 archive is catalogued with commit e67f0147 but reports 6ae8fb59. Use the recorded runtime identity for this build. The 0.4.2 and 0.4.15 binaries report develop and nightly suffixes respectively.

All profiles request combined JSON ABI, creation/runtime bytecode and both source maps. Optimization is disabled by default. The EVM target is Byzantium where version-specific help advertises it, otherwise the release default. No pragma or import rewrites are applied. Compilation alone establishes no historical deployment or execution result.

## Reproduction

Run from the repository root with a fresh run ID. The command reads the validated recovery package and the retained official release index. It validates and reuses cached archives under artifacts/toolchains.

```powershell
$python = 'C:\Users\DHRUTHI\AppData\Local\Programs\Python\Python310\python.exe'
& $python -B -m auditor.smartbugs_build --run-id m2-compiler-profiles-reproduction
& $python -B -m unittest discover -s tests/data -p test_smartbugs_build.py
& $python -B docs/member2/run_checks.py
```

The measured run is in artifacts/m2-compiler-profiles-02/build_preflight/. The earlier 01 run retains the initial version-string mismatch evidence. The complete regression runner passed 123 tests.

| Release | EVM selection | Official archive SHA-256 |
|---|---|---|
| 0.4.10 | release default | 4f1f5d548c6d1ce887a21a0730680c0955711cdc27fbd02b221f087271b5c40b |
| 0.4.11 | release default | 4387ef9733643ed387e5975d2241e423bd8d79c54db90d07a70c62c8c3e1be77 |
| 0.4.13 | release default | e352d97d7fc9ebe2e271d46b38e0e8ca95e1b3d7e6eb87d998a0b439384b5e02 |
| 0.4.15 | release default | be0550cc8fd6d60311eb149fc75152c49fbaee694ee9c0ada7ee06733b9744d6 |
| 0.4.16 | release default | 064c0e200bee546551d335174d765572972ee4e71a3d93b8d19599b0645f1a33 |
| 0.4.18 | release default | cdd99d6c9a43e87130e57ef44e03a55e38b9bb1ce4a1121b22815d5655c1653a |
| 0.4.19 | release default | 12a44c124cd43ea975b00cd5d9d17d5eefe8e338a0f875208338f16a84a8a43f |
| 0.4.2 | release default | 34e10611651cbe9c2d7b8b4d1cc94779fc80d52a6c6975e308384308fe117eb9 |
| 0.4.21 | Byzantium | 9e734b989f8d6a75bb009283020d991761c030b8af0d15158198d497410c87ad |
| 0.4.22 | Byzantium | 7c8a9fcadc6b7b970b904bdd372485ef2af74b8a5fe2439bb16d62fe11617972 |
| 0.4.23 | Byzantium | 28e001925fee2aeb0ed0afa4afb39313182b79a157b30a73df183efee29e306c |
| 0.4.24 | Byzantium | 0a9f3620a7c9ab63e92cbeb2a6c5ad1e02c023286576b4e61a9baadfa2fec42e |
| 0.4.25 | Byzantium | bbcf687dea5d26de255fe585e10b3ad7a55f58b4487ad9235994788e7d16c7f4 |
| 0.4.26 | Byzantium | 8314b16303b1ae0eded0b2930a3f71c477e192ea7f37e3f4d01bf9e21ac4e505 |
| 0.4.9 | release default | 793418c77bf9fb065914ca9831411918e5c47f17708050cfb16abdda579dbe1d |
| 0.5.0 | Byzantium | b3681a20aee97cea39915f9129430ded7a7b73c2c21ecb448c230f549e8276cd |
| 0.5.17 | Byzantium | b70623f47c66d24ad1aadcdce755d2788fe9cb7000d5c9059e44d5e7fa0060f1 |

## Windows 0.4.24 identity and retained-run validation

The official Windows index lists 0.4.24+commit.e67f0147. The retained ZIP matches its published SHA-256, 0a9f3620a7c9ab63e92cbeb2a6c5ad1e02c023286576b4e61a9baadfa2fec42e. Its root solc.exe member and installed bin/solc.exe both hash to ed3adcf61d21a6513b76244dfd3d921515ff974c8c5d5065288a9629b26b4dcc. The installed binary reports 0.4.24+commit.6ae8fb59.Windows.msvc. All 13 selected outputs built with this profile carry that same runtime version.

The runtime commit has the release commit as its first parent. The net tree change affects only appveyor.yml. The patch clears the prerelease suffix, writes e67f0147 into commit_hash and selects the Visual Studio 2015 release artifact. This documents the Windows packaging context. The comparison provides no build log establishing why the executable embedded the merge hash. See the [official comparison](https://github.com/argotorg/solidity/compare/e67f0147...6ae8fb59), [release](https://github.com/argotorg/solidity/releases/tag/v0.4.24) and [Windows distribution index](https://binaries.soliditylang.org/windows-amd64/list.json).

The fresh identity-validation.json under artifacts/m2-smartbugs-id-check/build_preflight/ lists all affected paths, individual build IDs and evidence hashes. Inputs to the versioned build ID include source bytes by SHA-256, the compiler input filename, executable SHA-256, exact runtime version, optimizer selection, CLI settings and EVM selection. An explicit Byzantium selection has a known target. For compiler-default profiles the effective fork remains unresolved in this evidence. Artifact fingerprints computed during this audit describe the retained files at validation time.

Run from the repository root with a fresh destination:

```powershell
$python = 'C:\Users\DHRUTHI\AppData\Local\Programs\Python\Python310\python.exe'
& $python -B -m auditor.verify_smartbugs_build artifacts/m2-smartbugs-id-repeat/build_preflight
& $python -B -m unittest discover -s tests/data -p test_smartbugs_build.py
& $python -B docs/member2/run_checks.py
```

The identity audit verified 75 terminal compiled units, 82 linked attempts including seven failed initial attempts, and 17 separate representative checks (15 successful, two failed). The focused suite passed 9 tests and the full Member 2 runner passed 127.
