# Joint sign-off: items that need Member 2's decision

Guide P0 requires the scope, the interfaces and the capability matrix to be agreed by both members before the final
runs. This file lists exactly what is waiting for Member 2's sign-off, where to look, what to check and which
decisions are possible. **Every item is pending**; none is signed off by this file. Member 1 has proposed each item;
a sign-off is recorded only when Member 2 states her decision (PR review comment or a line in her handoff) and both
agree.

How to record a decision: change the item's "state" line in a PR from `pending` to `agreed (<date>, PR #n)`,
`agreed with changes (<date>, PR #n: <what>)` or `rejected (<date>: <reason>)`, with both members on the PR.

## Summary

| # | item | file(s) | state |
|---|---|---|---|
| 1 | Scope, assumptions, tiers, trust model | `docs/scope.md` | pending |
| 2 | Proposal schema `0.1.0-proposal` (four records, enums, fixtures) | `schemas/proposals/0.1.0/`, `docs/interfaces.md` | pending |
| 3 | `evidence_manifest_ref` revision (object instead of string) | `docs/interfaces.md` (Decision section), `schemas/proposals/0.1.0/AttemptResult.schema.json` | pending |
| 4 | NOT_TESTED resources divergence | `docs/interfaces.md` (Open items) | pending |
| 5 | Capability matrix | `docs/member1/capability-matrix.md` | pending |
| 6 | Console joint review | `app/`, `docs/member1/console-handoff.md`, `docs/member1/console-demo-path.md` | pending (not blocking) |

## 1. `docs/scope.md` (P0.1)

- **File:** [scope.md](../scope.md) (drafted 2026-12-10; "Joint file; draft pending agreement of both members").
- **What to check:**
  - Section 1: in-scope list (two defect classes: re-entrancy and access control), X1 / X2 planned after P7 as part of
    the full delivery, X3-X6 / T3 out of scope.
  - Section 2: hardware, LLM, isolation, toolchain and actor-model assumptions (actor `unprivileged_eoa`, 10 ETH,
    `max_steps` 4, `gas_per_tx` 3,000,000).
  - Section 3: data tiers and how each is counted (unknown is never negative).
  - Section 4: verdict semantics (CONFIRMED only after the independent oracle plus fresh replay).
  - Section 5: completion tiers; the current claim is **T1 until X1 and X2 are delivered**.
  - Section 6: trust model (lock, oracle independence, replay, signed registry, `automated-validation-v1`).
  - Counts in the file are as of 2026-12-10 (e.g. "2 of 23 cases" AUTO_VALIDATED in section 6; status.md now shows 6):
    decide whether to refresh them before sign-off.
- **Decision options:** agree as written; agree after a count refresh; request changes (name the section); reject.
- **State:** pending.

## 2. Proposal schema `0.1.0-proposal` (P0.3)

- **Files:** `schemas/proposals/0.1.0/` (`Finding`, `RankedCandidate`, `AttemptResult`, `ReviewedLabel` schemas,
  `valid.fixtures.json`, `invalid.fixtures.json`), `schemas/proposal_validation.py`,
  `tests/integration/test_schema_proposal.py`, [interfaces.md](../interfaces.md) (record reference, enums, status /
  verdict / reason pairing). `schemas/` and `tests/integration/` are Member 2 folders.
- **What to check:**
  - Field lists and "no extra top-level fields; extra metadata goes in the evidence manifest".
  - Enums: `execution_status`, `verdict`, `reason_code` pairing, `label_value`, `score_semantics`.
  - Fixtures cover each rule; `python -m unittest discover -s tests/integration` passes.
  - Pending extension proposed by Member 1: `label_value` `BENCHMARK_UNMATCHED`, allowed only with `label_source.kind`
    BENCHMARK_ADJUDICATION ([p4-benchmark-labels-handoff.md](p4-benchmark-labels-handoff.md)); decide in or out of
    `0.1.0`.
- **Decision options:** approve as `0.1.0` (rename from `0.1.0-proposal`); approve with changes; approve without the
  `BENCHMARK_UNMATCHED` extension; reject.
