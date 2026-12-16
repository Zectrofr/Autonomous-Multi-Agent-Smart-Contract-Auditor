# Reproducing AMASCA from a fresh clone

Guide deliverable P8.2 (reproduction part). Steps for Windows 11 (the development platform), with the Linux
equivalent where it is obvious. **Status:** the steps were written from the code and the handoffs and checked on
the development machine (2026-12-16, branch `blockchain/repro-docs`); a clean-clone run on another machine by the
other member is still open (P8.2 in [status.md](status.md), backlog B1-7). Pinned versions: [toolchain.md](toolchain.md).
Record formats: [interfaces.md](interfaces.md).

## 0. What you need, and what is external

| dependency | needed for | external? | notes |
|---|---|---|---|
| Python 3.11 + packages | everything | PyPI (one-time) | section 1 |
| Pinned solc set (10 versions) | compile, scan, verify | `binaries.soliditylang.org` (one-time; sha256-checked) | section 2 |
| Foundry 1.8.1 (forge, anvil, cast) | verifier routes A / B | GitHub release (one-time) | section 3 |
| Docker Desktop + pinned images | container isolation (`AMASCA_ISOLATION=container`) | registry pulls by digest (one-time) | optional: `host` mode works without it but is recorded as not isolated |
| Ollama + `qwen2.5-coder:14b` | the check-sequence agent (`pipeline.run`, `pipeline.batch`) | model download (one-time); runs locally | not needed for the offline verifier demo or the unit tests |
| Corpus directory (`C:/MajorProject/corpus`) | corpus scan, funnel, training, retrain | public datasets, downloaded by `data/p4_download.py` | not in the repository (size and provenance: [p4-corpus-handoff.md](member1/p4-corpus-handoff.md)) |
| Archive RPC | X1 only (planned after P7) | yes | the X1 harness refuses to start without one ([x1-prep-handoff.md](member1/x1-prep-handoff.md)) |
| Testnet access | X2 only (planned after P7) | yes | PR #12, not merged |

No live RPC or testnet is used by anything on `main`: all execution is on local Anvil / Forge.

## 1. Clone and Python environment

```powershell
git clone <repository url> AMASCA
cd AMASCA
py -3.11 -m venv .venv                  # Linux: python3.11 -m venv .venv
.venv\Scripts\activate                  # Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -r triage/requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu
```

The two files declare every package the code imports (checked by `python tools/check_requirements.py`); what
each file is for is in [toolchain.md](toolchain.md) section 2. A fresh install from these two files into an empty
Python 3.11 venv was tested on 2026-12-17: all 118 first-party modules import, and tests/data, tests/ml,
tests/integration, tests/pipeline and `verification.lock --check` pass
([requirements-handoff.md](member1/requirements-handoff.md)). Transitive packages are not pinned.

## 2. Pinned solc set

```powershell
python -m verification.solc_fetch          # fetches every version in verification/solc_pins.json
git diff --stat verification/solc_pins.json   # must be empty
python -m verification.lock --check           # must print LOCK OK
```

`solc_fetch` installs the host binaries through solc-select (0.8.28 through svm, as Foundry does) and downloads the
official linux-amd64 builds for containers into `%LOCALAPPDATA%\amasca\solc\linux-amd64` (Linux:
`~/.cache/amasca/solc/linux-amd64`; override with `AMASCA_SOLC_CACHE`). It **rewrites
`verification/solc_pins.json`**, a trusted file. On Windows the rewrite is identical when the binaries match. On
Linux the host entry is keyed `linux-amd64` and the file changes, which breaks the lock: Linux reproduction of the
verifier is untested (Unresolved).

## 3. Foundry 1.8.1

Install Foundry 1.8.1 (with foundryup, selecting version 1.8.1 as `foundryup --help` describes, or from the v1.8.1 release archive). The code looks for
`forge` / `anvil` / `cast` in `AMASCA_FOUNDRY_BIN`, then PATH, then `~/.foundry/bin`. Check:

```bash
forge --version    # forge Version: 1.8.1
anvil --version
python -c "from verification import toolchain as t; t.require_pinned(); print(t.versions())"
```

## 4. Trusted-set lock: first, on every fresh checkout

```bash
python -m verification.lock --check        # LOCK OK
```

