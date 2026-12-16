# AMASCA status

Last updated: 2026-12-11 (after PR #40-#43)

Shared file (Member 1 and Member 2). One row per guide deliverable P0.1-P8.3, plus the `docs/status.md` requirement
itself. Rows are taken from the Phase-1 completion audit ([phase1-audit.md](member1/phase1-audit.md), audit of `main`
at `8f61608`, PR #38). Every number below is copied from the handoff or audit named next to it; nothing here was
re-measured. Scope, tiers and verdict semantics: [scope.md](scope.md).

Status values (as in the audit): **done** (gate evidence on main: merged PR plus handoff with real test output),
**partial** (working code on main, part of the gate missing), **missing** (no implementation of the gate on main),
**in progress** (running now, code merged).

## Current phase / blocked work / next gate

**Current phase.** The learning loop has run once end to end (2026-12-11): pipeline -> verifier results -> labels
-> retrain -> promoted model used by the pipeline.

- P6.1: 6 of 23 cases AUTO_VALIDATED after three 14B seed runs (PR #40, [auto-validation-14b-handoff.md](member1/auto-validation-14b-handoff.md)).
- P5.1: verifier labels from verifier exports, batch over the 40 accepted targets, label snapshot v3: 15 POSITIVE,
  0 NEGATIVE_SCOPE, 214 UNLABELED, 0 conflicts (PR #42, [verifier-labels-handoff.md](member1/verifier-labels-handoff.md)).
- P5.2: retrain on benchmark + snapshot v3, model registry with `promotion-v1`, C1 and C2 promoted (delta +0.0000),
  `pipeline.run` uses the promoted C1 model; demo `sb-multiowned` faulty CONFIRMED (PR #43,
  [p5-retrain-handoff.md](member1/p5-retrain-handoff.md)).
- P4.2a: corpus scan complete (100,000 / 100,000; DONE marker 2026-12-11 00:52).

**Blocked work.**

- Verifier labels on case contracts are test-only (no leakage), so verifier labels contributed **0 training rows**
  to the retrain; the promoted models are benchmark-trained. Upgrade: row P5.1+ below.
- P6.2 / P7.2 need a freeze record and one four-arm runner; usable paired cases are the 6 accepted cases and their
  12 pinned variants (target 30 base cases).
- Schema `0.1.0-proposal` is not jointly approved. [interfaces.md](interfaces.md) now exists and settles
  `evidence_manifest_ref` as the verifier's object (branch `blockchain/repro-docs`).
- X1 / X2 are planned after P7 (see the note below the table); the current claim is T1 until they are delivered.

**Next gate.** P5.1+ (train-split recipes, so verifier labels reach training) and P5.1 exploration logging; then
freeze and the four-arm runs (P6.2 / P7.2) -> report and release (P7.3 / P8). Resume notes at the end of this file.

## Deliverables

| id | deliverable | status | evidence (PR / file) | next gate |
|---|---|---|---|---|
| P0.1 | `docs/scope.md`, requirement-to-implementation matrix, trust-and-assumptions model, verdict semantics, T0/T1/T2 | partial | [scope.md](scope.md) (drafted 2026-12-10, joint agreement pending); [requirements-matrix.md](member2/requirements-matrix.md) (2026-12-03, out of date); trust boundary in [p1.1-handoff.md](member1/p1.1-handoff.md) | Joint agreement on `docs/scope.md`; refresh the capability -> phase -> owner -> artifact matrix from the audit |
| P0.2 | Reproducible toolchain: pinned versions, three smoke operations, failures recorded | partial | PR #3, #6, #25; `verification/toolchain.py`, `verification/solc_pins.json`, `verification/solc_fetch.py`, `verification/sandbox.py`, `requirements.txt`, `triage/requirements-ml.txt` | One toolchain report (OS / CPU / RAM / GPU, passing versions) and one command repeating compile + forge test + scanner parse; Mythril not smoke-tested |
| P0.3 | Versioned schemas with valid / invalid fixtures, resource limits, pilot plan, `docs/status.md`, initial protocol | partial | PR #1, #18, branch `blockchain/repro-docs`; `schemas/proposals/0.1.0/`, `schemas/proposal_validation.py`, `tests/integration/test_schema_proposal.py`; [interfaces.md](interfaces.md) (four records, enums, `evidence_manifest_ref` settled as the verifier's object, tested on 10 real verifier records) | Joint approval of `0.1.0-proposal` (incl. this revision); NOT_TESTED resources divergence ([interfaces.md](interfaces.md), open items) |
| P1.1 | Faulty and patched fixtures per class, trusted setup and oracles, legitimate behaviour | done | PR #3; [p1.1-handoff.md](member1/p1.1-handoff.md), [p1-phase-summary.md](member1/p1-phase-summary.md) | none |
| P1.2 | Route A forge + route B fresh Anvil replay, evidence manifests, two fresh replays | done | PR #3; [p1.2-handoff.md](member1/p1.2-handoff.md) | none (backlog B1-4, B1-6, B1-8, B1-9 non-blocking) |
| P1.3 | Verifier integrity challenges, scoped reasons, independent manifest validation | done | PR #4; [p1.3-handoff.md](member1/p1.3-handoff.md); `verification/trusted_set.lock.json` | none (B1-7: validation from a clean clone, non-blocking) |
| P2.1 | Compiler-aware build and scanner adapters: Slither and bounded Mythril; normalized IDs; distinct failure states | partial | PR #5, #18, #29, #31, #35; `agent/scan.py`, `data/p4_scan.py`, `auditor/smartbugs_scanner.py`, `auditor/finding_records.py` | Bounded Mythril adapter (own time budget, Finding records, timeout / error states, tests, pilot-subset run) |
| P2.2 | SolidiFI and Curated labels with pinned revisions, matching, adjudication sheet, explicit negative universe | partial | PR #32; [p4-benchmark-labels-handoff.md](member1/p4-benchmark-labels-handoff.md); `triage/ground_truth.py`, `data/annotation_report.py` | Reviewed adjudication sample of ambiguous matches; written negative universe before any FPR |
| P2.3 | Frozen pilot: terminal status per project, yield, warning density, p50 / p95, peak memory, exclusions, scale decision | partial | 2,000-source pilot, 94.85 % compiled ([p4-corpus-handoff.md](member1/p4-corpus-handoff.md), P4.1c); 25-source pilot ([scanner-pilot.md](member2/scanner-pilot.md)); open PR #33 (M2) | One pilot table with warning density, peak memory, exclusion reasons and a written scale decision; decide PR #33 |
| P3.1 | Durable job state machine, named heuristic, mock + real provider | done | PR #5; [p3-handoff.md](member1/p3-handoff.md) | none |
| P3.2 | Bounded generation, only replay confirms, resources recorded | done | PR #5, #7, #10, #11; `agent/bounded.py`; [p3-real-cases-handoff.md](member1/p3-real-cases-handoff.md) | none |
| P3.3 | Minimal view, report, local AuditRegistry, tamper / supersession tests, single demo command | done | PR #5, #34, #36; `pipeline/run.py`, `contracts/AuditRegistry.sol`; [e2e-runner-handoff.md](member1/e2e-runner-handoff.md) (14B demo pair: both faulty CONFIRMED, both patched UNCONFIRMED) | none for the P3 gate (`agent/app.py` placeholder, B3-1; full UI is P8.1) |
| P4.1 | Pinned corpus, provenance, dedup, family splits, funnel against targets | done | PR #22, #28, #30, #32; [p4-corpus-handoff.md](member1/p4-corpus-handoff.md): 811,713 unique raw sha256; splits 69.91 / 15.05 / 15.04 % of sources | none for the gate (DISL and Slither-Audited not obtained, documented) |
| P4.2a | Corpus scan of the 100,000-source scan set (compiled -> scanned -> findings) | done (run complete; funnel write-up pending) | PR #29, #31, #35; [p42-scan-handoff.md](member1/p42-scan-handoff.md). Run finished 2026-12-11 00:52:27 (DONE marker; `C:/MajorProject/corpus/scan/progress.log` END line): 100,000 / 100,000 sources; scanned 94,875; compile_failed 3,476; compile_blocked 1,388; scan_failed 260; scan_timeout 1; 4,054,554 findings; compiled 95.1 % | Add the funnel table from `results.jsonl` to the P4 handoff (non-`scanned` statuses stay unknown) |
| P4.2b | C1 XGBoost, random / severity baselines, seed labels from reviewed fixtures and execution, reproducible hashes | partial (retrained on benchmark + verifier labels; verifier labels add 0 training rows) | PR #25, #37, #43; [p43-first-training-handoff.md](member1/p43-first-training-handoff.md), [p5-retrain-handoff.md](member1/p5-retrain-handoff.md): run `p5-retrain-v3`, C1 validation PR-AUC 0.893, test 0.891 (unchanged from P4.3c); input sha256 and label snapshot recorded | Train-split verifier labels (P5.1+); label-sufficiency / class-coverage note |
| P4.3 | Slice GNN on the same split, extraction failures, metadata fallback, C1 / C2 comparison incl. yield and cost | partial | PR #25, #37; [p43-first-training-handoff.md](member1/p43-first-training-handoff.md): test PR-AUC C1 0.891, C2 0.969 (`unmatched_as_0`); Curated intervals overlap; 44 % metadata fallback | Live-Slither slice extractor; ranking-yield comparison under the same executor budget; wire C2 into the pipeline |
| P5.1 | Immutable label batches, exploration fraction, selection probabilities logged, leakage checks | partial (label batches done; exploration logging missing) | PR #42; `evidence/labels.py`, `pipeline/batch.py`, [verifier-labels-handoff.md](member1/verifier-labels-handoff.md): immutable snapshots `artifacts/labels/v<N>/`, v3 = 15 POSITIVE / 0 NEGATIVE_SCOPE / 214 UNLABELED, 0 conflicts; test split 8 POSITIVE, unassigned 7, train 0 | Exploration reserve and logged selection probability / policy version in pipeline select; train-split labels (P5.1+) |
| P5.2 | Retrain on the new batch, preregistered promotion rule, promote or reject with rollback metadata | done (one cycle; no-change candidate) | PR #43; `triage/p5_retrain.py`, `triage/model_registry.py` (rule `promotion-v1`, written before the run), registry `artifacts/models/registry.json` (4 entries, parents = P4.3c baselines); C1 0.893 >= 0.893 - 0.01 and C2 1.000 >= 1.000 - 0.01: both promoted; demo with the promoted C1: `sb-multiowned` faulty CONFIRMED | Repeat the cycle once verifier labels reach train (P5.1+); C2 has almost no margin at validation PR-AUC 1.000 |
| P5.3 | Single-attempt vs trace-guided revision on the same tasks and budget | partial | PR #9, #10, #15; [p5-model-compare-handoff.md](member1/p5-model-compare-handoff.md), [p5-fix-losses-handoff.md](member1/p5-fix-losses-handoff.md), [p5-multiseed-handoff.md](member1/p5-multiseed-handoff.md), [p5-job-outcome-handoff.md](member1/p5-job-outcome-handoff.md) | Run max-tries 1 vs bounded revision with feedback at the same total budget |
| P6.1 | Validated paired variants: target 30 base cases x 2 variants, evidence per variant, rejected variants disclosed | partial (6 of 23 cases confirm-eligible) | PR #14, #16, #17, #19, #40 ([auto-validation-14b-handoff.md](member1/auto-validation-14b-handoff.md)): 6 cases AUTO_VALIDATED (sb-multiowned, sb-unprotected0, eth-telephone, sb-simple-dao, sbe-delegatecall-1, swc-simple-ether-drain) with 12 pinned variants; reference re-run 18/18 faulty CONFIRMED, 18/18 patched UNCONFIRMED; 17 cases fail only the all-seeds criterion; [p6-case-growth-handoff.md](member1/p6-case-growth-handoff.md), [p6-variants-handoff.md](member1/p6-variants-handoff.md), [p6-variant-pinning-handoff.md](member1/p6-variant-pinning-handoff.md), [auto-validation-handoff.md](member1/auto-validation-handoff.md): 23 base cases / 21 families, 46 variants accepted, 2 cases AUTO_VALIDATED. Audit 2026-12-10: partial | More accepted cases (auto-validation or owner review), `lock --write`; add base cases or disclose the shortfall against 30 |
| P6.2 | Frozen robustness run: four arms on clean / transformed pairs, stage losses reconcile | missing | none | Freeze record; four-arm runner over the paired cases; reconciled stage losses; metrics (M2 open task) |
| P6.3 | Challenge stratum, success vs depth / transaction count, failure analysis | missing | Seeds only: `sb-proxy`, `sb-x-wallet` case recipes | Challenge stratum with depth and transaction count varied separately, fixed budgets, failure profile with denominators |
| P7.1 | Hashed protocol lock and leakage audit before final runs | partial | [evaluation-protocol.md](member2/evaluation-protocol.md) (draft); open PR #23 (M2); `triage.ml_data.check_no_test_leak` | Write and hash the protocol file; record package / model / prompt hashes; leakage audit before final runs |
| P7.2 | Execute the frozen test matrix, fresh replay of confirmations, tables regenerate from raw records | missing | none | Matrix run (shares the P6.2 runner), fresh replay of every CONFIRMED, table regeneration script |
| P7.3 | Plots, C1 / C2 comparison, ablations, null results, limitations | missing | none | Evaluation report (M2 open task) |
| P8.1 | User workflow: submission, progress, ranked findings, verdict / reason, evidence download, replay, registry verification | missing | `agent/app.py` placeholder (B3-1); `dashboard/index.html` archived | Dashboard v2 (M2 open task); read API over `pipeline.run` reports, evidence and `registry verify` (M1) |
| P8.2 | Fresh-environment reproduction, manifests, licence notes, model card, dataset card, offline demo | partial | Branch `blockchain/repro-docs`: [reproduction.md](reproduction.md) (fresh-clone steps, offline verifier demo), [toolchain.md](toolchain.md) (pins, digests, smoke results), README; [repro-docs-handoff.md](member1/repro-docs-handoff.md) | Clean-clone run by the other member (closes B1-7); model and dataset cards, licence notes; offline `pipeline.run` demo |
| P8.3 | Final requirement-to-evidence matrix, demo, release hashes, backlog | missing | [phase1-audit.md](member1/phase1-audit.md) (starting matrix); [backlog.md](backlog.md) | Final matrix, demo script, tagged release with hashes |
| P5.1+ | Next upgrade: train-split verifier labels via generated recipes for scanned train-split corpus contracts (re-entrancy and access-control property families) | missing | none; label policy in [scope.md](scope.md) section 3 | Recipe generation for train-split findings under the same trust rules; verifier runs on them; train-split label batch. Until then verifier labels add 0 training rows |
| status | `docs/status.md` with phase, gate evidence, blocked work and next gate | partial | this file (2026-12-10, updated 2026-12-11) | Joint agreement (shared file); update after every task |

**X1 / X2: planned after P7** (required for the full delivery; [scope.md](scope.md) section 1). X1 groundwork: PR #13,
[x1-prep-handoff.md](member1/x1-prep-handoff.md) (needs an archive RPC). X2: PR #12 (local AuditGate) open, not merged.
The current claim is T1 until X1 and X2 are delivered. X3-X6 / T3 are out of scope.

## Corrections and figure sources

- **PR count.** `gh pr list --state all --limit 200`, run 2026-12-10 21:45 IST: 38 PRs, 35 merged, 3 open
  (#12, #23, #33), 0 closed unmerged. Re-run 2026-12-11 after PR #43: 43 PRs, 39 merged, 4 open (#12, #23, #33,
  #39). The audit's "37 PRs: 34 merged, 3 open" was read at `8f61608`, before PR #38
  (the audit itself) merged; both are consistent.
- **SmartBugs Curated families: 107 vs 104.** Both are correct for different populations (computed from
  `C:/MajorProject/corpus/index.jsonl`, `scan/results.jsonl` + `scan-bench/results.jsonl` and
  `scan-bench/labels/labels-meta.jsonl`, the inputs of run `p43c-first-20261210`): the corpus index holds 142
  Curated sources in **107 families**; 4 of them were not scanned (3 scan_failed, 1 compile_blocked), and 3 families
  consist only of those sources; the remaining 138 scanned sources form the **104 families** of the `test_curated`
  evaluation pool. The P4.3 result on Curated (C1 / C2 intervals overlap) is over **104 families**; the "Curated
  (107 families, test only)" wording in [p43-first-training-handoff.md](member1/p43-first-training-handoff.md),
  Limitations, refers to the whole Curated set, not the evaluated pool. `phase1-audit.md` is unchanged.

## Resume notes for the next phase (2026-12-11)

- Main checkout `C:/MajorProject/AMASCA`: the P4.2 scan is finished (DONE marker); it is safe to `git pull` there
  again. The scheduled task `AMASCA-P4-Scan` exits at once on the DONE marker; remove it with
  `python -m data.p4_scan unschedule` when no longer needed.
- Worktrees used for this phase: `AMASCA-w`, `AMASCA-verifier-labels`, `AMASCA-p5-retrain`, `AMASCA-status-scope`
  (all merged). Their `artifacts` and `.keystore` are links to the main checkout. Run the blockchain suite with a plain
  `artifacts/` directory (tests write temporary inputs there).
- Runs (gitignored, `artifacts/`): seed runs `av14b2-s1..s3`; reference re-run `auto-val-20261211b`; batches
  `batch-20261211b` (fixtures + cases) and `batch-20261211d` (variants); label snapshots v1 (failed batch, lock
  mismatch), v2 (variants unusable), **v3 (use this)**; models `p5-retrain-v3`, registry `artifacts/models/registry.json`;
  demo `p5-cycle-multiowned-faulty`.
- Lesson: never write trusted-set files with Python `write_text` on Windows (it writes CRLF); check
  `python -m verification.lock --check` on a fresh checkout before any run.
- Next steps, in order: (1) P5.1+ generated recipes for scanned train-split corpus contracts (reentrancy and
  access-control property families) so verifier labels reach training, then repeat the cycle; (2) exploration reserve
  and logged selection probability in pipeline select (P5.1); (3) P4.2a funnel table; (4) freeze record and the
  four-arm runner (P6.2 / P7.2); (5) Member 2 PRs #39, #33, #23 need a keep / close decision.
