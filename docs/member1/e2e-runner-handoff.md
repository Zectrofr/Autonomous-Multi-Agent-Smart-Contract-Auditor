# End-to-end runner: handoff (branch `blockchain/e2e-runner`)

From `main` at `800899e`. New package `pipeline/` (Member 1). It runs the full pipeline on one contract and writes one report.

## Command
```
AMASCA_ISOLATION=container python -m pipeline.run --contract PATH [--top-k 5] [--run-id ID] \
    [--provider ollama] [--model qwen2.5-coder:7b] [--max-tries 3] [--time-s 180] [--solc V] [--xgb-dir DIR]
```
Outputs: `artifacts/<run_id>/report.md` and `report.json`, plus components `scan/`, `features/`, `ranking/`, `jobs/`,
`agent/`, `verification/`, `pipeline/`, `report/` (agent report entries + commitments), `registry/`, `export/`.

## Stages (each timed; status ok / failed / timeout / skipped)
| stage | what | reuses |
|---|---|---|
| source | sha256 of the contract bytes; approved targets joined by that hash; solc from the matching recipe's pin (else `--solc` / default) | `agent.targets` |
| scan | Slither (pinned image in container mode, pinned solc), raw JSON kept in `scan/slither.stdout.json`; Finding records (schema 0.1.0-proposal, `scan/findings.shared.jsonl`, checked with `schemas.proposal_validation.validate_proposal`); recipe-declared case seeds added only for targets with the same source sha256 | `agent.scan` (`_run_slither`, `_anchor`, `CATEGORY`, `build_id`) |
| features | `triage.features.base_features` per Finding -> `features/features.jsonl` | `triage/features.py` |
| rank | trained XGBoost ranker (`artifacts/*/ranking-xgb/model-seed0.json` + `report.json`, or `--xgb-dir`) if one exists, else the scanner-severity baseline from `triage.ml_data.baseline_scores`; the one used is named in the report | `triage` |
| select | top-k: the k best-ranked findings with an approved target (source sha256 + category) become jobs, one per target; no target -> UNSUPPORTED_TARGET, beyond k or duplicate target -> NOT_SCHEDULED; RankedCandidate records (`ranking/candidates.shared.jsonl`, validated) | `agent.targets.index/match` |
| agent | bounded check-sequence agent; every try goes through the independent verifier (route A + two fresh route B replays) | `agent.bounded.run_job` |
| evidence | report entries, signed local AuditRegistry commitment (`registry/`), re-verification | `agent.report` |
| export | `export/attempts.jsonl` + `index.json`; each AttemptResult checked against the proposal schema | `evidence.export` |
| report | `report.md` / `report.json` with stage timings | new |

Integrity: a stage that raises or times out is recorded as `failed` / `timeout` with an "unknown" note and the stages
that depend on it are `skipped`; a job whose stage crashes gets a null-verdict AttemptResult (TIMEOUT /
TIME_BUDGET_EXCEEDED or INFRA_ERROR / ENVIRONMENT_FAILURE), never a negative. A scanner failure is unknown, not
zero findings. Joins are by source sha256 + category only.

Note: `agent/run_agent.py` is retired on main (it exits 2 and points to the P3 pipeline), so the agent stage uses
its successor `agent.bounded.run_job`. The scan stage reuses `agent.scan` (see the correction in the update below).

## Real demo (container mode, 2026-12-10)
Contracts: `verification/cases/sb-multiowned/faulty.sol` (case `sb-multiowned.faulty`, AUTO_VALIDATED) and
`patched.sol` (`sb-multiowned.patched`, AUTO_VALIDATED). Both joined to their recipe by source sha256; solc 0.4.23
from the recipe pin. Ranker used: **fallback-baseline** (`baseline:scanner-severity (triage.ml_data.baseline_scores)`).
No trained XGBoost ranker exists (no verified labels yet). Top-k 5, max 3 tries per job.

Slither on each file gave 4 findings (2 solc-version, 2 naming-convention). None has an approved target, so all are
UNSUPPORTED_TARGET (no verdict). The only testable finding is the case seed for access-control (rank 5).

