# Member 2 local handoff

Current coordination instructions are in [the two-assistant workflow](bot-workflow.md).
They supersede the historical manual sign-off steps below.

Date: 2026-12-03. Task IDs: P0.3 schema proposal; P2.2 ground-truth correction;
evaluation guardrails supporting P7 (not a P7 experiment).

## Authority and inspected state

Read all 23 pages of AMASCA_Final_Implementation_Guide.pdf. The user-supplied
Desktop copy and the workspace output/pdf copy have identical SHA-256:
`60601a84f45a2d254e622dac580a2aa8de1673ee70c34e2383283d387f684126`.
Read the referenced chat's complete Member 2 allocation and strict Git rules.
Latest user restrictions limit edits to Member 2-owned directories, including
documentation under docs/member2; shared root documents remain unchanged.

Local clone: Autonomous-Multi-Agent-Smart-Contract-Auditor in the AMASCA workspace.
Inspected main commit: `8209f72dea4c94737143cad6d4c8ef0c5dcde54c`.
The clone began clean. No repository AGENTS.md, docs/interfaces.md or
docs/status.md existed at this revision. Read README, dependency declarations,
scanner schema/reporting, ground truth/ranking, evaluation, dashboard and
Member 1 execution/label code. Existing code and outputs are prototype evidence,
not passed gates.

No commits, staging, pushes, merges, rebases, PRs, branch changes, Git identity
changes or remote writes were performed. The repository was downloaded into a
new local clone; all subsequent tracked changes stay in Member 2-owned paths.

## Changes

- triage/ground_truth.py: separate annotation overlap from security truth;
  all unadjudicated findings remain unknown; malformed annotations warn.
- triage/rank.py: block legacy line-derived training before writing scores.
  Reviewed labels and family splits are prerequisites; optional logistic
  baseline and required future XGBoost/GNN comparison are not replaced.
- auditor/scan.py: report annotation proximity instead of TP/FP/FPR; retain
  scanner findings even when annotation files are absent; retain exclusions.
- eval/harness.py: remove filename/contract joins, execution-derived truth,
  failed-attempt demotions, synthetic reference anchor and in-sample training.
  Inventory legacy inputs; provide unknown/abstention-aware metric helpers.
- eval/README.md and docs/member2/evaluation-protocol.md: corrected semantics
  and the remaining independent-evaluation requirements.
- data/fp_report.md and eval/gap_report.md: prepend invalid-legacy notices;
  preserve original historical tables.
- dashboard/build.py and dashboard/index.html: stop regeneration of invalid
  claims and visibly archive the existing dashboard. This is a temporary
  research-integrity guard, not a completed new dashboard.
- schemas/proposals/0.1.0/: four JSON schemas, valid fixture bundle and invalid
  example; schemas/proposal_validation.py: offline structural/semantic checks.
- tests/data, tests/ml, tests/evaluation, tests/integration: regression checks.
- docs/member2: schema approval proposal, protocol, requirements matrix,
  this handoff and repeatable test runner.

## Inputs and outputs

Consumed: guide; repository code; corpus annotation JSON; unchanged
data/findings.csv, data/labels.csv and triage/scores.csv.
Read-only inventory found 3,212 finding rows and nine legacy execution-summary
rows (one reported true, eight reported false). These aggregate rows do not
preserve individual attempts or establish independently verified confirmations.
All 3,212 finding rows remain unlabeled for security evaluation. Eligible
training labels: zero. Precision/recall/FPR and verified confirmation count:
unavailable, not zero-valued measured outcomes.

Schema version: **0.1.0-proposal**, unapproved and not integrated.
No data, model or measured-result artifacts were generated. No scanner,
LLM, Solidity execution, historical replay or blockchain publication was run.
Future outputs must use artifacts/<run_id>/<component>/ with immutable run
identity, not overwrite legacy files. Current scanner's legacy output default
and Member 1 output paths still need a jointly reviewed migration.

## Reproduction and validation

From the local repository root:

```text
python -B docs/member2/run_checks.py
python -B -m eval.harness
python -B -m triage.rank
git diff --check
```

The rank command intentionally exits 2 with "Training blocked", preserving
triage/scores.csv. The inventory command exits 0, prints blocked evaluation
status and null metrics, and leaves the historical gap report untouched.
The dashboard builder intentionally refuses regeneration and preserves the
archived page.

Test environment: Windows, Python 3.10.11 standard library. The repository asks
for Python 3.11 and declares Solidity/ML dependencies; this local suite does not
validate that toolchain, scikit-learn, Slither, Mythril or Foundry. The proposal
checker handles only the JSON Schema keywords used in these files; full
standards-based validator/CI adoption needs dependency review.

Actual final results: **24 tests passed** (data 3, ML 1, evaluation 6,
integration/proposal 14). Training and dashboard guards were exercised in
subprocesses; tests verify they preserve existing output bytes. Valid reviewed
positive/scoped-negative fixtures, unknowns, failed attempts, duplicate IDs,
scope mismatches, malformed records, missing evidence and invalid probabilities
were checked. `git diff --check` passed; Git emitted only a Windows line-ending
conversion notice for eval/README.md. No Solidity verification was performed.

## Member 1 review findings and requested handoff

1. agent/sandbox.py:338 returns passed=True on generated test Success;
   agent/run_agent.py:541 and :556 convert that into confirmed=True.
   Required: immutable independent property check, valid setup/attacker scope
   and successful fresh replay before CONFIRMED. Generated tests cannot grade
   themselves. Supply positive, patched and tamper/replay controls.
2. agent/sandbox.py:378-405 extracts generated logs and falls back to
   "forge test passed and the drained-balance invariant held" when values
   are absent. Required: missing or contradictory evidence must not confirm;
   supply authentic trace/state artifacts bound to target, oracle and environment.
3. agent/labels.py:31-52 stores only contract/class/boolean/aggregate attempts;
   agent/run_agent.py:577 writes false after failures. Required: preserve
   each attempt separately with upstream finding_id, execution_status, nullable
   verdict, reason and evidence references. False is not NEGATIVE_SCOPE.
4. agent/sandbox.py:263 launches forge directly; the inspected code does not
   establish the guide's disposable worker isolation, immutable oracle or
   restricted privileged-call boundary. A path allowlist alone is insufficient.
   Request isolation and forbidden-action test evidence before agent execution.

These are static code-review findings, not results of executed exploits.
Member 1 files remain unchanged. No issue/comment was sent.

Review docs/member2/interfaces-proposal.md and its six explicit decisions.
Approve exact fields, IDs, units, reasons, fixture segregation, evidence
contract and compatibility before any dependent scanner/ranker/agent migration.
Then provide independently reviewed property labels, immutable family manifests
and evidence bundles. Shared docs/status.md and docs/interfaces.md adoption must
be handled in an authorized joint step.

## Gate status and limitations

Local semantic regression checks can pass without completing P0/P2/P7.
P0.3 remains **pending joint approval**, with evidence metadata/run-family
contracts still open. P2.2 correction removes unsafe assumptions but benchmark
category matching, an adjudicated sample and negative universe remain pending.
No joint phase is complete. Legacy frontend internals remain archived, and its
dynamic evaluator is disabled. No model quality, exploit yield, false-positive
rate or blockchain security improvement is claimed.
