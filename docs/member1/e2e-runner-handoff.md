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
its successor `agent.bounded.run_job`. `data/p4_scan.py` is not on main yet, so the scan stage reuses `agent.scan`
(the container scanner the P3/P5 demos used) instead.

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