The lock hashes the trusted verifier code, oracles, recipes, fixtures, accepted cases and `solc_pins.json` byte for
byte. A difference stops every attempt (INFRA_ERROR, null verdict). **Never write a trusted file with CRLF line
endings** (for example Python `write_text` on Windows, or an editor that converts line endings);
`verification/.gitattributes` and `evidence/.gitattributes` keep them LF in a normal checkout. A deliberate change
needs `python -m verification.lock --write` and invalidates older run evidence.

## 5. Docker Desktop (container isolation)

Start Docker Desktop, then pull the pinned images by digest and build the scanner image:

```bash
docker pull ghcr.io/foundry-rs/foundry@sha256:0c00cb0bda1ab1b91c9a6bf60f4c76c09c1a8870824b6d4718afbabacf6f9a17
docker pull python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
docker build -t amasca/slither:0.11.6 -f agent/docker/slither.Dockerfile agent/docker
```

`AMASCA_ISOLATION=auto` (default) uses containers when the engine answers and the pinned images are present,
otherwise host processes; `container` fails if Docker is unusable; `host` never uses Docker. Every manifest records
the mode. A rebuilt Slither image may get a different image id than the pin in `agent/scan.py`; the scan then runs
host Slither and records why.

## 6. Keystore

Actor and registry transactions are signed with verifier-held keys in a gitignored `.keystore/keys.json`. The keys
are created automatically on first use (`verification/keystore.py`); no manual step is needed. List addresses (never
keys) with `python -m verification.keystore list`. Never commit `.keystore/`.

## 7. Ollama and the agent model

```bash
ollama pull qwen2.5-coder:14b
```

`pipeline.run` warms the model up itself (stage `warmup`: unloads other resident models, loads the agent model with
`keep_alive` 30 min and `num_ctx` 8192, one retry after 5 s) and records the GPU / CPU split. On the development
machine (RTX 5070 Laptop, 8 GB VRAM) the 14B model occupied 10 GB, 43 % / 57 % CPU / GPU, and one load took 18.3 s
([e2e-runner-handoff.md](member1/e2e-runner-handoff.md)). The `mock` provider is for unit tests only; the CLI accepts
`ollama` and the optional `anthropic` backend.

## 8. Offline demo (no model, no Docker needed)

The verifier on the P1 re-entrancy fixture with its reference trigger:

```bash
AMASCA_ISOLATION=host python -m verification.run --recipe verification/recipes/reentrancy-faulty.json \
    --proposal verification/reference/reentrancy-drain.json --run-id demo-offline
python -m evidence.validate artifacts/demo-offline/verification/<attempt_id>
AMASCA_ISOLATION=host python -m verification.run --recipe verification/recipes/reentrancy-patched.json \
    --proposal verification/reference/reentrancy-drain.json --run-id demo-offline-patched
```

Real result on the development machine (2026-12-16, host mode): faulty `COMPLETED / CONFIRMED /
PROPERTY_VIOLATION_REPLAYED`, manifest valid, 25,799 ms, `evidence.validate` -> `VALID`; patched
`COMPLETED / UNCONFIRMED / NO_VIOLATION_ESTABLISHED`, 25,757 ms. PowerShell: set `$env:AMASCA_ISOLATION="host"`
first.

The end-to-end runner without a model is covered by `python -m unittest discover -s tests/pipeline` (stubbed
scan / jobs / registry; real output in [e2e-runner-handoff.md](member1/e2e-runner-handoff.md)). There is no offline
`pipeline.run` command yet (P8.2 next gate).

## 9. One contract through the full pipeline

```bash
AMASCA_ISOLATION=container python -m pipeline.run --contract verification/cases/sb-multiowned/faulty.sol \
    --run-id demo-one --provider ollama --model qwen2.5-coder:14b --seed 7 --time-s 180
```

Output: `artifacts/demo-one/report.md`, `report.json` (stage timings), `export/attempts.jsonl`. On a fresh clone
there is no model registry (`artifacts/models/registry.json`) and no trained model, so the rank stage uses the
scanner-severity baseline and says so in the report; the trained C1 model needs the corpus (section 12).

Measured (container mode, 14B, [e2e-runner-handoff.md](member1/e2e-runner-handoff.md), four runs 2026-12-10): scan
2.7-25.4 s (the 25.4 s includes a cold container start), warm-up 6.3-24.7 s, agent stage 29.7-161.5 s (verifier
14.2-103.4 s of it), evidence (report + registry + verify) 7.1-20.7 s.