| run | model | tries | outcome |
|---|---|---|---|
| `e2e-multiowned-faulty` | qwen2.5-coder:7b | t1-t3 COMPLETED / UNCONFIRMED / NO_VIOLATION_ESTABLISHED (oracle: owner and actor roles unchanged, target balance did not drop) | **UNCONFIRMED** (expected CONFIRMED: not reached) |
| `e2e-multiowned-patched` | qwen2.5-coder:7b | t1-t3 COMPLETED / UNCONFIRMED / NO_VIOLATION_ESTABLISHED | **UNCONFIRMED / NO_VIOLATION_ESTABLISHED** (as expected) |
| `e2e-multiowned-faulty-14b` (one extra run) | qwen2.5-coder:14b | t1 INFRA_ERROR / ENVIRONMENT_FAILURE (Ollama HTTP 500: llama-server terminated, exit 0xc0000409, "CUDA error: shared object initialization failed"; no proposal, not counted as a try); t2 COMPLETED / CONFIRMED / PROPERTY_VIOLATION_REPLAYED (2 fresh Anvil replays agree; actor gained the owner role, target dropped 0.01 ether) | **CONFIRMED** |

The 7B model did not produce a violating check sequence for the faulty contract in 3 tries. That is an honest
non-confirmation, not a safety claim. The 14B run is one extra run, because the auto-validation seed runs used 14B. The
patched contract was run with 7B only. There was **no 14B patched run**.

Each run: registry 1 record, `verify` ok=True; AttemptResult schema check 5/5 ok. The CONFIRMED bundle
(`verification/job-005-sb-multiowned.faulty.t2`) passes `python -m evidence.validate`: VALID.

Time per stage (ms, from each `report.json`):

| stage | faulty 7B | patched 7B | faulty 14B |
|---|---|---|---|
| source | 13 | 10 | 19 |
| scan (compile + Slither) | 4,709 | 1,854 | 4,453 |
| features | 2 | 1 | 3 |
| rank | 2 | 1 | 2 |
| select | 6 | 1 | 7 |
| agent (total) | 78,770 | 84,915 | 101,316 |
| - of which verifier | 50,809 | 63,236 | 19,744 |
| - agent excl. verifier (LLM etc.) | 27,941 | 21,673 | 81,548 |
| evidence (report + registry + verify) | 6,285 | 11,314 | 11,037 |
| export | 23 | 51 | 92 |
| report | 3 | 3 | 5 |
| LLM calls / tokens | 3 / 4,751 | 3 / 4,757 | 2 / 1,564 |

Artifacts copied to `C:/MajorProject/AMASCA/artifacts/e2e-multiowned-{faulty,patched,faulty-14b}/` (gitignored).

## Tests (real output, `.venv` Python 3.11)
- `tests/pipeline/test_e2e_runner.py` (new, 7 tests, stubs for scan / jobs / registry, no Docker, no LLM). They check
  stage order, Finding / RankedCandidate / AttemptResult records against `validate_proposal`, top-k (the budget is
  spent only on testable findings), the fallback ranker label, timeout / crash jobs ending as unknown (null verdict,
  FAILED), a scan crash skipping the stages after it, a scanner timeout counted as unknown, and a refused reused run id.
  `python -m unittest discover -s tests/pipeline` -> `Ran 7 tests ... OK`.
- `tests/agents` (container mode, `AMASCA_REQUIRE_TOOLCHAIN=1`): `Ran 62 tests in 399.963s` `OK (skipped=1)`.
- `python -m verification.lock --check`: `LOCK OK`.
- `tests/blockchain` was not re-run: no file under verification/, contracts/ or evidence/ changed.

## Limitations
- The verifier's `attempt_result.json` stores `evidence_manifest_ref` as an object ({path, sha256, valid, errors}).
  The proposal schema has a string, so the runner's schema check uses its `path`. This divergence is older than this
  branch and should be settled in `docs/interfaces.md`.
- The XGBoost path (`--xgb-dir`) is written but never exercised: no trained model exists. It uses seed 0 only.
- Slither raised no access-control finding on sb-multiowned. The job came from the recipe-declared case seed (as in
  the P3/P5 demos). A contract with no approved target therefore only ever gets UNSUPPORTED_TARGET results.
- The case seed has no scanner impact, so the severity baseline ranks it last (-11). Top-k spends its budget only on
  findings that have a target, so the seed is still selected.
- The pipeline uses `agent.scan`, not `data/p4_scan.py` (that file is not on main yet).

## Next
- Switch the scan stage to the stable `data/p4_scan` compile / Slither / findings helpers once they are on main.
- Once verified labels exist, train the C1 ranker and re-run with `--xgb-dir`.
- Run a 14B patched demo, and repeat the 7B faulty run with more seeds, to measure the model effect.

