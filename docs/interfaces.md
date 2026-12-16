# AMASCA shared interfaces (schema `0.1.0-proposal`)

Shared file (Member 1 and Member 2). Guide deliverable P0.3. The four shared records that cross a component
boundary: **Finding** (scan), **RankedCandidate** (rank), **AttemptResult** (check + verify), **ReviewedLabel**
(learn). This file describes what is on `main`; the machine-readable source of truth is
`schemas/proposals/0.1.0/*.schema.json` plus the cross-field rules in `schemas/proposal_validation.py`
(`validate_proposal`, `validate_fixture_bundle`). Tests: `tests/integration/test_schema_proposal.py`.

## Versioning

- Every record carries `schema_version` = `"0.1.0-proposal"` (a `const`; any other value is rejected).
- **Status: proposal, pending joint approval by both members.** Until both members approve it, the version stays
  `0.1.0-proposal`; approval renames it to `0.1.0` with no field change. Any later field change gets a new version
  directory under `schemas/` and a note in this file; old records are never rewritten.
- Records are closed: no extra top-level fields (`additionalProperties: false` on every object). Extra metadata
  goes in the evidence manifest (AttemptResult) or in a sidecar file (for example `export/index.json`,
  `labels/v<N>/decisions.jsonl`), never into the record.
- Revision inside `0.1.0-proposal` (this file, 2026-12-16): `AttemptResult.evidence_manifest_ref` changed from a
  string to the verifier's reference object (section "Decision: evidence_manifest_ref" below). Before this
  revision no record on disk used the string form (checked below), so no stored record changes meaning.

## Common conventions

| item | rule |
|---|---|
| strings | non-empty after stripping whitespace (`minLength: 1`) |
| `finding_id` | stable id of one scanner observation (Slither: `fd-<16 hex>`, ids from `auditor.finding_records.identity`); case seeds use `case:<category>:<case>:<side>`, fixture findings `fixture:<category>:<Contract.function>` |
| `source_id` | `sha256:<64 hex>` of the raw source bytes. Joins between records are by `finding_id`, `source_id`, `build_id` or hashes, never by file name or contract name |
| `build_id` | `build:sha256:<64 hex>` over source id, compiler and settings |
| times | ISO 8601 with a timezone (`reviewed_at`) |
| resources / budget | `wall_time_ms` number >= 0, `tokens` integer >= 0, `attempts` integer >= 0 (booleans are not integers) |

## Finding

One normalized scanner observation. Unverified: a Finding is never a label.

| field | type | allowed values / rule |
|---|---|---|
| `schema_version` | const | `"0.1.0-proposal"` |
| `finding_id` | string | see conventions |
| `source_id` | string | `sha256:<hex>` of the source |
| `build_id` | string | `build:sha256:<hex>` |
| `location` | object | `{path, function, start_line, end_line}`, all required, no extra keys |
| `location.path` | string | path of the source as scanned |
| `location.function` | string or null | `Contract.function(...)` when known |
| `location.start_line`, `location.end_line` | integer >= 1 or null | inclusive span; both null or both set, `end_line >= start_line` |
| `category` | string | the scanner rule mapped to a defect class where one exists (`reentrancy`, `access-control`, ...; mapping `agent.scan.CATEGORY`), else the rule id (for example `solc-version`) |
| `scanner` | array, >= 1 item, unique | `{name, version, rule_id, raw_record_ref}` each; `raw_record_ref` points into the kept raw output (for example `scan/slither.stdout.json#/results/detectors/0`) |

A source whose scan did not finish (compile_failed, compile_blocked, scan_failed, scan_timeout) has **no** Finding
records; that is unknown, never "zero findings".

## RankedCandidate

One ranked finding from one ranker.

| field | type | allowed values / rule |
|---|---|---|
| `schema_version` | const | `"0.1.0-proposal"` |
| `finding_id` | string | must name an existing Finding |
| `model_id` | string | ranker id, for example `xgboost-ranker:v1 (p5-retrain-v3/unmatched_as_0/seed0)` or `baseline:scanner-severity (triage.ml_data.baseline_scores)` |
| `score` | number (finite) | higher = earlier |
| `score_semantics` | enum | `RANKING_SCORE` (order only) or `CALIBRATED_PROBABILITY` (then `0 <= score <= 1`) |
| `rank` | integer >= 1 | 1 = first |
| `budget` | object | `{wall_time_ms, tokens, attempts}` granted to this candidate |

## AttemptResult

One check attempt judged by the independent verifier (or one finding that was not tested, with the reason).
Written by `verification/attempt.py` as `attempt_result.json` next to its evidence manifest, and by
`agent/records.py` for findings that never reached the verifier; exported per run in `export/attempts.jsonl`
(`evidence/export.py`).

