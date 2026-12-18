# Capability matrix: capability -> phase -> owner -> acceptance artifact

Refresh of the P0.1 capability matrix (guide p. 10), replacing the out-of-date
[requirements-matrix.md](../member2/requirements-matrix.md) (2026-12-03). Built from
[phase1-audit.md](phase1-audit.md) (audit of `main` at `8f61608`, 2026-12-10) and the current
[status.md](../status.md) (last updated 2026-12-17, plus the P8.1 console row of 2026-12-18). Status values are
copied from status.md (unchanged on `main` at `f34e084`) and never raised here: **done**, **partial**, **missing**, **complete** (P8.1 wording in
status.md). Nothing was re-measured.

- **Required / optional:** required = a guide P0-P8 gate, or X1 / X2 (planned commitments for the full delivery,
  [scope.md](../scope.md) section 1). Optional = X3-X6 / T3 (out of scope).
- **Owner:** from phase1-audit.md; M1 = Member 1, M2 = Member 2, Joint = shared file or joint decision. Since
  2026-12-09 the P4 dataset and ML work (corpus, benchmark labels, C1 / C2 training) is Member 1's.
- **Acceptance artifact:** the path that shows the gate, or **missing**. `artifacts/...` paths are gitignored run
  outputs on the development machine.

This matrix is part of P0.1 and needs Member 2's sign-off ([joint-signoff.md](joint-signoff.md)).

## Matrix

