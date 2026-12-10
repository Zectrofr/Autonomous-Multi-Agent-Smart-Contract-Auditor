# Phase-1 completion audit: P0-P8 deliverables against main

Member 1, 2026-12-10. Read-only audit of `main` at `8f61608` (PR #37 merged). No code changed. The P4.2 corpus scan was
running during the audit and was not touched (status read at 15:10: 58,622 / 100,000 done, 55,736 scanned, ETA about 9 h).

Scope: every P0-P8 step deliverable that the implementation guide (pp. 10-18, plus the release checklist on p. 20) needs
for a complete end-to-end version. X1 / X2 and the optional X3-X6 / T3 work are excluded. Status values:

- **done**: the step gate has evidence on main (handoff with real test output, merged PR).
- **partial**: working code on main, but part of the gate is missing.
- **missing**: no implementation of the gate on main.
- **in progress**: running now; the code is merged.

Estimates are focused working days for one person, plus machine time where noted. They are estimates, not measurements.

Owner column: **M1** = Member 1; **M2** = Member 2. **M2 open task** marks the four items already assigned to Member 2:
labels from verifier exports, evaluation report, dashboard v2 and robustness metrics. **Joint** = shared files or a
joint decision.

## Summary

| phase | done | partial | missing | in progress |
|---|---|---|---|---|
| P0 | 0 | 3 | 0 | 0 |
| P1 | 3 | 0 | 0 | 0 |
| P2 | 0 | 3 | 0 | 0 |
| P3 | 3 | 0 | 0 | 0 |
| P4 | 1 | 2 | 0 | 1 |
| P5 | 0 | 1 | 2 | 0 |
| P6 | 0 | 1 | 2 | 0 |
| P7 | 0 | 1 | 2 | 0 |
| P8 | 0 | 0 | 3 | 0 |
| cross-cutting | 0 | 0 | 1 | 0 |

P1 and P3 pass their gates. P4.1 is done. The C1 / C2 models are trained, but only on benchmark labels. P5 onward
needs verifier labels, which do not exist yet (0 verifier label records). The main dependency chain is:
verifier labels (P5.1), then retrain / promote (P5.2), then the frozen four-arm runs (P6.2 / P7.2), then the report
and release (P7.3 / P8).

## Deliverable table

| id | deliverable (guide gate) | status | evidence on main | what is needed | estimate | owner |
|---|---|---|---|---|---|---|
| P0.1 | `docs/scope.md`, requirement-to-implementation matrix, trust-and-assumptions model, verdict semantics, T0/T1/T2 definitions | partial | `docs/member2/requirements-matrix.md` (2026-12-03, now out of date); trust boundary in `docs/member1/p1.1-handoff.md` | Write `docs/scope.md` with the matrix (capability → phase → owner → artifact), a trust-and-assumptions section (hardware, actor model, RPC / testnet constraints) and the tier definitions. Refresh the matrix from this audit. | 1 d | Joint |
| P0.2 | Reproducible toolchain: pinned versions, three smoke operations, failures recorded | partial | `verification/toolchain.py`, `verification/solc_pins.json`, `verification/solc_fetch.py`, pinned container digests in `verification/sandbox.py`, `requirements.txt`, `triage/requirements-ml.txt` (PR #3, #6, #25) | A single toolchain report: OS / CPU / RAM / GPU, versions that passed the smoke tests, one command that repeats compile + forge test + scanner parse. Mythril was never smoke-tested (see P2.1). | 0.5 d | M1 |
| P0.3 | Versioned schemas with valid / invalid fixtures, resource limits, pilot plan, `docs/status.md`, initial protocol | partial | `schemas/proposals/0.1.0/` (4 schemas, `valid.fixtures.json`, `invalid.fixtures.json`), `schemas/proposal_validation.py`, `tests/integration/test_schema_proposal.py` (PR #1, #18) | Joint approval of `0.1.0-proposal` (still a proposal). `docs/interfaces.md` does not exist. Settle the `evidence_manifest_ref` divergence: the verifier writes an object, the schema has a string (`docs/member1/e2e-runner-handoff.md`, Limitations). | 1 d | Joint |
| P1.1 | Faulty and patched fixtures per class, trusted setup and oracles, legitimate behaviour | done | PR #3; `docs/member1/p1.1-handoff.md`, `docs/member1/p1-phase-summary.md`; `tests/blockchain/test_fixtures_anvil.py`, `test_oracles.py`, `test_boundary.py` | none | - | M1 |
| P1.2 | Route A forge + route B fresh Anvil replay, evidence manifests, two fresh replays | done | PR #3; `docs/member1/p1.2-handoff.md`; `tests/blockchain/test_p12_replay.py` | none (non-blocking backlog B1-4, B1-6, B1-8, B1-9) | - | M1 |
| P1.3 | Verifier integrity challenges, scoped reasons, independent manifest validation | done | PR #4; `docs/member1/p1.3-handoff.md`; `tests/blockchain/test_p13_integrity.py`; `verification/trusted_set.lock.json` | none (non-blocking B1-7: validation from a clean clone) | - | M1 |
| P2.1 | Compiler-aware build and scanner adapters: Slither and separately timed bounded Mythril; normalized IDs; build failure / zero findings / timeout distinct | partial | Slither: `agent/scan.py` (PR #5), `data/p4_scan.py` (PR #29, #31, #35), `auditor/smartbugs_scanner.py`, `auditor/finding_records.py` (PR #18); stable IDs from `auditor.finding_records.identity` | **Bounded Mythril is missing.** Only an unexercised `--with-mythril` flag exists in legacy `auditor/scan.py`. Needed: a Mythril adapter with its own time budget, Finding records, timeout / error states, tests, and one run on a pilot subset. | 2-3 d | M1 |
| P2.2 | SolidiFI and Curated labels with pinned revisions, location / category matching, adjudication sheet, explicit negative universe | partial | `data/p4_bench_labels.py` (PR #32, `docs/member1/p4-benchmark-labels-handoff.md`); `triage/ground_truth.py`, `data/annotation_report.py` (M2) | A reviewed sample of ambiguous matches (adjudication sheet) and a written negative universe before any FPR. Benchmark-unmatched findings are currently treated as unknown, or as 0 only in the declared `unmatched_as_0` training setting. | 1-1.5 d | M1, M2 review |
| P2.3 | Frozen pilot with terminal status per project, yield, warning density, p50 / p95, peak memory, exclusions, scale decision | partial | 2,000-source P4 pilot, 94.85% compiled, mean / p95 compile and scan times (`docs/member1/p4-corpus-handoff.md`, P4.1c); 25-source M2 pilot (`docs/member2/scanner-pilot.md`); open PR #33 (M2) reconciles the 100-unit historical pilot | One pilot table with warning density, peak memory and exclusion reasons, and a written scale decision. The 2,000-source data already exists. Decide on PR #33. | 0.5 d | M1 (PR #33: M2) |
| P3.1 | Durable job state machine, named heuristic, mock + real provider | done | PR #5; `agent/jobs.py`, `agent/heuristic.py`, `agent/providers.py`; `docs/member1/p3-handoff.md`; `tests/agents/test_p31_jobs.py` | none | - | M1 |
| P3.2 | Bounded generation, only replay confirms, resources recorded | done | PR #5, #7, #10, #11; `agent/bounded.py`; `tests/agents/test_p32_agent.py` | none | - | M1 |
| P3.3 | Minimal view, report separating predictions and verdicts, local AuditRegistry, tamper / supersession tests, single demo command | done | PR #5, #34, #36; `contracts/AuditRegistry.sol`, `agent/report.py`, `pipeline/run.py`; `docs/member1/e2e-runner-handoff.md` (4-run 14B demo pair, both faulty CONFIRMED, both patched UNCONFIRMED) | none for the P3 gate. `agent/app.py` is a placeholder (B3-1); the full UI is P8.1. | - | M1 |
| P4.1 | Pinned corpus, provenance, dedup, family splits, funnel against targets | done | PR #22, #28, #30, #32; `data/p4_corpus.py`, `data/p4_download.py`, `data/splits/`; 811,713 unique raw sha256, splits 69.91 / 15.05 / 15.04 % of sources; `triage.ml_data.check_no_test_leak` | none for the gate. DISL and Slither-Audited were not obtained (documented; target met without them). | - | M1 |
| P4.2a | Corpus scan of the 100,000-source scan set (funnel stages compiled → scanned → findings) | in progress | `data/p4_scan.py` (PR #29, #31, #35); run at 58.6 % on 2026-12-10 15:10 | Let the run finish (about 9 h). Then compute the funnel from `results.jsonl` (non-`scanned` statuses stay unknown) and add it to the P4 handoff. | 0.5 d after the run | M1 |
| P4.2b | C1 XGBoost on pre-execution features, random / severity baselines, seed labels from reviewed fixtures and execution, reproducible hashes | partial | PR #25, #37; `triage/train_xgb.py`, `triage/p43_train.py`, `docs/member1/p43-first-training-handoff.md` (input sha256s in the models manifest, 3 seeds, family bootstrap) | Trained on **benchmark** labels only. Verifier labels: 0 records, so the `unmatched_excluded` setting cannot train. Needs the verifier label set (P5.1), a retrain, and a label-sufficiency / class-coverage note. | 2 d after labels | M1 (labels: M2 open task) |
| P4.3 | Slice GNN on the same split, extraction failures, metadata fallback, C1 / C2 comparison incl. yield and cost under the same executor budget | partial | `triage/gnn/` (PR #25, #37); test PR-AUC C1 0.891, C2 0.969 on `unmatched_as_0`; on Curated the intervals overlap | Slices are approximate (no CFG; 44 % metadata fallback). Needs a live-Slither slice extractor. **The ranking-yield comparison under the same executor budget is not done** (only prediction metrics). C2 is not wired into the pipeline. | 3-4 d + machine time | M1 |
| P5.1 | Immutable label batches from training families, exploration fraction, selection probabilities logged, leakage checks | missing | Pieces only: `evidence/export.py` (`attempts.jsonl`, PR #7); `triage/ml_data.py` accepts a verifier label source; `selection_probability` exists only in `triage/baselines.py` | Label batches built from verifier exports (**M2 open task: labels from verifier exports**). Exploration reserve (for example 20 %) and logged selection probability / policy version in `pipeline` select (M1). | M2 2 d; M1 1 d | M2 open task + M1 |
| P5.2 | Retrain on the new batch, preregistered promotion rule, promote or reject with rollback metadata | missing | none (the models manifest has no promotion fields) | Promotion rule document; candidate-vs-prior comparison on fixed validation data; promotion / rollback record in the models manifest; one full cycle run. | 1.5-2 d | M1 |
| P5.3 | Single-attempt vs trace-guided revision on the same tasks and budget | partial | Model comparison 7B vs 14B (PR #9), loss fixes (PR #10), 3-seed stability (PR #15); `agent/compare.py` | The comparison the gate names (max-tries 1 vs bounded revision with feedback, same total budget) has not been run. | 1 d + machine time | M1 |
| P6.1 | Validated paired variants: target 30 base cases with 2 variants each, evidence per variant, rejected variants disclosed | partial | PR #14, #16, #17, #19; 23 base cases / 21 families, 46 variants accepted, negative control rejected; 2 cases AUTO_VALIDATED (`sb-multiowned`, `sb-unprotected0`), 21 UNREVIEWED | Review decisions on the 21 UNREVIEWED cases (owner, `docs/member1/case-review-sheet.md`) or 3-seed runs over the 7 P6 cases followed by `auto_validate apply`. Then `lock --write`. Either add 7 base cases or disclose the shortfall against the target of 30. | Review 1 d (owner); seed runs 0.5 d machine; optional +7 cases 3-4 d | M1 |
| P6.2 | Frozen robustness run: four arms on clean / transformed pairs, stage losses reconcile | missing | none | Freeze record (models, prompts, scanner settings, budgets). A runner over the paired cases for the four arms. Reconciled stage losses (scanner miss → rank exclusion → generation failure → verifier failure). Execution: M1. Metrics and tables: **M2 open task: robustness metrics**. | M1 2-3 d + machine time; M2 2 d | M1 + M2 open task |
| P6.3 | Challenge stratum, success vs depth / transaction count, failure analysis | missing | Seeds only: `sb-proxy`, multi-step `sb-x-wallet` case recipes | Small challenge stratum with depth and transaction count varied separately; run under fixed budgets; failure profile with denominators. | M1 2 d; M2 analysis 1 d | M1 + M2 |
| P7.1 | Hashed protocol lock (test IDs, arms, thresholds, budgets, seeds, metrics) and leakage audit before final runs | partial | `docs/member2/evaluation-protocol.md` (draft); open PR #23 (M2 comparison gate, not merged); `check_no_test_leak` | Write and hash the protocol file. Record package / model / prompt hashes. Run the leakage audit before any final test run. | 1-1.5 d | Joint |
| P7.2 | Execute the frozen test matrix, fresh replay of confirmations, tables regenerate from raw records | missing | none | Run the matrix (shares the runner with P6.2), fresh-replay every CONFIRMED, and a script that regenerates every table from raw records. | M1 2-3 d + machine time | M1 (+ M2 metrics) |
| P7.3 | Plots, C1 / C2 comparison, ablations, null results, limitations | missing | none | **M2 open task: evaluation report.** | M2 3 d | M2 open task |
| P8.1 | User workflow: submission, progress, ranked findings, verdict / reason, evidence download, replay instructions, registry verification | missing | `agent/app.py` is a placeholder (B3-1); `dashboard/index.html` is archived (legacy) | **M2 open task: dashboard v2.** M1: a small read API over `pipeline.run` reports, evidence and `registry verify`. | M2 4-5 d; M1 1-2 d | M2 open task + M1 |
| P8.2 | Fresh-environment reproduction: pinned dependencies, data / source manifests, licence notes, model card, dataset card, offline fixture demo | missing | Pieces only: per-phase handoffs, `requirements*.txt`. The root `README.md` still describes only the legacy Module A. | A reproduction guide, model card (C1 / C2), dataset card (P4 corpus, licences), offline demo command, and a clean-clone run by the other member (also closes B1-7). | 2-3 d | Joint |
| P8.3 | Final requirement-to-evidence matrix, demo (confirmed, unresolved, transformed, tampered), release hashes, backlog | missing | This audit is the starting matrix; `docs/backlog.md` | Final matrix with implemented / measured / deferred / unsupported status, the demo script, tagged release with hashes. | 2 d | Joint |
| status | `docs/status.md` with phase, gate evidence, blocked work and next gate (required by the guide's master prompt) | missing | none (status lives in the handoffs and in this audit) | Create `docs/status.md` (shared file) from this audit and keep it updated. | 0.5 d | Joint |

## Open work by owner

**Member 2 open tasks** (already assigned to her):

| task | rows | estimate |
|---|---|---|
| Labels from verifier exports | P5.1 (blocks P4.2b retrain, P5.2) | 2 d |
| Robustness metrics | P6.2 metrics / tables, P6.3 analysis | 3 d |
| Evaluation report | P7.3 | 3 d |
| Dashboard v2 | P8.1 front end | 4-5 d |
| Open PRs awaiting a decision | #33 (pilot evidence, P2.3), #23 (comparison gate, P7.1) | owner review |

Member 2 total: about 12-13 days.

**Member 1:**

| task | rows | estimate |
|---|---|---|
| Mythril adapter, toolchain report | P2.1, P0.2 | 2.5-3.5 d |
| Adjudication sample, pilot table | P2.2, P2.3 | 1.5-2 d |
| Scan funnel after the run | P4.2a | 0.5 d |
| Retrain on verifier labels, live slices, executor-budget yield comparison, C2 in the pipeline | P4.2b, P4.3 | 5-6 d |
| Exploration logging, promotion rule and cycle, single vs revision | P5.1 (M1 part), P5.2, P5.3 | 3.5-4 d |
| Case review decisions / auto-validation, freeze, robustness runner, challenge stratum | P6.1, P6.2, P6.3 | 5.5-6.5 d (plus optional +7 cases 3-4 d) |
| Frozen matrix run and table regeneration | P7.2 | 2-3 d |
| Read API for the dashboard | P8.1 | 1-2 d |

Member 1 total: about 22-28 days, plus machine time.

**Joint:** P0.1, P0.3 (schema approval, `docs/interfaces.md`), P7.1 protocol lock, P8.2, P8.3, `docs/status.md`:
about 7.5-9 days, split between both members.

## Blockers and order

1. **Owner decision:** review the 21 UNREVIEWED cases (P6.1). Until then only 2 cases and their 4 variants can confirm,
   and P6.2 has 2 usable pairs.
2. **Verifier labels (M2)** gate P4.2b retraining, P5.1 and P5.2. Nothing in P5.2 can run with 0 verifier labels.
3. **Schema approval (joint)** should land before the label batches and the dashboard read the records.
4. P6.2 and P7.2 share one four-arm runner. Build it once, after the freeze.
5. The P4.2 scan finishes in about 9 h. Its funnel closes P4.2a. Do not pull in the main checkout while it runs.

## Method

- Guide: all 23 pages read. Rows are the P0.1-P8.3 step gates (pp. 10-18) plus the `docs/status.md` requirement
  (p. 9). X1 / X2 (pp. 19, 22-23) and X3-X6 are excluded as requested. PR #12 (X2 local AuditGate) is open and outside
  this scope.
- Evidence: `git` on `origin/main` `8f61608`, `gh pr list --state all` (37 PRs: 34 merged, 3 open: #12, #23, #33),
  the handoffs under `docs/member1/` and `docs/member2/`, `docs/backlog.md`, and a file search for Mythril,
  promotion and exploration code.
- No tests were re-run for this audit. Test results cited are those in the linked handoffs.