| field | type | allowed values / rule |
|---|---|---|
| `schema_version` | const | `"0.1.0-proposal"` |
| `attempt_id` | string | unique per attempt (`job-<n>-<case>.t<k>`, `<case>.<proposal>.<UTC time>.<hex>`, ...) |
| `finding_id` | string | the finding the attempt is about |
| `execution_status` | enum | `NOT_TESTED`, `COMPLETED`, `TIMEOUT`, `BUILD_ERROR`, `INFRA_ERROR`, `UNSUPPORTED`, `REJECTED` |
| `verdict` | enum or null | `CONFIRMED`, `UNCONFIRMED`, `VERIFIED_NEGATIVE_SCOPE`, `null` |
| `reason_code` | enum | see pairing table |
| `oracle_id` | string or null | `<PROPERTY-ID>@sha256:<oracle file sha256>` |
| `environment_id` | string or null | `env:sha256:<hex>` of the pinned execution environment |
| `evidence_manifest_ref` | object or null | verifier reference object, below |
| `resources` | object | `{wall_time_ms, tokens, attempts}` actually used |

### Status / verdict / reason pairing (enforced by `validate_proposal`)

| `execution_status` | `verdict` | `reason_code` |
|---|---|---|
| `COMPLETED` | `CONFIRMED` | `PROPERTY_VIOLATION_REPLAYED` |
| `COMPLETED` | `VERIFIED_NEGATIVE_SCOPE` | `SCOPED_NEGATIVE_REVIEWED` |
| `COMPLETED` | `UNCONFIRMED` | `NO_VIOLATION_ESTABLISHED`, `EVIDENCE_INCOMPLETE` or `EVIDENCE_CONTRADICTION` |
| `COMPLETED` | `null` | `EVIDENCE_INCOMPLETE` |
| `NOT_TESTED` | `null` | `NOT_SCHEDULED` |
| `TIMEOUT` | `null` | `TIME_BUDGET_EXCEEDED` |
| `BUILD_ERROR` | `null` | `COMPILATION_FAILED` |
| `INFRA_ERROR` | `null` | `ENVIRONMENT_FAILURE` |
| `UNSUPPORTED` | `null` | `UNSUPPORTED_TARGET` |
| `REJECTED` | `null` | `POLICY_REJECTED` |

Further rules:

- Only `COMPLETED` can carry a verdict. A null verdict is unknown, **never a negative**; `UNCONFIRMED` is never
  "safe".
- `CONFIRMED` and `VERIFIED_NEGATIVE_SCOPE` need a non-null `oracle_id`, `environment_id` and
  `evidence_manifest_ref`, and the reference must have `valid: true`.
- `NOT_TESTED` must report all-zero `resources` (see open items: the verifier's own `not_scheduled` record does
  not yet).
- `CONFIRMED` is produced only by the verifier: independent oracle, route A (forge) plus two fresh route B (Anvil)
  replays that agree, on an accepted (REVIEWED / AUTO_VALIDATED) recipe ([scope.md](scope.md), section 4).

### Decision: `evidence_manifest_ref` (settled 2026-12-16)

**Problem.** The schema had `evidence_manifest_ref: string | null`; the verifier (`verification/attempt.py`, a
trusted file) writes an object. `pipeline/run.py` and `evidence/labels.py` worked around it by projecting the
object to its `path` before the schema check, so the hash and validity in the record were never checked
([e2e-runner-handoff.md](member1/e2e-runner-handoff.md), Limitations).

**What the verifier writes** (`verification/attempt.py`, completed attempts and `_null_manifest`):

```json
"evidence_manifest_ref": {
  "path": "artifacts/<run>/verification/<attempt_id>/manifest.json",
  "sha256": "<64 lowercase hex: sha256 of manifest.json>",
  "hash_algorithm": "sha256",
  "valid": true,
  "errors": []
}
```

`path` is repo-relative when the artifacts root is inside the checkout, otherwise absolute. `valid` is the result
of the independent validator (`evidence.validate`) at write time and `errors` its messages (empty exactly when
`valid` is true). A null-verdict attempt still gets a manifest, normally with `valid: false` and the reason in
`errors` ("route B has 0 run(s); two fresh replays are required"). `agent/records.py` writes `null` for findings
that never reached the verifier (UNSUPPORTED_TARGET, NOT_SCHEDULED by top-k, a crashed job).

Survey of the stored records (read-only scan of `artifacts/**/attempt_result.json` in the main checkout,
2026-12-16): 1,873 files, every one an object with exactly the keys `errors, hash_algorithm, path, sha256, valid`;
`hash_algorithm` always `sha256`; `sha256` always 64 characters; `valid: true` always with empty `errors`,
`valid: false` always with at least one error string; all 96 CONFIRMED records have `valid: true`. In the
`export/attempts.jsonl` files the reference is either that object or `null` (UNSUPPORTED and INFRA_ERROR records
written by `agent/records.py`). No record used a string.

