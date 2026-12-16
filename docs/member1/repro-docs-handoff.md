# Reproduction and interfaces (P8.2, P0.3): handoff (branch `blockchain/repro-docs`)

From `main` at `2632fdc`, rebased on `cced990` (PR #46, Mythril adapter). No trusted verifier file was changed
(`python -m verification.lock --check`: `LOCK OK`).

## Files

| file | change |
|---|---|
| `README.md` | rewritten: the pipeline as it is on `main` (scan / rank / check / verify / learn), numbers with sources, main commands, layout, what is missing (from `docs/status.md`), claim T1 target per `docs/scope.md` |
| `docs/reproduction.md` | new: fresh-clone steps (Windows, Linux where obvious), external dependencies, keystore, lock first + CRLF warning, offline verifier demo, one contract, batch, labels, corpus funnel, training, measured costs with sources |
| `docs/toolchain.md` | new: pins and digests copied from `verification/toolchain.py`, `solc_pins.json`, `sandbox.py`, `agent/scan.py`, `slither.Dockerfile`; Python pins and unpinned imports with measured versions; machine facts; smoke tests with real output |
| `docs/interfaces.md` | new: Finding, RankedCandidate, AttemptResult, ReviewedLabel field by field; enums and the status / verdict / reason pairing; versioning; the `evidence_manifest_ref` decision; open items |
| `schemas/proposals/0.1.0/AttemptResult.schema.json` | `evidence_manifest_ref`: `string | null` -> `object | null`, object `{path, sha256, hash_algorithm: "sha256", valid: boolean, errors: [string]}`, all required, closed |
| `schemas/proposal_validation.py` | `boolean` type; rules: sha256 64 lowercase hex, `valid == (errors empty)`, a security verdict needs `valid: true` |
| `schemas/proposals/0.1.0/invalid.fixtures.json` | +7 invalid AttemptResult cases (string ref, missing key, extra key, upper-case hash, valid / errors disagreement, CONFIRMED with an invalid manifest, non-boolean `valid`) |
| `tests/integration/test_schema_proposal.py` | invalid fixtures now checked against their `expected_error`; new class `VerifierAttemptResultTests` (3 tests) |
| `tests/integration/fixtures/verifier_attempt_results.json` | new: 10 AttemptResult records copied unchanged from real `attempt_result.json` files (`demo-p5-14b`, `batch-20261211b`), 9 status / verdict / reason combinations |
| `pipeline/run.py`, `evidence/labels.py` | the path projection before the schema check is removed: the record is checked as the verifier wrote it |
| `tests/blockchain/test_verifier_labels.py` | the stub reference gains `hash_algorithm` (as the verifier writes it) |
| `docs/status.md` | rows P0.3 and P8.2, blocked-work note |
| `docs/scope.md` | the open `evidence_manifest_ref` note now points to `docs/interfaces.md` |

`schemas/` and `tests/integration/` are Member 2 folders; the schema revision was made here at the owner's request
and needs her review (joint approval of `0.1.0-proposal` was open anyway).

## evidence_manifest_ref: what was checked

Read-only scan of `artifacts/**/attempt_result.json` in the main checkout (2026-12-16): 1,873 records, all with an
object reference with exactly `errors, hash_algorithm, path, sha256, valid`; `hash_algorithm` always `sha256`;
`sha256` always 64 characters; `valid: true` always with empty `errors`, `valid: false` always with error strings;
all 96 CONFIRMED records `valid: true`. Exports (`export/attempts.jsonl`): the object or `null`
(`agent/records.py` for UNSUPPORTED / INFRA_ERROR findings that never reached the verifier). No string reference
anywhere, so the schema now follows the verifier. Decision text: `docs/interfaces.md`.

## Commands and real output (2026-12-16, `.venv` Python 3.11.15, `AMASCA_ISOLATION=host`)

```
python -m unittest discover -s tests/integration
.................
Ran 17 tests in 1.482s   (after the rebase)
OK

python -m unittest discover -s tests/pipeline
Ran 19 tests in 2.687s
OK

python -m verification.lock --check
LOCK OK

python -m unittest discover -s tests/data              (after the rebase on cced990)
Ran 190 tests in 15.194s
OK (skipped=1)

python -m unittest discover -s tests/blockchain        (host mode, no AMASCA_REQUIRE_TOOLCHAIN; before the rebase,
                                                        which changed no file under verification/ or tests/blockchain)
Ran 193 tests in 395.744s
OK (skipped=6)
```

Smoke and demo commands (details in `docs/toolchain.md` section 4):

- `toolchain.versions()`: solc `0.8.28+commit.7893614a.Windows.msvc`, anvil / forge / cast `1.8.1`;
  `require_pinned` OK; all 10 pinned host solc binaries present with matching sha256.
- `solc-0.8.28 --bin verification/fixtures/Vault.sol`: exit 0.
- `python -m slither verification/fixtures/Vault.sol --solc <solc 0.8.28> --json ...`: `success: true`;
  `reentrancy-eth` 1, `low-level-calls` 1; process exit code 127 with results present.
- `python -m verification.run --recipe verification/recipes/reentrancy-faulty.json --proposal
  verification/reference/reentrancy-drain.json --run-id repro-smoke-reentrancy`: COMPLETED / CONFIRMED /
  PROPERTY_VIOLATION_REPLAYED, 25,799 ms; `python -m evidence.validate <attempt dir>`: `VALID`; the record passes
  `validate_proposal` under the revised schema.
- Same with `reentrancy-patched.json`: COMPLETED / UNCONFIRMED / NO_VIOLATION_ESTABLISHED, 25,757 ms.
- `python -m pipeline.batch --run-id repro-dry --dry-run`: 40 would run, 102 skipped unaccepted (same as
  `verifier-labels-handoff.md`).
- Not run here (Docker, Ollama not started; no GPU jobs): container isolation, Slither image build, Ollama warm-up,
  `pipeline.run`, the batch itself, retrain, funnel (needs the corpus); `tests/agents` and `tests/ml` were not
  re-run (no file they test changed).

## Limitations

- The docs are checked on the development machine only; no clean clone on a second machine.
- Hardware and version facts in `docs/toolchain.md` section 3 are from this one machine.
- The real-record fixture holds absolute and repo-relative paths of the main checkout; it is used only for schema
  checks, never as measured data.

## Unresolved

- **NOT_TESTED resources divergence (new finding).** `verification.attempt.not_scheduled` writes
  `resources.attempts = 1` and a non-zero `wall_time_ms` for a NOT_TESTED / NOT_SCHEDULED record; the schema rule
  "an untested record cannot claim execution resources" rejects it (stored record and a fresh call, both in the new
  tests, which pin the current behaviour). Not fixed: the verifier is trusted code and another branch is changing the
  lock. Effect: such records stay UNLABELED in `evidence.labels` (correct, never a negative).
- Fresh `pip install -r requirements.txt -r triage/requirements-ml.txt` not tested; several imported packages are
  unpinned (list in `docs/toolchain.md`).
- On Linux, `python -m verification.solc_fetch` rewrites the trusted `solc_pins.json` with a different host entry
  (lock mismatch); the verifier on Linux is untested.
- No offline `pipeline.run` mode (the agent stage always needs a model provider); the offline demo is the verifier
  with the reference trigger.
- Model card, dataset card and licence notes (P8.2) not written.
- Joint approval of `0.1.0-proposal`, including this revision.

## Next

1. Member 2 reviews the schema revision and `docs/interfaces.md`; joint approval renames the version to `0.1.0`.
2. After the lock work lands: decide the NOT_TESTED resources rule (verifier `attempts: 0`, or a schema rule for
   bookkeeping time) and update the test that pins it.
3. Clean-clone run by Member 2 following `docs/reproduction.md` (closes B1-7); model and dataset cards.
