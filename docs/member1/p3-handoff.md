# P3 handoff: the complete small pipeline

Member 1 (Blockchain & Verification Lead), branch `agents/p3-bounded-agent` (from `main` at `1e09ded`), 2026-12-07.
Scope: P3.1–P3.3 (spec p.13). Pushed for review, not merged.

## Commits

| commit | content |
|---|---|
| `718b883` | `run_attempt` takes the scanner finding id, a caller-chosen attempt id, generator metadata and token count; trusted-set lock regenerated for the edited `attempt.py` |
| `3b64297` | P3.1: scan adapter, approved-target catalog, named heuristic, shared records, durable job state machine, unit tests |
| `0a6426d` | P3.2: model providers, bounded agent, pipeline, gate tests on real Anvil and forge |
| `65a66b7` | Local append-only `AuditRegistry` contract and Python client |
| `13e963a` | P3.3: report, registry commitment and verification, single demo command, minimal results view |
| `c12d56c` | Retire the prototype loop that labelled a passing forge test as confirmed |
| (this doc) | handoff, `agent/README.md`, backlog items B3-1..B3-7 |

## Files

```
agent/      records.py targets.py scan.py heuristic.py jobs.py          P3.1
            providers.py bounded.py pipeline.py                         P3.2
            report.py demo.py app.py                                    P3.3
            run_agent.py (entry point retired), README.md (rewritten)
contracts/  AuditRegistry.sol, registry.py, __init__.py                 P3.3
verification/attempt.py, verification/trusted_set.lock.json             P3.2 hooks
tests/agents/ support.py, test_p31_jobs.py (17), test_p32_agent.py (10), test_p33_report.py (7)
docs/member1/p3-handoff.md, docs/backlog.md
```

Only Member 1 folders were edited. `auditor/` (Member 2) is not modified; the scan adapter calls Slither directly with the pinned solc.

## Commands

```bash
python -m agent.demo --run-id <id> --provider ollama          # scan → rank → agent → verify → report → registry → verify
AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/agents -v
AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/blockchain -v
```

## Gate status

| step | gate (spec p.13) | status | evidence |
|---|---|---|---|
| P3.1 | Typed durable state machine: job ids, timeouts, retries, cancellation, resource accounting | met | `jobs.py`; `test_p31_jobs.StateMachine` (8), `test_p32_agent.RetryAndResume` (3), `Timeout` |
| P3.1 | Named scanner-based heuristic, not called ML | met | `heuristic:slither-impact-confidence-v1`, `Heuristic` tests |
| P3.1 | Mock provider + real/local adapter | met | `MockProvider`, `OllamaProvider`, `AnthropicProvider` |
| P3.1 | Jobs survive retry without duplicating outcomes | met | `test_infra_failure_retries_without_duplicate_outcome`, `test_crash_after_verification_adopts_result`, pipeline re-run test |
| P3.1 | Untested findings remain visible | met | `Planning.test_every_finding_stays_visible`, `Pipeline.test_seed_pipeline_keeps_untested_visible`; real run rows #4, #6–#12 |
| P3.2 | Fixed attempt / token / time limits; setup and oracle immutable; only permitted operations | met | `bounded.py` budgets; proposals go through the unchanged P1 verifier and lock |
| P3.2 | Success, unresolved, timeout and rejected proposals exercised | met | `Success` (2), `Unresolved` (2), `Timeout`, `Rejected` |
| P3.2 | Only independent replay can confirm | met | model text claiming CONFIRMED is ignored (`test_model_claims_are_ignored_and_feedback_flows`); patched control stays UNCONFIRMED |
| P3.2 | Model version, prompt, attempts and actual resource use recorded | met | manifest `generator` (provider, model id, Ollama digest, prompt sha256, response sha256, token method), `agent/<job>/t<n>/prompt.json`, job `resources` |
| P3.3 | Upload / status / evidence view; exportable report separating predictions from verdicts | met (minimal) | `agent/app.py`; `report.json` / `report.md` |
| P3.3 | Authorized append-only local AuditRegistry, canonical hashes, scoped target identity | met | `contracts/AuditRegistry.sol`; `RegistryRules` |
| P3.3 | Altered-artifact mismatch and supersession tested | met | `ReportAndRegistry` (changed evidence, manifest, report verdict, missing manifest, supersession) |
| P3.3 | Single end-to-end demo command | met | `python -m agent.demo` |

Test runs on 2026-12-07 (Windows 11, Python 3.11.15, Foundry 1.8.1, solc 0.8.28):
- `tests/agents`: 27 tests OK (P3.1 + P3.2, 115 s), then P3.3: 7 tests OK (65 s).
- `tests/blockchain`: 93 tests OK (232 s) after the `attempt.py` change.

## Real bounded-agent run (local model)

`python -m agent.demo --run-id p3-ollama-20261207 --provider ollama --max-jobs 4 --max-tries 3 --time-s 900`
Model `qwen2.5-coder:7b` (Ollama 0.40.21, digest `sha256:dae161e2…`), temperature 0.2, seed 7. Slither 0.11.6 on the four fixtures plus four fixture seeds = 12 findings.