| capability | phase | deliverable | required | owner | status (status.md) | acceptance artifact | open gate (status.md) |
|---|---|---|---|---|---|---|---|
| Scope, tiers, trust model | P0 | P0.1 | required | Joint | partial | [scope.md](../scope.md); this file | joint agreement on scope.md and this matrix |
| Toolchain | P0 | P0.2 | required | M1 | partial | [toolchain.md](../toolchain.md), `verification/solc_pins.json`, [requirements-handoff.md](requirements-handoff.md) | toolchain report on a second machine |
| Schemas and interfaces | P0 | P0.3 | required | Joint | partial | `schemas/proposals/0.1.0/`, [interfaces.md](../interfaces.md), `tests/integration/test_schema_proposal.py` | joint approval of `0.1.0-proposal`; NOT_TESTED resources divergence |
| Status file | cross-cutting | status | required | Joint | partial | [status.md](../status.md) | joint agreement |
| **Scanning**: Slither build + scan | P2 | P2.1 | required | M1 | partial | `agent/scan.py`, `data/p4_scan.py`, `auditor/finding_records.py`, [p42-scan-handoff.md](p42-scan-handoff.md) | - |
| **Scanning**: bounded Mythril | P2 | P2.1 | required | M1 | partial | `auditor/mythril_scan.py`, [mythril-handoff.md](mythril-handoff.md) (smoke run) | Mythril pilot-subset run and merge against live Slither findings |
| **Data**: benchmark labels, adjudication, negative universe | P2 | P2.2 | required | M1, M2 review | partial | [p4-benchmark-labels-handoff.md](p4-benchmark-labels-handoff.md); adjudication sheet **missing**; negative universe **missing** (status.md); newer on main, not yet in status.md: [p2-labels-handoff.md](p2-labels-handoff.md), [p2-adjudication-sheet.md](p2-adjudication-sheet.md) (99 rows, UNREVIEWED), [negative-universe.md](../negative-universe.md) (PR #68) | reviewed adjudication sample; written negative universe |
| **Data**: frozen pilot and scale decision | P2 | P2.3 | required | M1 (PR #33: M2) | partial | [p4-corpus-handoff.md](p4-corpus-handoff.md) (2,000-source pilot); one pilot table **missing** (status.md); newer on main: [p2-pilot-table.md](p2-pilot-table.md) (PR #68) | pilot table, scale decision (status.md: "decide PR #33"; GitHub 2026-12-18: #33 merged) |
| **Data**: corpus, provenance, dedup, family splits | P4 | P4.1 | required | M1 | done | [p4-corpus-handoff.md](p4-corpus-handoff.md), `data/splits/p4-splits.json`; dataset card: open P8.2 cards PR | none |
| **Data**: corpus scan and funnel | P4 | P4.2a | required | M1 | done (run complete; funnel write-up pending) | [p42-scan-handoff.md](p42-scan-handoff.md) (P4.2a funnel section) | funnel table in the P4 handoff (status.md wording) |
| **C1 ranking** (XGBoost + baselines) | P4 | P4.2b | required | M1 | partial | [p43-first-training-handoff.md](p43-first-training-handoff.md), [p5-retrain-handoff.md](p5-retrain-handoff.md), `artifacts/models/registry.json` | train-split verifier labels; label-sufficiency note |
| **C2 ranking** (slice GNN) and C1 / C2 comparison | P4 | P4.3 | required | M1 | partial | [p43-first-training-handoff.md](p43-first-training-handoff.md); ranking-yield comparison under the same executor budget **missing**; newer on main: C2 in `pipeline.run --ranker c2`, [c2-pipeline-handoff.md](c2-pipeline-handoff.md) (PR #67) | live-Slither slices; yield comparison; C2 in the pipeline |
| **Agents**: job state machine, heuristic, providers | P3 | P3.1 | required | M1 | done | [p3-handoff.md](p3-handoff.md), `agent/jobs.py` | none |
| **Agents**: bounded generation, resources recorded | P3 | P3.2 | required | M1 | done | `agent/bounded.py`, [p3-real-cases-handoff.md](p3-real-cases-handoff.md) | none |
| **Agents**: single attempt vs trace-guided revision | P5 | P5.3 | required | M1 | partial | [p5-model-compare-handoff.md](p5-model-compare-handoff.md), [p5-multiseed-handoff.md](p5-multiseed-handoff.md); the gate comparison **missing**; newer on main: pre-registration and runner [p5.3-revision.md](p5.3-revision.md) (PR #72; written before any P5.3 run) | max-tries 1 vs bounded revision at the same budget |
| **Execution**: fixtures, trusted setup, oracles | P1 | P1.1 | required | M1 | done | [p1.1-handoff.md](p1.1-handoff.md) | none |
| **Execution**: route A + route B fresh replays, manifests | P1 | P1.2 | required | M1 | done | [p1.2-handoff.md](p1.2-handoff.md) | none |
| **Verification**: integrity challenges, independent validation, lock | P1 | P1.3 | required | M1 | done | [p1.3-handoff.md](p1.3-handoff.md), `verification/trusted_set.lock.json` | none (B1-7 clean clone, non-blocking) |
| **Verification / reporting**: report, local AuditRegistry, demo command | P3 | P3.3 | required | M1 | done | `pipeline/run.py`, `contracts/AuditRegistry.sol`, [e2e-runner-handoff.md](e2e-runner-handoff.md), [demo.md](../demo.md) | none |
| **Learning**: immutable label batches, exploration, selection probability | P5 | P5.1 | required | M2 open task + M1 (per audit) | partial | `evidence/labels.py`, `pipeline/select_generated.py`, `artifacts/labels/v5/`, [case-positives-v5-handoff.md](case-positives-v5-handoff.md) | accepted template-filled recipes on train-split contracts |
| **Learning**: train-split verifier labels (template-filled recipes) | P5 | P5.1+ | required (feeds P5.1 / P5.2) | M1 | partial | [generated-recipes-handoff.md](generated-recipes-handoff.md) (0 accepted) | more fillable targets, second batch |
| **Learning**: retrain, promotion rule, rollback | P5 | P5.2 | required | M1 | done (one cycle; no-change candidate) | `triage/p5_retrain.py`, `triage/model_registry.py`, `artifacts/models/registry.json`, [p5-retrain-handoff.md](p5-retrain-handoff.md) | repeat once verifier labels reach train |
| **Robustness**: validated paired variants | P6 | P6.1 | required | M1 | partial | [auto-validation-14b-handoff.md](auto-validation-14b-handoff.md), [p6-variants-handoff.md](p6-variants-handoff.md), `verification/cases/` | more accepted cases; disclose shortfall against 30 |
| **Robustness**: frozen four-arm run | P6 | P6.2 | required | M1 + M2 open task (metrics) | missing | **missing** (status.md); newer on main: runner `pipeline/arms.py`, freeze record [p6.2-freeze.md](p6.2-freeze.md), `experiments/p6.2/freeze.json` (PR #70, #71; frozen before any matrix run) | freeze record, four-arm runner, reconciled stage losses |
| **Robustness**: challenge stratum | P6 | P6.3 | required | M1 + M2 | missing | **missing** (seed recipes only) | challenge stratum, failure profile |
| **Evaluation**: protocol lock and leakage audit | P7 | P7.1 | required | Joint | partial | [evaluation-protocol.md](../member2/evaluation-protocol.md) (draft); PR #23 (status.md: open; GitHub 2026-12-18: closed, not merged); hashed protocol **missing** | write and hash the protocol; leakage audit |
| **Evaluation**: frozen test matrix run | P7 | P7.2 | required | M1 (+ M2 metrics) | missing | **missing** (status.md); newer on main: shared runner and `scripts/regenerate_tables.py` (PR #70) | matrix run, fresh replay of every CONFIRMED, table regeneration |
| **Reporting**: plots, comparison, ablations, limitations | P7 | P7.3 | required | M2 open task | missing | **missing** | evaluation report |
| **Reporting**: user workflow (console) | P8 | P8.1 | required | M2 open task + M1 | complete (console frozen 2026-12-18; joint review pending, not blocking) | `app/`, [console-handoff.md](console-handoff.md), [console-demo-path.md](console-demo-path.md) | joint review of the console; Dashboard v2 stays M2 |
| **Reporting**: reproduction, cards, licences, offline demo | P8 | P8.2 | required | Joint | partial | [reproduction.md](../reproduction.md), [toolchain.md](../toolchain.md); cards, licence notes and clean-clone script: open PR #73 | clean-clone run by Member 2 (B1-7); cards / licences merged |
| **Reporting**: final matrix, demo, release hashes | P8 | P8.3 | required | Joint | missing | **missing** ([phase1-audit.md](phase1-audit.md) is the starting matrix; [backlog.md](../backlog.md)) | final matrix, demo script, tagged release |
| **X1**: bounded historical fork replay | after P7 | X1 | required (planned after P7) | M1 | planned; groundwork only | [x1-prep-handoff.md](x1-prep-handoff.md) (harness refuses without an archive RPC); reference replay and blind run **missing** | archive RPC; incident selection |
| **X2**: Sepolia registry with AuditGate demo | after P7 | X2 | required (planned after P7) | M1 | planned; PR #12 open, not merged | **missing** on main | testnet access; merge decision on PR #12 |
| X3-X6 / T3 research extensions | - | - | optional (out of scope) | - | out of scope | - | - |

## Counts (from the status column above)

| status | rows |
|---|---|
| done | 9 (P1.1, P1.2, P1.3, P3.1, P3.2, P3.3, P4.1, P4.2a, P5.2) |
| complete | 1 (P8.1) |
| partial | 16 |
| missing | 5 (P6.2, P6.3, P7.2, P7.3, P8.3) |
| planned after P7 | 2 (X1, X2) |
| out of scope | 1 |

(Counted over the rows of this matrix, where P2.1 and some phases are split into several rows; the per-deliverable
counts are in status.md.)

## Newer evidence on main not yet in status.md

PRs #67-#72 (merged 2026-12-18) added evidence for P2.2, P2.3, P4.3, P5.3, P6.2 and P7.2 (linked in the rows
above). status.md was not updated with them, so their status values above are unchanged. Updating status.md is a
shared-file change for both members; this file does not raise any status.

## Changes since phase1-audit.md

From status.md: P4.2a done (scan complete); P5.1 partial (label batches and exploration logging done); P5.2 done
(one cycle); P8.1 complete (console); P8.2 partial (reproduction docs); bounded Mythril adapter added (P2.1 still
partial). The remaining audit rows keep their audit status.