## Update (branch `blockchain/e2e-defaults`): 14B default, model warm-up, demo pair

### Defaults
- `pipeline.run` now uses **`qwen2.5-coder:14b`** by default for the Ollama provider (`DEFAULT_OLLAMA_MODEL`);
  7B only with `--model qwen2.5-coder:7b`. The `anthropic` provider still has no default model.
- New stage **`warmup`** between `select` and `agent` (skipped when there is no agent job). Stage list:
  source, scan, features, rank, select, warmup, agent, evidence, export, report.

### INFRA_ERROR in the earlier 14B run: cause and fix
Cause (Ollama 0.40.21 `server.log`, 2026-12-10 04:54-04:55): the 7B model was still resident (`available="2.2 GiB"`
of 7.9 GiB VRAM). Ollama evicted it to load the 14B model (predicted 9.9 GiB, so 28/49 layers on the GPU). About
5 s after the eviction, the new llama-server crashed during its warm-up pass in the CUDA flash-attention kernel
(`CUDA error: shared object initialization failed`, `ggml_cuda_flash_attn_ext_mma_f16_case`), exit 0xc0000409, and
the agent's first `/api/chat` got HTTP 500. The next load (same settings, 5 s later) worked. So it is a transient
first-load failure right after an eviction (RTX 5070 Laptop, 8 GB), not a model or prompt problem.