| rank | finding | source | outcome | tries |
|---|---|---|---|---|
| 1 | Vault.withdraw (reentrancy-eth) | slither | REJECTED / POLICY_REJECTED | 3 |
| 2 | Wallet.setOwner (access-control) | fixture-seed | **CONFIRMED** / PROPERTY_VIOLATION_REPLAYED | 1 |
| 3 | WalletPatched.setOwner | fixture-seed | UNCONFIRMED / NO_VIOLATION_ESTABLISHED | 3 |
| 4 | Vault.withdraw | fixture-seed | NOT_TESTED / NOT_SCHEDULED (same target and property as #1) | 0 |
| 5 | VaultPatched.withdraw | fixture-seed | UNCONFIRMED / NO_VIOLATION_ESTABLISHED | 3 |
| 6–12 | missing-zero-check, events-access, low-level-calls | slither | UNSUPPORTED / UNSUPPORTED_TARGET (no property covers them) | 0 |

Totals: 10 model calls, 9,513 prompt + 2,467 completion tokens (backend-reported), 274 s job wall time, of which 135 s in the verifier. Registry records 1–4 committed; `verify` OK.

What this does and does not show:
- The local model produced a correct takeover sequence for the faulty Wallet on its first try, and it was confirmed only by the oracle plus two fresh replays.
- On the faulty Vault the model failed all three tries the same way: it wrote `attack($victim)` as a function signature, and the verifier rejected it each time. The feedback reached the prompt, but the model repeated the mistake. That outcome is a null verdict, not a negative.
- The patched controls were never confirmed. The patched-Vault tries were plain `deposit`/`withdraw` calls, with no re-entrant helper, so they were weak attempts and say nothing about safety. UNCONFIRMED is not a negative label.
- Slither does not flag the Wallet access-control defect. It reports only `missing-zero-check` on `setOwner`, so that finding reaches the agent only through the fixture seed.
- Inference ran mostly on CPU (about 1% GPU utilisation). Timing figures are from this machine only.

## Design notes

- Join rule: a finding is testable only if its source sha256 and category match an approved recipe (`targets.py`). Names are never used. A same-named contract with different bytes is unsupported (test `test_join_is_by_content_not_name`).
- One job per approved case. A lower-ranked finding on the same case is recorded as NOT_SCHEDULED, with a pointer to the finding that covers it.
- Resume: try ids are `<job>.t<n>`. A finished attempt directory is adopted; a saved model answer (`completion.json`) is reused; an interrupted attempt directory is renamed `*.interrupted-<ts>` and kept. Job files are written atomically, and every write re-reads the file first so a concurrent cancel is never lost.
- Infrastructure failures (provider unreachable, verifier ENVIRONMENT_FAILURE) send the job back to PENDING, up to `max_retries` (2). Model timeouts end the job with TIMEOUT / TIME_BUDGET_EXCEEDED.
- Registry record: `targetId` = sha256 over {source_id, runtime code sha256, property, environment_id, actor model sha256}. The record also stores the runtime code hash, the manifest sha256, the report entry sha256 and the verdict. A second record for the same issuer and target must name the current latest record (explicit supersession), otherwise the commit reverts. Revocation is a separate flag; record content never changes. Receipts are kept in `report/commitments.json`, outside the hashed report.
- Verify re-reads every file: manifest hash vs report vs registry, report entry hash vs registry, target id, verdict, issuer, and a fresh `evidence.validate` of each bundle that was valid when the report was built.

## Limitations

- Workers still run as host processes, not isolated containers (B1-1, B3-3). Docker is installed but its engine is not running.
- The registry uses Anvil dev accounts and saves its state through `anvil_dumpState` (B3-2).
- The minimal view uses the Python standard library and is a placeholder for the TypeScript frontend (B3-1). Uploads are scanned only (B3-7).
- `artifacts/` is not in the root `.gitignore`, which is a shared file. Proposed to Member 2.
- The `0.1.0-proposal` record schema still needs joint approval. `Finding` / `RankedCandidate` follow it exactly, and extra details sit inside nested values.

## What Member 2 needs

- `agent/scan.py` and `agent/heuristic.py` are temporary P3 stopgap adapters, to be replaced by Member 2's scanner (`auditor/`) and ranker (`triage/`) through the shared `Finding` / `RankedCandidate` records. The pipeline consumes only those records, so swapping them in touches no job, agent or verifier code.
- Joint approval of the `0.1.0-proposal` records, and `artifacts/` in the root `.gitignore`.

## Next

- Review and merge this branch, then run `agent.demo` from a clean clone.
- Member 2: their P2 scanner and ranker can replace `agent/scan.py` and `agent/heuristic.py` behind the same records. Decide the frontend stack together with them.
- Container isolation for workers once the Docker engine is running.
