# P0.3 shared interface proposal

Current workflow: use [automated compatibility checks](team-workflow.md).
The manual approval language below records the original proposal. Either
contributor can use these pinned fixtures immediately. Production compatibility
remains to be demonstrated with actual producer and consumer tests.
Version: `0.1.0-proposal`. This is not a supported production wire version.
The four schemas and fixture checker under `schemas/proposals/0.1.0/` are
review artifacts only. No producer or consumer is migrated by this change.
Do not integrate until the team approves fields, examples and semantic rules.
Root/shared documents remain unchanged under the current edit restrictions.
After approval, the team can adopt this proposal into `docs/interfaces.md`.

## Records and types

All fields in each schema are required; unknown fields are rejected. Identifiers
are nonempty opaque strings, not filenames or Solidity contract names. A missing
value uses explicit JSON null only where permitted. Numbers must be finite.
The JSON schema files are the exact structural definitions; the offline checker
adds the semantic rules below. It supports only the keywords used here, not all
of JSON Schema. No dependency file changes are needed.

| Record | Fields and interpretation |
| --- | --- |
| Finding | schema_version, finding_id, source_id, build_id, location, category, scanner |
| RankedCandidate | schema_version, finding_id, model_id, score, score_semantics, rank, budget |
| AttemptResult | schema_version, attempt_id, finding_id, execution_status, verdict, reason_code, oracle_id, environment_id, evidence_manifest_ref, resources |
| ReviewedLabel | schema_version, label_id, finding_id, attempt_ids, label_value, label_source, scope, review_status |

- Finding.location: source-bundle-relative path, nullable function,
  start_line/end_line (inclusive, one-based integers, or both null). End cannot
  precede start. Unknown location does not become a negative.
- Finding.scanner: nonempty array of name, version, rule_id, raw_record_ref.
  Retain every tool observation when normalizing duplicates.
- RankedCandidate.score: finite ranking score, or [0,1] only when semantics is
  CALIBRATED_PROBABILITY. Rank is a positive integer within a declared run.
  Calibration evidence must be supplied separately before probability claims.
- Budget/resources: wall_time_ms (nonnegative number), tokens and attempts
  (nonnegative integers). Budget is the ceiling; resources is measured use.
  Token counts include generation and revisions. No absent cost is silently zero.
  This draft requires measured resources; unknown resource accounting is a
  review decision, not permission to fabricate a zero.
- AttemptResult oracle/environment/manifest references may be null when
  unavailable, but a confirmed or scoped-negative verdict requires all three.
- ReviewedLabel.scope: property_id, environment_id, source_id, build_id,
  attacker_model_ref. Review only applies within this exact scope.
- label_source: kind (BENCHMARK_ADJUDICATION, EXECUTION_REVIEW or PATCH_REVIEW),
  evidence_refs, reviewer_id, reviewed_at (timezone-aware ISO 8601), and
  supersedes_label_id. Reviewer/time/supersession can be null pending review.
  Preserve originals and append superseding labels; never self-supersede.
- review_status: PENDING, APPROVED or REJECTED. Only APPROVED may carry
  POSITIVE/NEGATIVE_SCOPE; every other record must be UNLABELED.
  Approval requires evidence, reviewer and review time. This validates record
  completeness, not reviewer independence or evidence authenticity.

## Execution status, verdict and reason

| execution_status | verdict | reason_code |
| --- | --- | --- |
| NOT_TESTED | null | NOT_SCHEDULED |
| TIMEOUT | null | TIME_BUDGET_EXCEEDED |
| BUILD_ERROR | null | COMPILATION_FAILED |
| INFRA_ERROR | null | ENVIRONMENT_FAILURE |
| UNSUPPORTED | null | UNSUPPORTED_TARGET |
| REJECTED | null | POLICY_REJECTED |
| COMPLETED | CONFIRMED | PROPERTY_VIOLATION_REPLAYED |
| COMPLETED | VERIFIED_NEGATIVE_SCOPE | SCOPED_NEGATIVE_REVIEWED |
| COMPLETED | UNCONFIRMED | NO_VIOLATION_ESTABLISHED, EVIDENCE_INCOMPLETE or EVIDENCE_CONTRADICTION |
| COMPLETED | null | EVIDENCE_INCOMPLETE |

NOT_TESTED has zero execution resources. A failed attempt supplies no security
verdict; the finding remains unresolved. Completed execution without a
demonstrated violation is UNCONFIRMED, not a scoped negative.

CONFIRMED requires an immutable trusted oracle, valid initial state, permitted
attacker actions, target-attributed property violation and successful fresh
replay. Passing generated assertions or printing balance logs is insufficient.
VERIFIED_NEGATIVE_SCOPE requires independent bounded negative evidence, such
as a reviewed patched control and supporting reasoning. Finite fuzz success
or failure of one attack cannot establish it.

## Identity, review and fixtures

Preserve upstream finding_id across ranking, every attempt and every label.
Source/build IDs must bind immutable source bundles and compiler/dependency
configuration. Never infer evidence identity from a basename or contract name.
Each retry gets its own attempt_id. Do not keep just the last attempt.
Execution-reviewed labels reference same-finding, same-environment attempts.
A positive needs a CONFIRMED attempt; a scoped negative needs a
VERIFIED_NEGATIVE_SCOPE attempt. Conflicting verdicts need adjudication.
An approved label is still not automatically training-eligible: family/split,
fixture exclusion, provenance, independence and supersession checks also apply.

All examples are wrapped in an envelope with fixture=true, record_type and
record. The wrapper is review-only, not an added wire field. Fixture data must
never be included in measured results or training snapshots. Actual production
fixture segregation needs an agreed run/dataset manifest.

## Required decisions before approval

1. Approve the above nested structures, nullable values, enums, units and reason
   mapping. The earlier prompt fixed top-level fields, not these nested choices.
2. Approve source/build identity hashing and finding-ID allocation/deduplication.
   Existing seven-column scanner CSVs have no such IDs and cannot be migrated
   by joining filenames. Re-scan or adjudicate against immutable source/builds.
3. Approve the evidence manifest contract: property/attacker scope, trusted
   setup, source/build/compiler/EVM versions, source and execution chain
   identities, model/prompt/seed, generated-code hash, actual traces/receipts,
   artifact hashes and fresh replay result. A string reference alone proves none
   of these. Evidence schema/ABI remain Member 1 review dependencies.
4. Agree where project/family/slice IDs, selection probability/policy, extraction
   flags, run IDs and negative-universe provenance live. The guide requires them;
   this four-record draft does not silently add top-level fields or claim to
   complete the entire guide's minimum metadata.
5. Agree resource accounting for unavailable measurements, cancellation/retries,
   confirmation deduplication by root cause, and negative scope equivalence.
6. Agree fixture segregation, reviewer authority and label-conflict/supersession
   policy, and frozen train/validation/test family manifests.

## Compatibility and approval record

Reject missing/unknown schema versions. No implicit conversion of legacy booleans
or unknown enum values. After approval, pin an exact supported release version;
breaking type/field/semantic changes require a new major version and jointly
reviewed migration fixtures. Even additive fields need an explicit consumer
upgrade while additionalProperties is false.

Approval fields remain unfilled: Member 1 decision/date, Member 2 decision/date,
approved schema checksums, accepted examples, remaining blockers. No approval is
inferred from passing tests. P0.3 and dependent integration remain open.