- **State:** pending.

## 3. `evidence_manifest_ref` revision

- **File:** [interfaces.md](../interfaces.md), section "Decision: `evidence_manifest_ref` (settled 2026-12-16)";
  `schemas/proposals/0.1.0/AttemptResult.schema.json`.
- **What changed:** the schema had `evidence_manifest_ref: string | null`; the verifier (trusted code) writes an
  object `{path, sha256, hash_algorithm, valid, errors}`. The revision makes the schema follow the verifier. It was
  made on a Member 1 branch at the owner's request and needs Member 2's review.
- **What to check:** the object fields and their rules in interfaces.md; that consumers (`evidence/labels.py`,
  `pipeline/run.py`) no longer project the object to a path; fixtures for the object form.
- **Decision options:** accept the object form; accept with field changes; revert to a string (then the verifier
  output needs an adapter and the hash / validity is not checked by the schema).
- **State:** pending.

## 4. NOT_TESTED resources divergence

- **File:** [interfaces.md](../interfaces.md), "Open items"; [repro-docs-handoff.md](repro-docs-handoff.md),
  "Unresolved".
- **Finding:** `verification.attempt.not_scheduled` writes `resources.attempts = 1` and a non-zero `wall_time_ms` for a
  NOT_TESTED / NOT_SCHEDULED record; the schema rule "an untested record cannot claim execution resources" rejects
  it. Effect today: such records stay UNLABELED in `evidence.labels` (correct, never a negative). Records from
  `agent/records.py` use zeros and pass.
- **Decision options:**
  - (a) verifier change: `attempts: 0`, bookkeeping time outside `resources` (trusted-file change: needs
    `lock --write` and a re-run of the accepted-target batch, as for snapshot v5);
  - (b) schema change: allow bookkeeping time for NOT_TESTED (attempts still 0 or 1, to be fixed in the rule);
  - (c) keep as is and document the rejection as intended.
- **State:** pending.

## 5. Capability matrix (P0.1)

- **File:** [capability-matrix.md](capability-matrix.md) (refresh of
  [requirements-matrix.md](../member2/requirements-matrix.md), built from [phase1-audit.md](phase1-audit.md) and
  [status.md](../status.md)).
- **What to check:** one row per capability (scanning, data, C1 / C2 ranking, agents, execution, verification,
  learning, robustness, reporting, X1, X2); required vs optional; owner M1 / M2 / Joint (in particular the M2 rows:
  P5.1 labels, P6.2 metrics, P7.3 report, P8.1 Dashboard v2); acceptance artifact path or "missing";
  no status higher than status.md shows.
- **Decision options:** agree; agree with owner or artifact changes (name the rows); reject. If agreed, decide
  whether it replaces `docs/member2/requirements-matrix.md` (Member 2's file) or both stay with a pointer.
- **State:** pending.

## 6. Console joint review (P8.1)

- **Files:** `app/` (API and web), [console-handoff.md](console-handoff.md),
  [console-demo-path.md](console-demo-path.md); run `python -m app.serve`.
- **What to check:** the user workflow the guide names: submission, progress, ranked findings, verdict / reason,
  evidence download, replay, registry verification; that labels and wording match the verdict semantics (no
  "safe" claim from UNCONFIRMED); whether Dashboard v2 (her open task) is still needed or is covered by the console.
- **Status in status.md:** "complete (console frozen 2026-12-18; joint review by Member 2 pending, not blocking)".
- **Decision options:** accept the console as the P8.1 user workflow; accept with listed changes (into the backlog,
  console stays frozen until both agree); keep Dashboard v2 as a separate deliverable.
- **State:** pending (not blocking).

## Not in this list

- Member 2's open PR #39 needs a keep / close decision (GitHub, 2026-12-18: #39 open; #23 closed unmerged; #33
  merged; status.md still lists #23 and #33 as open). PR decisions are not sign-off items.
- B1-7 (clean clone on a second machine): her run follows [clean-clone-checklist.md](clean-clone-checklist.md) on the
  P8.2 cards PR (#73); it is closed only after that run and both members agree.
