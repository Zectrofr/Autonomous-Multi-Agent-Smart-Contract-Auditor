# AMASCA status

Last updated: 2026-12-17 (after PR #46-#54, generated batch, snapshot v4, 14B demo runs; case re-run, snapshot v5; AMASCA Console PR #57/#58)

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
  Re-established under the current lock on 2026-12-17: batch `batch-20261217c` (40 accepted targets, 15 CONFIRMED,
  0 on patched targets), snapshot **v5**: 15 POSITIVE, 0 NEGATIVE_SCOPE, 1,614 UNLABELED, 0 conflicts
  ([case-positives-v5-handoff.md](member1/case-positives-v5-handoff.md)).
- P5.2: retrain on benchmark + snapshot v3, model registry with `promotion-v1`, C1 and C2 promoted (delta +0.0000),
  `pipeline.run` uses the promoted C1 model; demo `sb-multiowned` faulty CONFIRMED (PR #43,
  [p5-retrain-handoff.md](member1/p5-retrain-handoff.md)).
- P4.2a: corpus scan complete (100,000 / 100,000; DONE marker 2026-12-11 00:52).

**Update 2026-12-17 (PR #46-#53).** The pipeline now runs on an unseen contract: when no case recipe matches, it
fills a property template from the scan (generated recipe, kind shown in the report).

- PR #46: bounded Mythril adapter (`auditor/mythril_scan.py`, image `mythril/myth:0.24.8` pinned by digest), container
  smoke run 3 findings in 25.8 s ([mythril-handoff.md](member1/mythril-handoff.md)).
- PR #47: README, [reproduction.md](reproduction.md), [toolchain.md](toolchain.md), [interfaces.md](interfaces.md);
  `evidence_manifest_ref` is the verifier object everywhere ([repro-docs-handoff.md](member1/repro-docs-handoff.md)).
- PR #48: generated recipes (`verification/generate.py`, policy `automated-validation-v2`, lock `generated`
  section) and P5.1 selection `generated-selection-v2` with logged rank, score and selection probability
  ([generated-recipes-handoff.md](member1/generated-recipes-handoff.md)). Selection `gen-sel-20261217`: 46,817
  train + validation candidates, 1,378 fillable, 150 selected (120 by rank + 30 exploration, p = 0.0238), test split
  excluded; 28 generated recipes built.
- PR #49: report lists every finding with rank, score, category and test status; [demo.md](demo.md) walkthrough.
- PR #50: prompts fit the model context (target excerpt; UNSUPPORTED_TARGET instead of a truncated prompt).
- PR #51: offline results page built from real outputs (`dashboard/results/build.py`,
  [results-page-handoff.md](member1/results-page-handoff.md)).
- PR #52: requirements cover every imported package; checked in a clean venv (118 modules)
  ([requirements-handoff.md](member1/requirements-handoff.md)).
- PR #53: retrain path for corpus verifier rows ([p5-retrain-v4-prep-handoff.md](member1/p5-retrain-v4-prep-handoff.md)).
- GPU batch `gen-batch-20261217` (14B, 28 recipes x seeds 7 and 2): **0 accepted, 0 CONFIRMED**; 21 targets
  NO_VIOLATION_ESTABLISHED, 1 EVIDENCE_CONTRADICTION, 6 UNSUPPORTED_TARGET (prompt too large).
- Label snapshot v4: 1,629 records, **POSITIVE 0, NEGATIVE_SCOPE 0**, UNLABELED 1,629 (train 596, validation 510,
  test 90, unassigned 433). v3's 15 positives are not carried over: their evidence fails validation against the
  current lock after `evidence/validate.py` changed (PR #48). No retrain (no train-split labels; dry run: 0 verifier
  rows in every split); promoted models stay `p5-retrain-v3`.
- 14B demo runs ([demo.md](demo.md)): sb-multiowned faulty CONFIRMED / PROPERTY_VIOLATION_REPLAYED; patched
  UNCONFIRMED / NO_VIOLATION_ESTABLISHED; fresh RewardPool (generated recipe) UNCONFIRMED / NO_VIOLATION_ESTABLISHED.
- PR #57 (API), #58 (web) and the console docs / QA PR: AMASCA Console (P8.1), `python -m app.serve`; real run
  `console-20261217-222336-sb-multiowned-fa` (14B) CONFIRMED / PROPERTY_VIOLATION_REPLAYED, registry verify ok
  from the UI (evidence download as a zip per run; [console-handoff.md](member1/console-handoff.md)).

**Blocked work.**

