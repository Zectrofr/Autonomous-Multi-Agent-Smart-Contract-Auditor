# Licence notes

Guide deliverable P8.2 (licence notes). Licences are copied **as recorded**: datasets and libraries from the corpus
`provenance.json` (`C:/MajorProject/corpus/provenance.json`, read 2026-12-18), case sources from
`verification/cases/*/case.json` and `verification/cases/manifest.json`, console packages from
`app/web/package-lock.json`. Where a licence is missing or ambiguous this file says so; nothing is guessed.
"not recorded" means the repository and the corpus records hold no licence statement for that item.

This repository itself has no `LICENSE` file (not recorded). Nothing in this file is legal advice.

## 1. Corpus datasets (`provenance.json`, field `license`)

| dataset | revision | licence as recorded | use in AMASCA |
|---|---|---|---|
| smartbugs/smartbugs-wild | `91ec17573d3e0f42cc7d4a6d2883b941901c26e5` | Apache-2.0 (GitHub repository) | corpus; not committed |
| smartbugs/smartbugs-curated | `230e649123477eff332742a59a1c7cc6dc286cab` | Apache-2.0 (GitHub repository) | TEST set, benchmark labels; 17 case fixtures copied (see section 3) |
| DependableSystemsLab/SolidiFI-benchmark | `72ab2fc54b3f69f86692bbbd327b42659fb73612` | not declared (GitHub reports NOASSERTION) | benchmark labels; sources referenced by path and sha256, never copied |
| tintinweb/smart-contract-sanctuary-ethereum | `015d0105102504dc8733a18c3543f87f1829a5e8` | none declared (GitHub reports no license); local research use only, not redistributed | corpus; not committed |
| tintinweb/smart-contract-sanctuary-bsc | `74cf9ca766e80dc7fc2af7aee4ff6d896002b636` | none declared (GitHub reports no license); local research use only, not redistributed | corpus; not committed |
| tintinweb/smart-contract-sanctuary-polygon | `5e5bbae191cb03ae7ea58c80219e44edfb938a1d` | none declared (GitHub reports no license); local research use only, not redistributed | corpus; not committed |
| tintinweb/smart-contract-sanctuary-avalanche | `ede8e9c020fe9e883a6969a45540a74a13bca307` | none declared (GitHub reports no license); local research use only, not redistributed | downloaded, not indexed |
| ASSERT-KTH/DISL | `2d5770aab6b92920e21ff0ea6c870160243a7c25` | MIT (dataset card) | not obtained |
| mwritescode/slither-audited-smart-contracts | `13594107c7afa216cb0c126f38b8ff6548112dcf` | MIT (dataset card) | not obtained |

**SolidiFI is ambiguous (backlog B4-6).** `provenance.json` records "not declared (NOASSERTION)" for the repository,
while the case records (`verification/cases/manifest.json`) and
[p4-case-scaling-handoff.md](member1/p4-case-scaling-handoff.md) record "MIT for the benchmark repository; the host
contracts come from Etherscan and 'retain their original licenses' (unstated)". The two records disagree on the
repository licence, and the host-contract licences are unstated in both. Handling: SolidiFI sources are referenced by
path and sha256 only, never copied or redistributed; no SolidiFI source is a case fixture.

**Sanctuary chains** declare no licence: used locally for research only; nothing from them is committed or
redistributed (only ids, hashes and counts in `data/splits/`).

## 2. Build-time libraries (`provenance.json`, `libraries.releases`)

| package | tags | licence as recorded |
|---|---|---|
| OpenZeppelin/openzeppelin-contracts | v2.5.1, v3.4.2, v3.4.2-solc-0.7, v4.9.6, v5.0.2 (commits in `provenance.json` / [p4-corpus-handoff.md](member1/p4-corpus-handoff.md)) | MIT |
| OpenZeppelin/openzeppelin-contracts-upgradeable | v3.4.2, v3.4.2-solc-0.7, v4.9.6, v5.0.2 | MIT |
| forge-std (`exploits/lib/forge-std`, vendored) | as vendored | (Apache-2.0 OR MIT) (`exploits/lib/forge-std/package.json`) |