## 10. Batch over the accepted targets, then labels

```bash
python -m pipeline.batch --run-id batch-demo --dry-run     # lists targets; writes nothing
AMASCA_ISOLATION=container python -m pipeline.batch --run-id batch-demo --provider ollama \
    --model qwen2.5-coder:14b --seed 7 --time-s 180
python -m evidence.labels show
```

`--dry-run` on 2026-12-16 (this branch): 40 targets would run (4 P1 fixture sides, 6 AUTO_VALIDATED cases x 2
sides, their 12 pinned variants x 2 sides), 102 skipped as unaccepted, matching
[verifier-labels-handoff.md](member1/verifier-labels-handoff.md). The batch is resumable per target and builds the
next immutable label snapshot (`artifacts/labels/v<N>/`) at the end (`--no-labels` skips it; then
`python -m evidence.labels build [--exports DIR ...]`).

## 11. Corpus, scan and funnel (needs the corpus)

Download and index (resume commands in [p4-corpus-handoff.md](member1/p4-corpus-handoff.md)):

```bash
python -m data.p4_download --out C:/MajorProject/corpus ...
python -m data.p4_corpus index ... && python -m data.p4_corpus families && python -m data.p4_corpus splits && python -m data.p4_corpus scanset
python -m data.p4_scan start --workers 16          # detached supervisor; see p42-scan-handoff.md
python -m data.p4_funnel --corpus C:/MajorProject/corpus --out artifacts/p42a-funnel
```

The funnel command and its real output are in [p42-scan-handoff.md](member1/p42-scan-handoff.md) (P4.2a, merged in
PR #45): inventory 776,201 normalised sources, scan set 100,000, compiled 95,136, scanned 94,875, findings 4,054,554.

Measured / estimated cost on the development machine (24 logical cores, 31.4 GB RAM):

| item | value | source |
|---|---|---|
| Scan set (100,000), 16 workers | estimate 115,155 s (about 32.0 h) from the 2,000-source pilot | [p4-corpus-handoff.md](member1/p4-corpus-handoff.md) |
| Scan storage | about 10 GB raw gzip + 1.8 GB results for 100,000 (from a 50-source test) | [p42-scan-handoff.md](member1/p42-scan-handoff.md) |
| Long runs on Windows | launch detached (`data.p4_scan start` / `schedule`) so a closed terminal does not stop them | [p42-scan-handoff.md](member1/p42-scan-handoff.md) |

## 12. Training, retrain, promotion (needs the corpus and the benchmark scan)

```bash
python -m triage.p43_train --run-id <id> --epochs 30 --boot 1000 --seeds 0 1 2
python -m triage.model_registry register-baseline
python -m triage.p5_retrain --run-id <id> --verifier-labels artifacts/labels/v<N> --epochs 30 --boot 1000 --threads 4
python -m triage.model_registry decide --candidate artifacts/models/<id>
python -m triage.model_registry show
```

Measured: first training (C1 + C2, 3 seeds, 4 threads) wall time 3,338 s
([p43-first-training-handoff.md](member1/p43-first-training-handoff.md)); retrain 1,032 s for the `unmatched_as_0`
setting ([p5-retrain-handoff.md](member1/p5-retrain-handoff.md)). CPU only (torch CPU wheel).

## 13. Test suites

```bash
python -m verification.lock --check
python -m unittest discover -s tests/integration
python -m unittest discover -s tests/pipeline
python -m unittest discover -s tests/blockchain   # AMASCA_REQUIRE_TOOLCHAIN=1 turns a missing toolchain into a failure
python -m unittest discover -s tests/agents
python -m unittest discover -s tests/data
python -m unittest discover -s tests/ml
python -m unittest discover -s tests/evaluation
```

Latest recorded results: see [repro-docs-handoff.md](member1/repro-docs-handoff.md) (this branch) and the handoffs
it cites. Use a plain `artifacts/` directory (not a link) when running tests in a git worktree.

## Unresolved for reproduction

- No clean-clone run on a second machine yet (P8.2 gate; B1-7).
- Transitive packages are not pinned (a fresh install resolves newer patch/minor versions; tested OK on 2026-12-17).
- Linux: `solc_fetch` rewrites the trusted pin file (lock mismatch); verifier on Linux untested.
- No offline `pipeline.run` mode (a model is always needed for the agent stage).
- Model and dataset cards and licence notes (P8.2) are not written yet.
