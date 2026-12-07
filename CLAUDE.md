# AMASCA: Autonomous Multi-Agent Smart Contract Auditor

B.Tech research project. Pipeline: scan → rank → generate test case → verify → learn.
Spec: `AMASCA_Final_Implementation_Guide (claude optimized).pdf` in `C:\MajorProject` (one level above this repo, not committed).
Use the guide's neutral wording: check sequence, reference trigger, actor, faulty/patched fixture.

## Ownership
- **Member 1 (Blockchain & Verification):** agent/, exploits/, verification/, evidence/, contracts/, tests/blockchain/, tests/agents/, docs/member1/.
- **Member 2 (Data, ML & Evaluation):** auditor/, triage/, eval/, dashboard/, data/, schemas/, tests/data/, tests/ml/, tests/evaluation/, tests/integration/, docs/member2/.
- **Shared (both must agree):** root files, .github/, docs/status.md, docs/interfaces.md.

## Integrity rules (non-negotiable, never deferred)
- Never invent counts, results or passing tests.
- Unknown, timed-out or failed attempts are never negatives.
- CONFIRMED only after the independent oracle plus a fresh replay.
- No joins by filename or contract name.
- Test families and reference triggers stay out of training and generation context.
- Outputs go to `artifacts/<run_id>/<component>/`.

## Shared records (schema `0.1.0-proposal`, pending joint approval)
- **Finding:** finding_id, source_hash, build_hash, project_id, family_id, file, function, span, category, tool, tool_version, tool_confidence, slice_id.
- **RankedCandidate:** finding_id, model_id, rank, score, score_semantics, probability, selection_reason, budget.
- **AttemptResult:** attempt_id, finding_id, execution_status, verdict, reason_code, oracle_id, environment_id,
  evidence_manifest_ref {path, sha256, hash_algorithm, valid, errors}, resources {wall_time_ms, tokens, attempts}, fixture;
  also run_id, case_id, property_id, trusted_set_sha256, proposal_id, generator, actor_privileges, budget, seed, routes,
  decision_checks, explanation, created_at.
- **ReviewedLabel:** label_id, finding_id, benchmark_annotation, execution_verdict, adjudication, label_origin, property_id,
  scope, reviewer, timestamp, supersedes (never overwrite original evidence).

Allowed values (source of truth: `verification/verdicts.py`):
- `execution_status`: EXECUTED, TIMEOUT, BUILD_ERROR, INFRA_ERROR, UNSUPPORTED, REJECTED, NOT_TESTED.
- `verdict`: CONFIRMED, UNCONFIRMED, VERIFIED_NEGATIVE_SCOPE, or null when nothing executed.
- `reason_code` with a verdict: CONFIRMED → PROPERTY_VIOLATION_REPLAYED;
  UNCONFIRMED → NO_VIOLATION_ESTABLISHED | EVIDENCE_INCOMPLETE | EVIDENCE_CONTRADICTION;
  VERIFIED_NEGATIVE_SCOPE → NO_VIOLATION_ESTABLISHED.
- `reason_code` with null verdict: TIME_BUDGET_EXCEEDED, COMPILATION_FAILED, ENVIRONMENT_FAILURE,
  UNSUPPORTED_TARGET, POLICY_REJECTED, NOT_SCHEDULED.

## Working priority: BUILD FIRST
- Get each phase working end to end with real tests, then move on.
- Skip cosmetic refactors, renames, wording polish and minor cleanups; log them in `docs/backlog.md` instead.
- Improvement and perfection come after the pipeline is built.
- The integrity rules above are never deferred.

## Workflow
- At the start of a task, read the latest `docs/member1/` or `docs/member2/` handoff and `docs/status.md`.
- Work on a task branch; small commits.
- Finish every task with a handoff: files changed, command, real test output, limitations, next step.

## Toolchain
- Foundry 1.8.1 (may live in `~/.foundry/bin`, not on PATH), solc 0.8.28, Python 3.11 preferred.
- Tests: `python -m unittest discover -s tests/blockchain -v`