## 3. Case fixtures (`verification/cases/*/case.json`, 23 base cases)

| upstream | cases | licence as recorded |
|---|---|---|
| smartbugs/smartbugs-curated | 17 | Apache-2.0 (repository LICENSE) |
| Cyfrin/solidity-by-example.github.io | 3 | MIT (repository LICENSE and file SPDX header) |
| OpenZeppelin/ethernaut | 2 | MIT (file SPDX header); the repository LICENSE is AGPL-3.0 (only MIT-headed level files are used, [p6-case-growth-handoff.md](member1/p6-case-growth-handoff.md)) |
| SmartContractSecurity/SWC-registry | 1 | MIT (repository LICENSE) |

Counts computed from the `repo` / `license` fields of the 23 `case.json` files. Variants
(`verification/cases/*/variants/`) are derived from these fixtures and carry the same upstream.

## 4. Tools and models

| item | version | licence |
|---|---|---|
| Foundry (forge, anvil, cast) | 1.8.1 | not recorded |
| solc (pinned set) | versions and sha256 in `verification/solc_pins.json` | not recorded |
| Docker images (Foundry, Python, Slither build, Mythril `mythril/myth:0.24.8`) | pinned by digest | not recorded |
| Ollama | as installed | not recorded |
| `qwen2.5-coder:14b` weights (digest `9ec8897f747e`) | | not recorded |
| `qwen2.5-coder:7b` (P5 comparison only) | | not recorded |

## 5. Python packages (direct pins)

Not recorded in the repository. For reference, the licence fields declared in the installed package metadata of the
development venv (`importlib.metadata`, read 2026-12-18; not checked against upstream):

| package | version | declared licence (package metadata) |
|---|---|---|
| slither-analyzer | 0.11.6 | AGPL-3.0 |
| solc-select | 1.2.0 | GNU Affero General Public License v3 (classifier) |
| eth-account | 0.14.0 | MIT |
| eth-utils | 6.0.0 | MIT License (classifier) |
| pycryptodome | 3.23.0 | BSD, Public Domain |
| requests | 2.34.2 | Apache-2.0 |
| psutil | 7.2.2 | BSD-3-Clause |
| scikit-learn | 1.9.0 | BSD-3-Clause |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| xgboost | 3.2.0 | Apache-2.0 |
| torch | 2.15.0+cpu | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib |
| torch_geometric | 2.8.1 | MIT |
| pyarrow | 26.0.1 | not in the development venv (corpus tool environment only); not recorded |

The optional model-provider SDK listed in `requirements.txt` is left out of this table; check it with
`pip show <package>` like the others. Slither and solc-select are AGPL-3.0: they are run as separate tools
(`python -m slither`, `solc-select`), not modified or redistributed by this repository.

## 6. Console web packages (`app/web/package-lock.json`)

292 packages in the lock file. Licence field counts: MIT 223, Apache-2.0 28, ISC 20, MPL-2.0 14, OFL-1.1 2,
BSD-3-Clause 2, CC-BY-4.0 1, 0BSD 1, "MIT AND ISC AND BSD-3-Clause" 1 (computed from the lock file).
Direct dependencies with a non-MIT licence: `@fontsource-variable/inter` and `@fontsource/jetbrains-mono` (OFL-1.1),
`class-variance-authority` (Apache-2.0), `lucide-react` (ISC); dev: `@axe-core/playwright` (MPL-2.0), `playwright`
and `typescript` (Apache-2.0).

## Open items

- Project licence for this repository: not chosen (no `LICENSE` file).
- SolidiFI repository licence: records disagree (NOASSERTION vs MIT); host contracts unstated (B4-6).
- Tool, image and model-weight licences: not recorded; record them before a public release (P8.3).