**Decision.** The schema follows the verifier (the verifier is trusted code and is not changed for the schema):

- `evidence_manifest_ref` is `object | null`; the object has exactly `path` (string), `sha256` (string, 64
  lowercase hex), `hash_algorithm` (const `"sha256"`), `valid` (boolean), `errors` (array of strings), all
  required, no extra keys. A string is rejected.
- Cross-field rules in `validate_proposal`: `valid == (errors is empty)`; a security verdict needs `valid: true`.
- `pipeline/run.py` and `evidence/labels.py` now check the record exactly as written (the path projection was
  removed). `schemas/proposal_validation.py` gained the `boolean` type for this.
- Tests (`tests/integration/test_schema_proposal.py`): seven new invalid fixtures (string reference, missing
  `hash_algorithm`, extra key, upper-case hash, valid/errors disagreement, CONFIRMED with an invalid manifest,
  non-boolean `valid`); ten real AttemptResult records copied unchanged from `attempt_result.json` files of real
  runs (`tests/integration/fixtures/verifier_attempt_results.json`, nine status / verdict / reason combinations
  including CONFIRMED); and one test that runs the verifier's own record writer
  (`verification.attempt.not_scheduled`, no chain or compiler needed) and validates the record it writes to disk.

## ReviewedLabel

One label for one finding, with its provenance. Written by `evidence/labels.py` (verifier labels, rule
`verifier-labels-v1`, immutable snapshots `artifacts/labels/v<N>/`) and by the benchmark label builder
(`triage/ground_truth.py`, `BENCHMARK_ADJUDICATION`).

| field | type | allowed values / rule |
|---|---|---|
| `schema_version` | const | `"0.1.0-proposal"` |
| `label_id` | string | unique |
| `finding_id` | string | the labelled finding |
| `attempt_ids` | array of strings, unique | AttemptResults the label rests on (may be empty for benchmark labels) |
| `label_value` | enum | `POSITIVE`, `NEGATIVE_SCOPE`, `UNLABELED` |
| `label_source` | object | `{kind, evidence_refs, reviewer_id, reviewed_at, supersedes_label_id}` |
| `label_source.kind` | enum | `BENCHMARK_ADJUDICATION`, `EXECUTION_REVIEW`, `PATCH_REVIEW` |
| `label_source.evidence_refs` | array of strings, unique | for verifier labels `<manifest path>#sha256=<hex>` |
| `label_source.reviewer_id` | string or null | for example `verifier`, `benchmark-annotation-match-v1` |
| `label_source.reviewed_at` | string or null | ISO 8601 with timezone |
| `label_source.supersedes_label_id` | string or null | never its own `label_id` |
| `scope` | object | `{property_id, environment_id, source_id, build_id, attacker_model_ref}`; `attacker_model_ref` is the existing field name for the actor-model reference (sha256 of the actor model) |
| `review_status` | enum | `PENDING`, `APPROVED`, `REJECTED` |

Rules (`validate_proposal` / `validate_fixture_bundle`):

- A label other than `UNLABELED` must be `APPROVED`; `APPROVED` needs `reviewer_id`, a timezone-aware
  `reviewed_at` and at least one evidence reference.
- `EXECUTION_REVIEW` with a value other than `UNLABELED` needs `attempt_ids`; `POSITIVE` needs a CONFIRMED attempt,
  `NEGATIVE_SCOPE` a VERIFIED_NEGATIVE_SCOPE attempt; failed or unresolved attempts can never supply a label;
  opposite verdicts on the same finding need adjudication.
- `scope.source_id` / `build_id` must match the Finding; `scope.environment_id` must match each referenced
  attempt.
- Benchmark labels are POSITIVE or UNLABELED only (`BENCHMARK_UNMATCHED` findings stay UNLABELED); NEGATIVE_SCOPE is
  never written from a benchmark ([scope.md](scope.md), section 3).

## Open items

- **Joint approval** of `0.1.0-proposal` (both members), including this revision of `evidence_manifest_ref`.
  `schemas/` and `tests/integration/` are Member 2 folders; this revision was made on a Member 1 branch at the owner's
  request and needs her review.
- **NOT_TESTED resources.** `verification.attempt.not_scheduled` writes `resources.attempts = 1` and a non-zero
  `wall_time_ms` for a NOT_TESTED / NOT_SCHEDULED record; the schema rule "an untested record cannot claim execution
  resources" rejects it (seen in the stored record `demo-p5-14b/.../reentrancy-faulty.not-scheduled...` and in a
  fresh call, both in the tests). The verifier is trusted code and was not changed here; options are a verifier
  change after the current lock work lands (`attempts: 0`, bookkeeping time outside `resources`) or a schema rule
  that allows bookkeeping time. Effect today: such a record fails the schema check in `evidence.labels` and stays
  UNLABELED (correct outcome, not a negative). Records written by `agent/records.py` for untested findings use zeros
  and pass.