Fix (`pipeline/stages.py: ollama_warmup`): before the first job the runner unloads any other resident model
(`keep_alive: 0`), then loads the agent model with `/api/generate` (empty prompt, `keep_alive: 30m`, the
provider's `num_ctx` 8192 so the first agent call does not reload it). A failed load is retried once after 5 s.
Every request (HTTP code, ms, error text), the unloaded models and the `/api/ps` GPU/CPU split are written to the
`warmup` stage record in `report.json`. Two failed loads make the stage `failed`; the agent stage still runs and
each LLM failure there stays INFRA_ERROR (never a negative). No per-call retry was added inside the agent:
`agent.bounded` already records an LLM HTTP 500 as an INFRA_ERROR try that does not count, and goes on.

Check: before the first demo run the 7B model was loaded on purpose (`100% GPU`, the earlier condition). The
warm-up unloaded it and loaded 14B in **1 request** (HTTP 200, 18.3 s). No INFRA_ERROR in any of the 4 runs.

### Demo pair, 14B, container mode (2026-12-10, run one after another, BelowNormal priority)
Ollama placement during every run (`ollama ps` sampled every 15 s, and `/api/ps` in each report):
`qwen2.5-coder:14b 10 GB 43%/57% CPU/GPU, context 8192` (6.16 of 10.8 GB in VRAM). So the model ran split over
GPU and CPU, not fully on the GPU.

| run | contract (case, review status) | tries | outcome |
|---|---|---|---|
| `e2e14-multiowned-faulty` | sb-multiowned faulty (AUTO_VALIDATED) | t1 COMPLETED / CONFIRMED / PROPERTY_VIOLATION_REPLAYED | **CONFIRMED** (as expected) |
| `e2e14-multiowned-patched` | sb-multiowned patched (AUTO_VALIDATED) | t1-t3 COMPLETED / UNCONFIRMED / NO_VIOLATION_ESTABLISHED | **UNCONFIRMED / NO_VIOLATION_ESTABLISHED** (as expected) |
| `e2e14-unprotected0-faulty` | sb-unprotected0 faulty (AUTO_VALIDATED) | t1 COMPLETED / CONFIRMED / PROPERTY_VIOLATION_REPLAYED | **CONFIRMED** (as expected) |
| `e2e14-unprotected0-patched` | sb-unprotected0 patched (AUTO_VALIDATED) | t1-t3 COMPLETED / UNCONFIRMED / NO_VIOLATION_ESTABLISHED | **UNCONFIRMED / NO_VIOLATION_ESTABLISHED** (as expected) |

All other findings (Slither solc-version / naming-convention; 4 per file, 5 on unprotected0 patched) have no
approved target: UNSUPPORTED_TARGET, no verdict. Every run: registry 1 record, `verify` ok=True; AttemptResult schema
check 5/5, 5/5, 5/5, 6/6 ok. Both CONFIRMED bundles (`verification/job-005-sb-multiowned.faulty.t1`,
`verification/job-005-sb-unprotected0.faulty.t1`) pass `python -m evidence.validate`: VALID. The patched results
are honest non-confirmations within 3 tries, not safety claims.

Time per stage (ms, from each `report.json`):

| stage | multiowned faulty | multiowned patched | unprotected0 faulty | unprotected0 patched |
|---|---|---|---|---|
| source | 18 | 18 | 10 | 16 |
| scan (compile + Slither) | 25,360 | 5,027 | 2,825 | 2,677 |
| features | 4 | 4 | 4 | 3 |
| rank | 5 | 5 | 4 | 5 |
| select | 9 | 10 | 7 | 9 |
| warmup | 24,669 (unload 7B + load 14B 18,282) | 6,421 (load 2,093, already resident) | 6,309 (2,064) | 6,334 (2,051) |
| agent (total) | 71,038 | 161,539 | 29,715 | 148,192 |
| - of which verifier | 29,561 | 79,087 | 14,206 | 103,387 |
| - agent excl. verifier (LLM etc.) | 41,453 | 82,428 | 15,488 | 44,781 |
| evidence (report + registry + verify) | 16,288 | 7,108 | 9,510 | 20,705 |
| export | 95 | 39 | 27 | 55 |
| report | 10 | 9 | 19 | 9 |
| LLM calls / tokens | 1 / 1,564 | 3 / 4,668 | 1 / 1,278 | 3 / 4,043 |

The first scan (25.4 s) includes a cold container start. About 4 s of each warm-up stage is outside the load request
(the `/api/ps` calls, the 7B unload in run 1, client start-up); it was not broken down further.

Artifacts copied to `C:/MajorProject/AMASCA/artifacts/e2e14-{multiowned,unprotected0}-{faulty,patched}/`
(gitignored); the `ollama ps` samples are in `e2e14-multiowned-faulty/ollama-ps-samples.log`.

### Scanner: correction to the earlier note
The earlier note said `data/p4_scan.py` is not on main. It is (PR #29 and #31 merged). The pipeline still uses
`agent.scan` (`_run_slither` in the pinned container image, pinned solc, raw JSON kept). `data/p4_scan.py` is the
corpus-scale host scanner (work list from the P4 scan sets and corpus index, worker pool, supervisor); its
`_compile` / `_findings` / `scan_one` helpers take corpus items, so switching the single-contract stage to them is
not a one-line change. Left as a next step.

### Tests (real output, `.venv` Python 3.11)
- `python -m unittest discover -s tests/pipeline` -> `Ran 12 tests in 0.369s` `OK` (5 new: 14B default / explicit 7B
  / anthropic no default; warm-up unloads another model, retries once after HTTP 500, records the GPU/CPU split and
  num_ctx; two failed loads raise; non-Ollama provider is a no-op; a failed warm-up does not skip or decide the job;
  warm-up skipped when there is no job).
- `tests/agents` (container mode, `AMASCA_REQUIRE_TOOLCHAIN=1`): `Ran 62 tests in 423.365s` `OK (skipped=1)`
- No file under verification/, contracts/ or evidence/ changed, so `verification.lock --check` and tests/blockchain
  were not re-run.

### Limitations
- One run per contract (seed 7): the 14B CONFIRMED on t1 twice is not a rate estimate.
- The warm-up fix was checked once against the earlier condition (7B resident); the CUDA crash itself was not
  reproduced in this run, so the retry path is covered by the unit test only.
- 14B does not fit the 8 GB GPU at num_ctx 8192 (43% CPU), so LLM calls are slower than a full-GPU model.

### Next
- Switch the scan stage to `data/p4_scan` helpers (single-contract entry point needed).
- Once verified labels exist, train the C1 ranker and re-run with `--xgb-dir`.
- More seeds per contract for 7B vs 14B rates.

## Note (P4.3c, trained ranker)
`rank` now uses the trained C1 model from the latest `artifacts/models/*/manifest.json` with a `pipeline_model`
(rule and features in `docs/member1/p43-first-training-handoff.md`). With no manifest, the severity baseline is used.
`--xgb-dir` takes a manifest or its directory. One demo run, `e2e-multiowned-faulty-14b-xgb` (14B, container), was
ranked by `xgboost-ranker:v1 (p43c-first-20261210/unmatched_as_0/seed0)`. The case seed was rank 1. Result: CONFIRMED /
PROPERTY_VIOLATION_REPLAYED in 1 try.