- Verifier labels still contribute **0 training rows**: case labels are test / unassigned only, and no generated
  recipe was accepted in the first batch (the 14B model found no violating sequence on any of the 22 runnable
  generated targets). The promoted models are benchmark-trained.
- P6.2 / P7.2 need a freeze record and one four-arm runner; usable paired cases are the 6 accepted cases and their
  12 pinned variants (target 30 base cases).
- Schema `0.1.0-proposal` is not jointly approved. [interfaces.md](interfaces.md) (PR #47) settles
  `evidence_manifest_ref` as the verifier's object.
- X1 / X2 are planned after P7 (see the note below the table); the current claim is T1 until they are delivered.

**Next gate.** Accepted generated recipes on train-split contracts, so verifier labels reach training (larger
batch, more templates or a larger context for the 6 oversized prompts); then freeze and the four-arm runs (P6.2 / P7.2) -> report and release (P7.3 / P8). Resume notes at
the end of this file.

## Deliverables

| id | deliverable | status | evidence (PR / file) | next gate |
|---|---|---|---|---|
| P0.1 | `docs/scope.md`, requirement-to-implementation matrix, trust-and-assumptions model, verdict semantics, T0/T1/T2 | partial | [scope.md](scope.md) (drafted 2026-12-10, joint agreement pending); [requirements-matrix.md](member2/requirements-matrix.md) (2026-12-03, out of date); trust boundary in [p1.1-handoff.md](member1/p1.1-handoff.md) | Joint agreement on `docs/scope.md`; refresh the capability -> phase -> owner -> artifact matrix from the audit |
| P0.2 | Reproducible toolchain: pinned versions, three smoke operations, failures recorded | partial | PR #3, #6, #25, #47, #52; `verification/toolchain.py`, `verification/solc_pins.json` (+16 compilers, PR #48), `verification/solc_fetch.py`, `verification/sandbox.py`, [toolchain.md](toolchain.md); `requirements.txt` + `triage/requirements-ml.txt` cover every imported package (`tools/check_requirements.py`, clean venv: 118 modules, [requirements-handoff.md](member1/requirements-handoff.md)); Mythril container smoke (PR #46) | One toolchain report run on a second machine; optional constraints file for indirect dependencies |
| P0.3 | Versioned schemas with valid / invalid fixtures, resource limits, pilot plan, `docs/status.md`, initial protocol | partial | PR #1, #18, #47; `schemas/proposals/0.1.0/`, `schemas/proposal_validation.py`, `tests/integration/test_schema_proposal.py`; [interfaces.md](interfaces.md) (four records, enums, `evidence_manifest_ref` settled as the verifier's object, fixtures from 1,873 real records) | Joint approval of `0.1.0-proposal` (incl. this revision); NOT_TESTED resources divergence ([interfaces.md](interfaces.md), open items) |
| P1.1 | Faulty and patched fixtures per class, trusted setup and oracles, legitimate behaviour | done | PR #3; [p1.1-handoff.md](member1/p1.1-handoff.md), [p1-phase-summary.md](member1/p1-phase-summary.md) | none |
| P1.2 | Route A forge + route B fresh Anvil replay, evidence manifests, two fresh replays | done | PR #3; [p1.2-handoff.md](member1/p1.2-handoff.md) | none (backlog B1-4, B1-6, B1-8, B1-9 non-blocking) |
| P1.3 | Verifier integrity challenges, scoped reasons, independent manifest validation | done | PR #4; [p1.3-handoff.md](member1/p1.3-handoff.md); `verification/trusted_set.lock.json` | none (B1-7: validation from a clean clone, non-blocking) |
| P2.1 | Compiler-aware build and scanner adapters: Slither and bounded Mythril; normalized IDs; distinct failure states | partial | PR #5, #18, #29, #31, #35, #46; `agent/scan.py`, `data/p4_scan.py`, `auditor/smartbugs_scanner.py`, `auditor/finding_records.py`, `auditor/mythril_scan.py` (pinned image digest, time budget, container mode, Finding records, dedup against Slither by contract / line / category, 18 tests; smoke run 3 findings, 25.8 s; [mythril-handoff.md](member1/mythril-handoff.md)) | Mythril pilot-subset run and a merge run against live Slither findings (no full re-scan done) |
| P2.2 | SolidiFI and Curated labels with pinned revisions, matching, adjudication sheet, explicit negative universe | partial | PR #32; [p4-benchmark-labels-handoff.md](member1/p4-benchmark-labels-handoff.md); `triage/ground_truth.py`, `data/annotation_report.py` | Reviewed adjudication sample of ambiguous matches; written negative universe before any FPR |
| P2.3 | Frozen pilot: terminal status per project, yield, warning density, p50 / p95, peak memory, exclusions, scale decision | partial | 2,000-source pilot, 94.85 % compiled ([p4-corpus-handoff.md](member1/p4-corpus-handoff.md), P4.1c); 25-source pilot ([scanner-pilot.md](member2/scanner-pilot.md)); open PR #33 (M2) | One pilot table with warning density, peak memory, exclusion reasons and a written scale decision; decide PR #33 |
| P3.1 | Durable job state machine, named heuristic, mock + real provider | done | PR #5; [p3-handoff.md](member1/p3-handoff.md) | none |
| P3.2 | Bounded generation, only replay confirms, resources recorded | done | PR #5, #7, #10, #11; `agent/bounded.py`; [p3-real-cases-handoff.md](member1/p3-real-cases-handoff.md) | none |
| P3.3 | Minimal view, report, local AuditRegistry, tamper / supersession tests, single demo command | done | PR #5, #34, #36, #49; `pipeline/run.py` (report lists every finding with rank, score, category, test status), `contracts/AuditRegistry.sol`; [e2e-runner-handoff.md](member1/e2e-runner-handoff.md); [demo.md](demo.md) 14B runs 2026-12-17: sb-multiowned faulty CONFIRMED, patched UNCONFIRMED, fresh RewardPool (generated recipe) UNCONFIRMED | none for the P3 gate (`agent/app.py` placeholder, B3-1; full UI is P8.1) |
| P4.1 | Pinned corpus, provenance, dedup, family splits, funnel against targets | done | PR #22, #28, #30, #32; [p4-corpus-handoff.md](member1/p4-corpus-handoff.md): 811,713 unique raw sha256; splits 69.91 / 15.05 / 15.04 % of sources | none for the gate (DISL and Slither-Audited not obtained, documented) |
| P4.2a | Corpus scan of the 100,000-source scan set (compiled -> scanned -> findings) | done (run complete; funnel write-up pending) | PR #29, #31, #35; [p42-scan-handoff.md](member1/p42-scan-handoff.md). Run finished 2026-12-11 00:52:27 (DONE marker; `C:/MajorProject/corpus/scan/progress.log` END line): 100,000 / 100,000 sources; scanned 94,875; compile_failed 3,476; compile_blocked 1,388; scan_failed 260; scan_timeout 1; 4,054,554 findings; compiled 95.1 % | Add the funnel table from `results.jsonl` to the P4 handoff (non-`scanned` statuses stay unknown) |
| P4.2b | C1 XGBoost, random / severity baselines, seed labels from reviewed fixtures and execution, reproducible hashes | partial (retrained on benchmark + verifier labels; verifier labels add 0 training rows) | PR #25, #37, #43; [p43-first-training-handoff.md](member1/p43-first-training-handoff.md), [p5-retrain-handoff.md](member1/p5-retrain-handoff.md): run `p5-retrain-v3`, C1 validation PR-AUC 0.893, test 0.891 (unchanged from P4.3c); input sha256 and label snapshot recorded | Train-split verifier labels (P5.1+); label-sufficiency / class-coverage note |
| P4.3 | Slice GNN on the same split, extraction failures, metadata fallback, C1 / C2 comparison incl. yield and cost | partial | PR #25, #37; [p43-first-training-handoff.md](member1/p43-first-training-handoff.md): test PR-AUC C1 0.891, C2 0.969 (`unmatched_as_0`); Curated intervals overlap; 44 % metadata fallback | Live-Slither slice extractor; ranking-yield comparison under the same executor budget; wire C2 into the pipeline |
| P5.1 | Immutable label batches, exploration fraction, selection probabilities logged, leakage checks | partial (label batches and exploration logging done; no train-split label yet) | PR #42, #48; `evidence/labels.py`, `pipeline/batch.py`, `pipeline/select_generated.py` (policy `generated-selection-v2`: 120 by rank + 30 uniform exploration, rank / score / selection probability logged, test split excluded); snapshots `artifacts/labels/v<N>/`: v3 = 15 POSITIVE / 0 NEGATIVE_SCOPE / 214 UNLABELED (test 8 POSITIVE, unassigned 7); v4 = 0 POSITIVE / 0 NEGATIVE_SCOPE / 1,629 UNLABELED (train 596, validation 510, test 90, unassigned 433; v3 evidence fails the current lock); v5 (case re-run `batch-20261217c` + `gen-batch-20261217`, [case-positives-v5-handoff.md](member1/case-positives-v5-handoff.md)) = 15 POSITIVE / 0 NEGATIVE_SCOPE / 1,614 UNLABELED (test 8 POSITIVE, unassigned 7) | Accepted generated recipes on train-split contracts |
| P5.2 | Retrain on the new batch, preregistered promotion rule, promote or reject with rollback metadata | done (one cycle; no-change candidate) | PR #43, #53; `triage/p5_retrain.py` (corpus verifier rows, `--dry-run`, `--compare-manifest`), `triage/model_registry.py` (rule `promotion-v1`, `compare`), registry `artifacts/models/registry.json`; promoted C1 / C2 = `p5-retrain-v3` (C1 validation PR-AUC 0.8930, test 0.8913; C2 1.0000 / 0.9688). v4 dry run: 0 verifier rows in every split, inputs equal to v3, so no v4 retrain | Repeat the cycle once verifier labels reach train; C2 has almost no margin at validation PR-AUC 1.000 |
| P5.3 | Single-attempt vs trace-guided revision on the same tasks and budget | partial | PR #9, #10, #15; [p5-model-compare-handoff.md](member1/p5-model-compare-handoff.md), [p5-fix-losses-handoff.md](member1/p5-fix-losses-handoff.md), [p5-multiseed-handoff.md](member1/p5-multiseed-handoff.md), [p5-job-outcome-handoff.md](member1/p5-job-outcome-handoff.md) | Run max-tries 1 vs bounded revision with feedback at the same total budget |
| P6.1 | Validated paired variants: target 30 base cases x 2 variants, evidence per variant, rejected variants disclosed | partial (6 of 23 cases confirm-eligible) | PR #14, #16, #17, #19, #40 ([auto-validation-14b-handoff.md](member1/auto-validation-14b-handoff.md)): 6 cases AUTO_VALIDATED (sb-multiowned, sb-unprotected0, eth-telephone, sb-simple-dao, sbe-delegatecall-1, swc-simple-ether-drain) with 12 pinned variants; reference re-run 18/18 faulty CONFIRMED, 18/18 patched UNCONFIRMED; 17 cases fail only the all-seeds criterion; [p6-case-growth-handoff.md](member1/p6-case-growth-handoff.md), [p6-variants-handoff.md](member1/p6-variants-handoff.md), [p6-variant-pinning-handoff.md](member1/p6-variant-pinning-handoff.md), [auto-validation-handoff.md](member1/auto-validation-handoff.md): 23 base cases / 21 families, 46 variants accepted, 2 cases AUTO_VALIDATED. Audit 2026-12-10: partial | More accepted cases (auto-validation or owner review), `lock --write`; add base cases or disclose the shortfall against 30 |
| P6.2 | Frozen robustness run: four arms on clean / transformed pairs, stage losses reconcile | missing | none | Freeze record; four-arm runner over the paired cases; reconciled stage losses; metrics (M2 open task) |
| P6.3 | Challenge stratum, success vs depth / transaction count, failure analysis | missing | Seeds only: `sb-proxy`, `sb-x-wallet` case recipes | Challenge stratum with depth and transaction count varied separately, fixed budgets, failure profile with denominators |
| P7.1 | Hashed protocol lock and leakage audit before final runs | partial | [evaluation-protocol.md](member2/evaluation-protocol.md) (draft); open PR #23 (M2); `triage.ml_data.check_no_test_leak` | Write and hash the protocol file; record package / model / prompt hashes; leakage audit before final runs |
| P7.2 | Execute the frozen test matrix, fresh replay of confirmations, tables regenerate from raw records | missing | none | Matrix run (shares the P6.2 runner), fresh replay of every CONFIRMED, table regeneration script |
| P7.3 | Plots, C1 / C2 comparison, ablations, null results, limitations | missing | none | Evaluation report (M2 open task) |
| P8.1 | User workflow: submission, progress, ranked findings, verdict / reason, evidence download, replay, registry verification | complete (console frozen 2026-12-18; joint review by Member 2 pending, not blocking) | `agent/app.py` placeholder (B3-1); `dashboard/index.html` archived; PR #51: static offline results page `dashboard/results/build.py` (funnel, model metrics and promoted model, label snapshots, verifier outcomes per case and per generated recipe, one end-to-end trace; every number read from run outputs; output `artifacts/results-page/index.html`, 91,527 bytes); rebuilt 2026-12-17 after snapshot v5 (marks `(latest)` v5 next to `(current)` v3; 102,081 bytes, 38 inputs, checked against this file, [results-page-handoff.md](member1/results-page-handoff.md)); PR #57 (API), #58 (web): AMASCA Console `app/` (submission, live progress over SSE, ranked findings, verdict / reason, replay, registry verification and manifest validation from the UI; no evidence download yet), [console-handoff.md](member1/console-handoff.md), real run `console-20261217-222336-sb-multiowned-fa` CONFIRMED; 2026-12-18 polish pass: Verification reads reference re-run `auto-val-20261211b` (18/18 faulty CONFIRMED, 18/18 patched UNCONFIRMED), Overview shows the latest real run, Presentation mode, Ollama / Docker preflight with replay fallback, verify-registry writes `report/registry-verify.json`; finish pass: second real UI run `console-20261218-011557-sb-multiowned-fa` CONFIRMED, presenter path [console-demo-path.md](member1/console-demo-path.md); 2026-12-18 UX pass (PRs #62, #63, console-ux-3): reference re-run on demo cards, service status chips (`/api/preflight`), one run at a time (409), cancel, finding detail with both replay digests, runs filters, print view, Help page with glossary, command palette, guided Tour; axe serious/critical 57 -> 0; `e2e/demo-path.mjs` clean; third real UI run `console-20261218-061226-sb-multiowned-fa` CONFIRMED (84,509 ms); tests/app 40 OK; 2026-12-18 completion pass (PRs #65 and console-complete-2): one verdict label mapping, readable check sequences (ETH amounts, default-actor note), active-run lock surviving a server restart, edge-case e2e (pasted contract, compile failure, zero findings, stream drop), 1024 layout, first-time-user review with no blocking issue left; README Console section; console frozen | Joint review of the console (Member 2, not blocking); Dashboard v2 stays an M2 task |
| P8.2 | Fresh-environment reproduction, manifests, licence notes, model card, dataset card, offline demo | partial | PR #47, #49, #52: [reproduction.md](reproduction.md) (fresh-clone steps, offline verifier demo), [toolchain.md](toolchain.md), README, [demo.md](demo.md) (three walkthroughs with real 14B report lines); [repro-docs-handoff.md](member1/repro-docs-handoff.md) | Clean-clone run by the other member (closes B1-7); model and dataset cards, licence notes |
| P8.3 | Final requirement-to-evidence matrix, demo, release hashes, backlog | missing | [phase1-audit.md](member1/phase1-audit.md) (starting matrix); [backlog.md](backlog.md) | Final matrix, demo script, tagged release with hashes |
| P5.1+ | Next upgrade: train-split verifier labels via generated recipes for scanned train-split corpus contracts (re-entrancy and access-control property families) | partial (pipeline built and run; 0 recipes accepted) | PR #48, #50, #53; [generated-recipes-handoff.md](member1/generated-recipes-handoff.md): 28 generated recipes, batch `gen-batch-20261217` 0 accepted / 0 CONFIRMED (21 NO_VIOLATION_ESTABLISHED, 1 EVIDENCE_CONTRADICTION, 6 UNSUPPORTED_TARGET) | More fillable targets (templates, deploy gas, SOLC_NOT_PINNED replacements), a larger context for oversized prompts, a second batch; until then verifier labels add 0 training rows |
| status | `docs/status.md` with phase, gate evidence, blocked work and next gate | partial | this file (2026-12-10, updated 2026-12-11 and 2026-12-17) | Joint agreement (shared file); update after every task |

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

## Resume notes (2026-12-17)

- Main checkout `C:/MajorProject/AMASCA` is on `main`; no GPU or scan job is running. `verification.lock --check`
  -> `LOCK OK` after the last runs.
- Runs (gitignored, `artifacts/`): selection `gen-sel-20261217`, generated recipes `artifacts/generated/`, batch
  `gen-batch-20261217` (+ `_aside-truncated-prompt`, the stopped first target), label snapshot **v4** (latest;
  0 POSITIVE), retrain dry run `models-dry/p5-v4-dry`, 14B demo runs `demo-multiowned-faulty`,
  `demo-multiowned-patched`, `demo-rewardpool`, results page `artifacts/results-page/index.html` (rebuilt after v5).
- Case re-run (later on 2026-12-17): batch `batch-20261217c` (40 accepted targets under the current lock) and label
  snapshot **v5** (latest: 15 POSITIVE, 1,614 UNLABELED). Use v5, not v3: v3's evidence fails the current lock
  (trusted-file change in PR #48 / #50). Any further trusted-file change needs the same re-run.
- Next steps, in order: (1) raise generated-recipe yield (deploy gas, SOLC_NOT_PINNED replacements, context
  size for the 6 oversized prompts) and run a second generated batch; (2) freeze record and four-arm runner
  (P6.2 / P7.2); (3) Member 2 PRs #39, #33, #23 need a keep / close decision.
