# AMASCA scope, assumptions and tiers

Last updated: 2026-12-10. Guide deliverable P0.1 (implementation guide, p. 10). Joint file; draft pending agreement
of both members. Per-deliverable status and evidence: [status.md](status.md). Counts below are copied from the
handoff named next to each; none was re-measured for this file.

## 1. Scope

Pipeline: scan -> rank -> generate check sequence -> verify -> learn, for two defect classes: **re-entrancy** and
**access control**.

**In scope** (guide P0-P8):

- Compiler-aware build and scanning of Solidity sources (Slither; bounded Mythril is still open, P2.1).
- Corpus, deduplication, family splits and benchmark labels (SolidiFI, SmartBugs Curated).
- Ranking: random and scanner-severity baselines, C1 XGBoost, C2 program-slice GNN.
- Bounded check-sequence agent (local Ollama models), executor, independent verifier with fresh replay.
- Evidence manifests, a local signed AuditRegistry, AttemptResult export.
- Learning loop from verifier labels (label batches, retrain, promotion rule).
- Robustness on validated paired variants (clean / transformed), challenge stratum.
- Locked evaluation protocol, frozen runs, report, minimal application and reproduction bundle.

**Planned after P7** (required for the full delivery, not excluded):

| package | what | state on main | when |
|---|---|---|---|
| X1 | Bounded historical fork replay | Groundwork only (PR #13, [x1-prep-handoff.md](member1/x1-prep-handoff.md)): 10-incident shortlist, recipe schema, harness that refuses without an archive RPC | After P7; needs an archive RPC; reference replay and blind run not implemented yet |
| X2 | Sepolia registry with AuditGate demo | PR #12 open, not merged | After P7; needs testnet access (faucet funding of the verifier-held keys) |

**Out of scope:**

| package | what | state on main | why out |
|---|---|---|---|
| X3-X6 / T3 | Optional research extensions (guide p. 8: pretraining, active learning, specialists / retrieval, bandits, repair, proposed invariants, MCP) | none | Optional in the guide |

The guide (p. 8) says X1 / X2 are planned commitments for the full delivery, to be executed after P7 and before the
final P8 handoff; full delivery means T1 + X1 + X2 + all P8 checks. **The current claim is T1 until X1 and X2 are
delivered** (section 5). This is consistent with Member 2's [requirements-matrix.md](member2/requirements-matrix.md),
which lists X1 and X2 as "Required" after P7.

## 2. Assumptions

**Hardware and runtime** (measured details: P0.2 toolchain report still open, see [status.md](status.md)):

| item | value | source |
|---|---|---|
| OS | Windows 11 (PowerShell / Git Bash host; Linux containers for isolation) | this machine |
| GPU | RTX 5070 Laptop, 8 GB VRAM; 14B model runs split 43 % / 57 % CPU / GPU | [e2e-runner-handoff.md](member1/e2e-runner-handoff.md) |
| LLM | local Ollama (0.40.21 per the e2e handoff), `qwen2.5-coder:7b` and `qwen2.5-coder:14b` (14B is the pipeline default since PR #36) | [e2e-runner-handoff.md](member1/e2e-runner-handoff.md), [p5-model-compare-handoff.md](member1/p5-model-compare-handoff.md) |
| Isolation | Docker container isolation, `AMASCA_ISOLATION=auto\|container\|host`; pinned container digests in `verification/sandbox.py` | [p4-case-scaling-handoff.md](member1/p4-case-scaling-handoff.md) |
| Toolchain | Foundry 1.8.1, solc 0.8.28 for the P1 fixtures plus a pinned, sha256-checked solc set for cases (`python -m verification.solc_fetch`), Slither 0.11.6 for the corpus scan, Python 3.11 venv | [p1.1-handoff.md](member1/p1.1-handoff.md), [p4-case-scaling-handoff.md](member1/p4-case-scaling-handoff.md), [p42-scan-handoff.md](member1/p42-scan-handoff.md) |
| ML | xgboost 3.2.0, torch 2.15.0+cpu, torch_geometric 2.8.1 | [p43-first-training-handoff.md](member1/p43-first-training-handoff.md) |
| CPU / RAM / disk | not recorded in a toolchain report yet (P0.2) | - |

**Actor model** ([p1.1-handoff.md](member1/p1.1-handoff.md), [p3-real-cases-handoff.md](member1/p3-real-cases-handoff.md)):

- Accounts: deployer, honest users, one actor. Actor model `unprivileged_eoa`: fixed funding (10 ETH), `max_steps` 4,
  `gas_per_tx` 3,000,000; no impersonation, storage edits, balance edits or node-management calls. Recipe
  validation rejects any recipe that relaxes these.
- Trusted setup (deploy, honest deposits, the single audited funding call) finishes before the actor window. In the
  window only actor transactions and read methods are allowed; every `anvil_*`, `evm_*`, `hardhat_*`, `debug_*`
  call is refused.
- Actor and registry transactions are raw-signed by verifier-held keys in a gitignored `.keystore/`; no unlocked
  dev account signs.
- Recipes may declare a per-step timestamp policy (`time: {step_delay_s}`) shared by both routes.

**Network:** no live RPC and no testnet. All execution is on local Anvil / Forge in isolated workers. The X1 harness
refuses to start without an archive RPC URL (exit 2) ([x1-prep-handoff.md](member1/x1-prep-handoff.md)).

**Team:** two members (ownership in the project instructions), replacing the guide's illustrative four-person plan
([requirements-matrix.md](member2/requirements-matrix.md)).

## 3. Data tiers and how each is counted

The units are different and are never added together (guide p. 5: files, findings and injected defects are not the
same unit).

| tier | unit | how counted | current value | source |
|---|---|---|---|---|
| Inventory | source file | unique by raw sha256 across all indexed datasets (also reported unique by normalised hash) | 811,713 raw-unique; 776,201 normalised | [p4-corpus-handoff.md](member1/p4-corpus-handoff.md) |
| Scan set | source file | 100,000 sources sampled from the inventory, at most 3 per family, from none / resolvable / flattened import status | 100,000 (80,142 families) | [p4-corpus-handoff.md](member1/p4-corpus-handoff.md) |
| Findings | Finding record | scanner output (Slither detector results) normalized to Finding records, schema `0.1.0-proposal`, ids from `auditor.finding_records.identity`. A source with a status other than `scanned` contributes unknown, never zero findings | Corpus scan, final (2026-12-11 00:52:27, `C:/MajorProject/corpus/scan/progress.log` END line): 100,000 / 100,000 sources; 94,875 scanned (findings counted), 3,476 compile_failed, 1,388 compile_blocked, 260 scan_failed, 1 scan_timeout (all unknown, never zero); 4,054,554 findings. Benchmark scan used for training: 43,518 findings | [p42-scan-handoff.md](member1/p42-scan-handoff.md), [p43-first-training-handoff.md](member1/p43-first-training-handoff.md) |
| Labels | ReviewedLabel record | two separate kinds, below | benchmark labels 43,037; verifier labels 0 records (as of PR #37) | [p43-first-training-handoff.md](member1/p43-first-training-handoff.md) |

**Benchmark labels** ([p4-benchmark-labels-handoff.md](member1/p4-benchmark-labels-handoff.md)): automated match of a
Finding to SolidiFI / SmartBugs Curated annotations (detector mapped to the annotated bug type and line span
intersecting the annotation). POSITIVE with `label_source.kind` BENCHMARK_ADJUDICATION, reviewer
`benchmark-annotation-match-v1`. Every other finding on an annotated source is BENCHMARK_UNMATCHED: not a negative.
NEGATIVE_SCOPE is never written from a benchmark. These labels measure agreement with annotations, not
exploitability.

**Verifier labels** (rule `verifier-labels-v1`, `evidence/labels.py`, PR #42; [verifier-labels-handoff.md](member1/verifier-labels-handoff.md)):

- **POSITIVE** (APPROVED) only from an attempt with verdict CONFIRMED, a valid evidence manifest
  (`python -m evidence.validate`: VALID), and a case recipe whose review is accepted: REVIEWED by a named person or
  AUTO_VALIDATED by `automated-validation-v1`.
- **NEGATIVE_SCOPE** only from verdict VERIFIED_NEGATIVE_SCOPE, scoped to its property and environment.
- Everything else is **UNLABELED**: UNCONFIRMED, null verdicts (timeout, build error, infra error, unsupported, not
  scheduled, rejected) and any attempt on an unaccepted recipe.
- Snapshots are immutable (`artifacts/labels/v<N>/`, never overwritten). Snapshot v3 (2026-12-11): 15 POSITIVE,
  0 NEGATIVE_SCOPE, 214 UNLABELED, 0 conflicts; all on test-split or unassigned sources, so 0 training rows.

**Where verifier labels can come from (no leakage).** Every case contract (`verification/cases`, the P1 fixtures and
their variants) belongs to a family forced to TEST, and reference triggers are evaluator-only. Verifier labels on
case contracts therefore stay **test-only**: they are used for evaluation, never as training rows. **Until the upgrade
below lands, verifier labels contribute 0 training rows.**

**Next upgrade (planned): train-split verifier labels.** Generated recipes for scanned **train-split** corpus
contracts, in the two supported property families (re-entrancy and access control), so the verifier can run on
train-split findings and produce train-split labels under the same rules (trusted setup, actor model, independent
oracle, fresh replay, accepted recipe review). Tracked in [status.md](status.md).

Split rule: family-level 70 / 15 / 15 with size strata, seed 20261209; SmartBugs Curated and verification/cases
families forced to TEST; `triage.ml_data.check_no_test_leak` runs on every training input
([p4-corpus-handoff.md](member1/p4-corpus-handoff.md)).

## 4. Verdict semantics

From the shared records (schema `0.1.0-proposal`, pending joint approval):

| field | values |
|---|---|
| `execution_status` | NOT_TESTED, COMPLETED, TIMEOUT, BUILD_ERROR, INFRA_ERROR, UNSUPPORTED, REJECTED |
| `verdict` | CONFIRMED, UNCONFIRMED, VERIFIED_NEGATIVE_SCOPE, or null |
| `label_value` | POSITIVE, NEGATIVE_SCOPE, UNLABELED |

| verdict | allowed `reason_code` |
|---|---|
| CONFIRMED | PROPERTY_VIOLATION_REPLAYED |
| VERIFIED_NEGATIVE_SCOPE | SCOPED_NEGATIVE_REVIEWED |
| UNCONFIRMED | NO_VIOLATION_ESTABLISHED, EVIDENCE_INCOMPLETE, EVIDENCE_CONTRADICTION |
| null | NOT_SCHEDULED, TIME_BUDGET_EXCEEDED, COMPILATION_FAILED, ENVIRONMENT_FAILURE, UNSUPPORTED_TARGET, POLICY_REJECTED |

- CONFIRMED requires a valid initial state, actor actions within scope, a named property violation from the trusted
  oracle, evidence attributed to the target, and a successful fresh replay (guide p. 4). A revert or exit code alone
  is not a verdict.
- UNCONFIRMED is never "safe". Unknown, timed-out or failed attempts are never negatives.
- VERIFIED_NEGATIVE_SCOPE is reserved for an independently established negative for one property in one bounded
  environment (for example a reviewed patched fixture); passing finite tests alone never establishes it.
- `evidence_manifest_ref` is the verifier's object `{path, sha256, hash_algorithm, valid, errors}`; settled in
  [interfaces.md](interfaces.md) (2026-12-16), pending joint approval with the rest of `0.1.0-proposal`.

## 5. Completion tiers T0 / T1 / T2

As defined in the guide's feasibility tiers (p. 8):

| tier | definition (guide) | in this scope |
|---|---|---|
| T0: integration demonstrator | Two defect classes, trusted verifier, scan -> heuristic rank -> bounded agent -> replay evidence, one reviewed feedback batch, local registry and initial paired variants. A milestone, not the finished research claim. | Reached: the first feedback batch (label snapshot v3, 15 APPROVED POSITIVE from the verifier) exists and the loop ran once end to end (PR #40-#43) |
| T1: research baseline | XGBoost plus evaluated slice GNN; documented large-corpus pipeline; independent labels / splits; clean / transformed four-arm study; versioned learning loop; minimal application and reproducibility bundle. | Current claim target; remains the claim until X1 / X2 are delivered |
| T2: planned full delivery | T1 plus bounded historical fork replay (X1) and a Sepolia registry with AuditGate demo (X2); executed after P7, before the final P8 handoff. | Not claimed yet: X1 / X2 are planned after P7 (section 1). The current claim is T1 until both are delivered |
| T3: optional research | Pretraining, active learning, specialists / retrieval, bandits, repair, proposed invariants, MCP. | Out of scope |

Note: the guide (p. 5) also uses T0-T3 for **data** tiers (T0 unlabeled scale, T1 benchmarks, T2 verified learning,
T3 held-out cases). In this repository those map to section 3: inventory / scan set / findings = unlabeled scale,
benchmark labels = benchmarks, verifier labels = verified learning, `verification/cases` families (forced TEST,
reference triggers evaluator-only) = held-out cases.

## 6. Trust model summary

- **Trusted set and lock.** Oracles, recipes, fixtures, accepted case recipes, pinned variants and the trusted
  verifier code are listed with sha256 in `verification/trusted_set.lock.json`. Before anything runs, the attempt
  hashes the live trusted set and compares it with the lock; any difference stops the attempt (INFRA_ERROR, null
  verdict). An unpinned recipe can never yield CONFIRMED ([p1.3-handoff.md](member1/p1.3-handoff.md)). Editing a
  trusted file invalidates older run evidence against the lock.
- **Independent oracle.** Oracles get only a read-only view (balances, `eth_call` at a block the verifier chooses);
  addresses come from the recipe and selectors from the verifier's own compilation. They never read logs, events,
  return values or files produced by the check code. `oracle_id` = property id + oracle file sha256
  ([p1.1-handoff.md](member1/p1.1-handoff.md)).
- **Fresh replay.** Route A (controlled Forge experiment) plus route B (transaction replay on fresh Anvil nodes, two
  fresh replays); CONFIRMED needs every replay to agree; disagreement is EVIDENCE_CONTRADICTION
  ([p1.2-handoff.md](member1/p1.2-handoff.md)). `python -m evidence.validate` checks a bundle independently against
  the lock.
- **Signed registry.** A local AuditRegistry contract stores report commitments; registry and actor transactions are
  signed by verifier-held keys in a gitignored `.keystore/`; `registry verify` re-checks the commitments
  ([p3-handoff.md](member1/p3-handoff.md), [p3-real-cases-handoff.md](member1/p3-real-cases-handoff.md)).
- **Automated case validation** (policy `automated-validation-v1`, `verification/auto_validate.py`). A case recipe
  becomes AUTO_VALIDATED only if all five checks pass: legitimate behaviour on faulty and patched; faulty + reference
  trigger violates on every route B replay with a valid manifest; patched + reference trigger gives UNCONFIRMED /
  NO_VIOLATION_ESTABLISHED; the patch changes 1 to 10 lines; every one of three 14B seed runs reproduced the
  violation on faulty and none on patched. Joins by `finding_id` plus source and recipe sha256, never by name.
  Unknown is never a pass. A person's REVIEWED status is never overwritten. Result as of PR #19: 2 of 23 cases
  ([auto-validation-handoff.md](member1/auto-validation-handoff.md)).
- **Leakage.** Reference triggers and test families stay out of training and agent context; the prompt-hygiene test
  covers every case recipe and reference trigger ([p6-case-growth-handoff.md](member1/p6-case-growth-handoff.md)).
- **Joins.** By source sha256 + category (targets) or `finding_id` + hashes; never by filename or contract name.

## 7. Handoffs

Member 1 ([docs/member1/](member1/)):

- P1: [p1.1-handoff.md](member1/p1.1-handoff.md), [p1.2-handoff.md](member1/p1.2-handoff.md),
  [p1.3-handoff.md](member1/p1.3-handoff.md), [p1-phase-summary.md](member1/p1-phase-summary.md)
- P3: [p3-handoff.md](member1/p3-handoff.md), [p3-real-cases-handoff.md](member1/p3-real-cases-handoff.md),
  [e2e-runner-handoff.md](member1/e2e-runner-handoff.md)
- P4: [p4-case-scaling-handoff.md](member1/p4-case-scaling-handoff.md), [p4-corpus-handoff.md](member1/p4-corpus-handoff.md),
  [p42-scan-handoff.md](member1/p42-scan-handoff.md), [p4-benchmark-labels-handoff.md](member1/p4-benchmark-labels-handoff.md),
  [p43-ml-scaffold-handoff.md](member1/p43-ml-scaffold-handoff.md), [p43-first-training-handoff.md](member1/p43-first-training-handoff.md)
- P5: [p5-model-compare-handoff.md](member1/p5-model-compare-handoff.md), [p5-fix-losses-handoff.md](member1/p5-fix-losses-handoff.md),
  [p5-job-outcome-handoff.md](member1/p5-job-outcome-handoff.md), [p5-multiseed-handoff.md](member1/p5-multiseed-handoff.md)
- P6: [p6-case-growth-handoff.md](member1/p6-case-growth-handoff.md), [p6-variants-handoff.md](member1/p6-variants-handoff.md),
  [p6-variant-pinning-handoff.md](member1/p6-variant-pinning-handoff.md), [auto-validation-handoff.md](member1/auto-validation-handoff.md),
  [case-review-sheet.md](member1/case-review-sheet.md)
- X1 (planned after P7): [x1-prep-handoff.md](member1/x1-prep-handoff.md)
- Audit: [phase1-audit.md](member1/phase1-audit.md)

Member 2 ([docs/member2/](member2/)):

- [handoff.md](member2/handoff.md), [team-workflow.md](member2/team-workflow.md),
  [requirements-matrix.md](member2/requirements-matrix.md), [interfaces-proposal.md](member2/interfaces-proposal.md)
- Scanner and build: [scanner-pilot.md](member2/scanner-pilot.md), [build-preflight.md](member2/build-preflight.md),
  [smartbugs-scanner.md](member2/smartbugs-scanner.md), [smartbugs-pilot.md](member2/smartbugs-pilot.md),
  [smartbugs-compiler-profiles.md](member2/smartbugs-compiler-profiles.md), [finding-identities.md](member2/finding-identities.md),
  [identity-export-status.md](member2/identity-export-status.md)
- Data and ranking: [corpus-families.md](member2/corpus-families.md), [ranking-baselines.md](member2/ranking-baselines.md),
  [combined-ranking.md](member2/combined-ranking.md)
- Evaluation: [evaluation-protocol.md](member2/evaluation-protocol.md)

Backlog: [backlog.md](backlog.md).
