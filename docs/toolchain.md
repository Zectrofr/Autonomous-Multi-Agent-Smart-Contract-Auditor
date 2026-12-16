# AMASCA toolchain: pins and smoke tests

Guide deliverable P0.2 (part of P8.2). Every pin below is copied from the file named next to it; versions marked
"measured" were printed by the command shown, on the development machine, on 2026-12-16 (branch
`blockchain/repro-docs`). Nothing is downloaded by the code at run time except where a command says so.

## 1. Pinned tools

| tool | pin | where pinned | how checked |
|---|---|---|---|
| solc (default) | `0.8.28` (EVM `cancun`) | `verification/toolchain.py` (`SOLC_VERSION`, `EVM_VERSION`) | `toolchain.solc_bin()` checks the binary sha256 against `solc_pins.json` |
| solc (case set) | 10 versions, below | `verification/solc_pins.json` (schema `amasca.solc-pins/v1`, source `https://binaries.soliditylang.org`) | host binary sha256 (`windows-amd64.binary_sha256`) and Linux binary sha256 (`linux-amd64.sha256`); a mismatch is refused |
| Foundry (forge, anvil, cast) | `1.8.1` | `verification/toolchain.py` (`FOUNDRY_VERSION`) | `toolchain.require_pinned()` compares `anvil --version` |
| Foundry container image | `ghcr.io/foundry-rs/foundry@sha256:0c00cb0bda1ab1b91c9a6bf60f4c76c09c1a8870824b6d4718afbabacf6f9a17` (tag v1.8.1) | `verification/sandbox.py` (`FOUNDRY_IMAGE`) | pulled by digest; `sandbox.docker_usable()` requires it locally |
| RPC allowlist proxy image | `python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89` (3.12-alpine) | `verification/sandbox.py` (`PROXY_IMAGE`) | same |
| Container limits | memory `2g`, cpus `2`, pids `512`, tmpfs `512` MB, anvil wall time `900` s | `verification/sandbox.py` (`LIMITS`) | applied to every container |
| Slither scanner image | `amasca/slither:0.11.6`, image id `sha256:d0f16b27016b9de8e0c9c36a3f71642b8903762e8ec6ea4e138eb2a3c22b8543`; built from `agent/docker/slither.Dockerfile` (base `python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`, `slither-analyzer==0.11.6`, `crytic-compile==0.4.2`) | `agent/scan.py` (`SLITHER_IMAGE`, `SLITHER_IMAGE_ID`) | a different local image id is refused (host Slither is used instead and recorded) |
| Slither (host) | `slither-analyzer==0.11.6`, `solc-select==1.2.0` | `requirements.txt` | `python -m slither --version` |
| Agent model | `qwen2.5-coder:14b` via local Ollama (pipeline default since PR #36); `qwen2.5-coder:7b` with `--model` | `pipeline/run.py` (`DEFAULT_OLLAMA_MODEL`) | model digest recorded per run (`9ec8897f…` in [verifier-labels-handoff.md](member1/verifier-labels-handoff.md)) |
| Python | 3.11 | project instructions; venv measured `Python 3.11.15` | |

Pinned solc set (`verification/solc_pins.json`, `long_version` of each entry):

| version | long version |
|---|---|
| 0.4.11 | 0.4.11+commit.68ef5810 |
| 0.4.15 | 0.4.15+commit.8b45bddb |
| 0.4.18 | 0.4.18+commit.9cf6e910 |
| 0.4.19 | 0.4.19+commit.c4cbbb05 |
| 0.4.22 | 0.4.22+commit.4cb486ee |
| 0.4.23 | 0.4.23+commit.124ca40d |
| 0.4.24 | 0.4.24+commit.e67f0147 |
| 0.4.25 | 0.4.25+commit.59dbf8f1 |
| 0.5.17 | 0.5.17+commit.d19bba13 |
| 0.8.28 | 0.8.28+commit.7893614a |

The per-file sha256 values are in `verification/solc_pins.json` itself (not repeated here, so there is one source).
`toolchain.host_reported_version` notes that some official Windows builds report a different commit or a
prerelease tag (0.4.24, 0.4.11, 0.4.15); container mode uses the Linux release build for those.

## 2. Python packages

| file | pins | needed by |
|---|---|---|
| `requirements.txt` | `slither-analyzer==0.11.6`, `solc-select==1.2.0`, `eth-account==0.14.0`, `eth-utils==6.0.0`, `pycryptodome==3.23.0`, `requests==2.34.2`, `anthropic==1.3.0`, `psutil==7.2.2`, `scikit-learn==1.9.0`, `numpy==2.4.6` | scanner (Slither), verifier signing and oracles, agent/pipeline HTTP, optional `anthropic` provider, P4 scan RAM guard, baseline triage, numpy users |
| `triage/requirements-ml.txt` | `xgboost==3.2.0`, `torch==2.15.0` (CPU wheel, `--extra-index-url https://download.pytorch.org/whl/cpu`), `torch_geometric==2.8.1`, `pyarrow==26.0.1` | P4.3 rankers (C1 XGBoost, C2 GNN), `pipeline/select_generated.py`, tests/ml; pyarrow only for the P4.1 corpus build (`data/p4_corpus.py`) |

Every direct third-party import (AST scan of agent/, verification/, evidence/, pipeline/, data/, triage/, auditor/,
schemas/, dashboard/, eval/, exploits/, tests/, tools/, including imports inside functions) is declared in one of
the two files. `python tools/check_requirements.py` prints the import -> distribution table and exits 1 on an
undeclared package; `tests/pipeline/test_requirements.py` runs the same check. Pins are the versions of the working
venv (`uv pip freeze`, 80 packages; pyarrow from the corpus tool env). Transitive packages (web3, networkx, scipy,
the other eth-* packages, ...) are not pinned: a fresh install on 2026-12-17 resolved newer patch/minor versions of
about 40 of them and still passed every CPU suite ([requirements-handoff.md](member1/requirements-handoff.md)).

## 3. Measured on the development machine (2026-12-16)

| item | value | command |
|---|---|---|
| OS | Windows 11 Home, build 10.0.26300 (`platform`: `Windows-10-10.0.26300-SP0`) | `python -c "import platform; print(platform.platform())"` |
| CPU | Intel Core Ultra 9 275HX, 24 logical cores | `Get-CimInstance Win32_Processor`, `os.cpu_count()` |
| RAM | 33,752,997,888 bytes (31.4 GiB; [p4-corpus-handoff.md](member1/p4-corpus-handoff.md) also reports 31.4 GB) | `Get-CimInstance Win32_ComputerSystem` |
| GPU | NVIDIA GeForce RTX 5070 Laptop GPU (8 GB VRAM per [e2e-runner-handoff.md](member1/e2e-runner-handoff.md)) and Intel Graphics | `Get-CimInstance Win32_VideoController` |
| Python | 3.11.15 | `python --version` |
| forge / anvil / cast | 1.8.1, commit `982849d3140c01fd3b72905759581a132df7aa98` | `forge --version`, `anvil --version` |
| solc 0.8.28 (host) | `0.8.28+commit.7893614a.Windows.msvc` | `toolchain.versions()` |
| Slither (host) | 0.11.6 | `python -m slither --version` |
| crytic-compile | 0.4.2 | `importlib.metadata` |
| xgboost / torch / torch_geometric / scikit-learn | 3.2.0 / 2.15.0+cpu / 2.8.1 / 1.9.0 | import and print `__version__` |
| Ollama client | 0.40.22 (the e2e handoff recorded server 0.40.21 on 2026-12-10) | `ollama --version` |
| Docker | client 29.10.1 (engine not started for this check) | `docker --version` |

## 4. Smoke tests

All commands from the repository root with the venv active and Foundry on PATH
(`export PATH="$HOME/.foundry/bin:$PWD/.venv/Scripts:$PATH"` in Git Bash). "Not run here" means the command needs
Docker or Ollama, which were not started for this check.

| # | tool | command | result (2026-12-16, host mode) |
|---|---|---|---|
| 1 | pins | `python -c "from verification import toolchain as t; print(t.versions()); t.require_pinned()"` | `{'solc': '0.8.28+commit.7893614a.Windows.msvc', 'anvil': 'anvil Version: 1.8.1', 'forge': 'forge Version: 1.8.1', 'cast': 'cast Version: 1.8.1'}`; `require_pinned` OK; `unavailable_reason()` = None |
| 2 | solc set | `python -c "from verification.toolchain import pinned_versions, solc_bin; [solc_bin(v) for v in pinned_versions()]"` | all 10 pinned host binaries present, sha256 equal to the pin |
| 3 | solc compile | `<svm dir>/0.8.28/solc-0.8.28 --bin verification/fixtures/Vault.sol` (svm dir on Windows: `%APPDATA%\svm`) | exit 0, `======= verification/fixtures/Vault.sol:Vault ======= Binary: ...` |
| 4 | Slither parse | `python -m slither verification/fixtures/Vault.sol --solc <solc 0.8.28 path> --json artifacts/smoke-slither.json` | JSON `success: true`, `error: null`; detectors `reentrancy-eth` 1, `low-level-calls` 1; log ends `verification/fixtures/Vault.sol analyzed (1 contracts with 102 detectors), 2 result(s) found`. The process exit code was 127 with results present (not investigated; `agent.scan` reads the JSON, not the exit code) |
| 5 | forge test + anvil (route A + two fresh route B replays) | `AMASCA_ISOLATION=host python -m verification.run --recipe verification/recipes/reentrancy-faulty.json --proposal verification/reference/reentrancy-drain.json --run-id repro-smoke-reentrancy` | `COMPLETED / CONFIRMED / PROPERTY_VIOLATION_REPLAYED`, manifest `valid: true`, `wall_time_ms` 25,799; `python -m evidence.validate <attempt dir>` -> `VALID`; the AttemptResult passes `validate_proposal` |
| 5b | same, patched fixture | `... --recipe verification/recipes/reentrancy-patched.json ... --run-id repro-smoke-reentrancy-patched` | `COMPLETED / UNCONFIRMED / NO_VIOLATION_ESTABLISHED`, manifest `valid: true`, `wall_time_ms` 25,757 |
| 6 | trusted-set lock | `python -m verification.lock --check` | `LOCK OK` |
| 7 | Docker isolation | `docker info`; `docker image inspect <FOUNDRY_IMAGE>`; then the command of row 5 with `AMASCA_ISOLATION=container` | not run here (Docker not started). Last recorded container runs: tests/agents `Ran 62 tests ... OK (skipped=1)` in container mode ([verifier-labels-handoff.md](member1/verifier-labels-handoff.md)) |
| 8 | Slither image | `docker build -t amasca/slither:0.11.6 -f agent/docker/slither.Dockerfile agent/docker`; `docker image inspect amasca/slither:0.11.6 --format "{{.Id}}"` must print the pinned id | not run here. A rebuild can give a different image id (pip resolves at build time); then `agent.scan` falls back to host Slither and records why |
| 9 | Ollama | `ollama pull qwen2.5-coder:14b`; `curl http://127.0.0.1:11434/api/generate -d '{"model":"qwen2.5-coder:14b","prompt":"","keep_alive":"30m"}'` | not run here. The pipeline's own `warmup` stage does this load and records it ([e2e-runner-handoff.md](member1/e2e-runner-handoff.md): one load in 18.3 s, 14B split 43 % / 57 % CPU / GPU on 8 GB VRAM) |

Mythril is not part of the toolchain on `main`: the bounded Mythril adapter is planned / in review on another
branch (P2.1 in [status.md](status.md)) and has not been smoke-tested.

## 5. Rules that protect the pins

- **Trusted files are LF only.** The trusted verifier files (`verification/trusted_set.py` `TRUSTED_CODE`, oracles,
  recipes, fixtures, `solc_pins.json`) are hashed byte for byte into `verification/trusted_set.lock.json`.
  `verification/.gitattributes` and `evidence/.gitattributes` keep them `eol=lf` (check with `git check-attr eol <file>`). Never write them with Python `write_text` on Windows (it writes CRLF) or an
  editor that converts line endings: the lock check then fails and every attempt ends INFRA_ERROR
  ([status.md](status.md), resume notes). Run `python -m verification.lock --check` on every fresh checkout.
- **`python -m verification.solc_fetch` rewrites `verification/solc_pins.json`** (a trusted file) with the hashes it
  measured. On the Windows machine the pins were written on, the rewrite is identical. On another platform the
  host-binary entry differs (the code keys the host entry by `windows-amd64` / `linux-amd64`), so check
  `git diff verification/solc_pins.json` and `lock --check` after fetching; a changed pin file invalidates the lock
  and older run evidence.
- Editing any trusted file needs `python -m verification.lock --write` deliberately, and invalidates older run
  evidence against the lock.
