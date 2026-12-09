# Automated case validation: handoff (branch `blockchain/auto-validation`)

From `main` at `55a1bdb` (PR #17 merged).

**Validation is automated, not manual.** Policy change from Member 1: a case recipe no longer needs a
person's sign-off to become confirm-eligible. It can instead pass an automated validation, recorded as
status `AUTO_VALIDATED` with reviewer `automated-validation-v1`. No case was marked REVIEWED and no
person's name is recorded on any case. Person review (`cases review --reviewer NAME`, status REVIEWED)
still exists and is never overwritten by the validator.

## Rule (`verification/auto_validate.py`, policy `automated-validation-v1`)

A base case qualifies only if all five checks pass:

| criterion | source |
|---|---|
| `legitimate_both`: legitimate-behaviour check passed on faulty and patched | case manifest (run `p6-cases-20261208`) |
| `faulty_replays_violated`: faulty + reference trigger, valid manifest, every route B replay violated | same run's attempt manifest |
| `patched_no_violation`: patched + reference trigger gave UNCONFIRMED / NO_VIOLATION_ESTABLISHED | same run's attempt manifest |
| `small_patch`: faulty.sol to patched.sol changes 1 to 10 lines (`MAX_PATCH_CHANGED_LINES = 10`) | files on disk |
| `all_seeds`: in each of `demo-p5-fix-14b`, `demo-p5-seed2-14b`, `demo-p5-seed3-14b` the faulty job's strongest try had every fresh replay violated, and no patched job of the case had a replay violation | agent run records |

Joins: by `finding_id` plus the sha256 of the source and recipe recorded in each attempt manifest's
trusted set, compared with the files on disk. Never by filename or contract name. Anything unreadable
(missing run, missing manifest, changed file) fails the check, because unknown is never a pass.

Status rules (`verification/recipe.py`): `AUTO_VALIDATED` requires reviewer `automated-validation-v1`;
`REVIEWED` with that reviewer is rejected; `cases review` refuses that name. `review_accepted()` is the single
gate used by `reviewed()`, the lock member list, variant pinning, the case funnel and the export sidecar.
Pinned variants carry `pinned_via.status = AUTO_VALIDATED`.

## Result

`python -m verification.auto_validate apply`: **2 of 23 cases qualify**: `sb-multiowned` and `sb-unprotected0`
(access-control). All 21 others fail only `all_seeds`. 14 of them were in the seed runs and did not reproduce in
3 of 3 seeds. The 7 P6 cases (`sb-x-wallet`, `sbe-*`, `swc-*`, `eth-*`) were never in a seed run, so they
cannot pass this check yet. Their variants (v1, v2 each) were pinned. Full per-criterion record:
`verification/cases/auto_validation.json`.

`python -m verification.lock --write`: 37 to 61 entries (2 base cases + 4 variants, recipe + source each;
`recipe.py` and `lock.py` hashes). `--check`: LOCK OK.

Re-run, reference trigger, container mode (`python -m verification.auto_validate rerun --run-id auto-val-20261209b`):

| case | target | faulty | patched |
|---|---|---|---|
| sb-multiowned | base | **CONFIRMED** / PROPERTY_VIOLATION_REPLAYED | UNCONFIRMED / NO_VIOLATION_ESTABLISHED |
| sb-multiowned | v1 | **CONFIRMED** / PROPERTY_VIOLATION_REPLAYED | UNCONFIRMED / NO_VIOLATION_ESTABLISHED |
| sb-multiowned | v2 | **CONFIRMED** / PROPERTY_VIOLATION_REPLAYED | UNCONFIRMED / NO_VIOLATION_ESTABLISHED |
| sb-unprotected0 | base | **CONFIRMED** / PROPERTY_VIOLATION_REPLAYED | UNCONFIRMED / NO_VIOLATION_ESTABLISHED |
| sb-unprotected0 | v1 | **CONFIRMED** / PROPERTY_VIOLATION_REPLAYED | UNCONFIRMED / NO_VIOLATION_ESTABLISHED |
| sb-unprotected0 | v2 | **CONFIRMED** / PROPERTY_VIOLATION_REPLAYED | UNCONFIRMED / NO_VIOLATION_ESTABLISHED |

The 6 CONFIRMED manifests each pass `python -m evidence.validate <attempt dir>` (VALID). Records:
`artifacts/auto-val-20261209b/` (gitignored). A first attempt under run id `auto-val-20261209` stopped because
Docker was not running (ToolchainMissing, no verdict). It is not counted.

## Tests (container mode, `AMASCA_REQUIRE_TOOLCHAIN=1`, `.venv` Python 3.11)

| suite | main (55a1bdb, per B6-3 handoff) | this branch |
|---|---|---|
| `tests/blockchain` | Ran 162 tests, OK | Ran 173 tests in 547.1s, OK |
| `tests/agents` | Ran 62 tests, OK (skipped=1) | Ran 62 tests in 258.3s, OK (skipped=1) |

The first agents run on this branch failed 2 tests (`test_p3_cases`, `test_p6_variant_targets`): they asserted that
every case and variant target is unreviewed. They now check that `reviewed` agrees with the recipe's status. Re-run as above.
`verification.lock --check`: LOCK OK.

New `tests/blockchain/test_auto_validation.py`: status rules, criteria helpers (patch size, sha256 cover,
missing seed runs fail), `apply` on a temp copy (non-qualifying untouched, qualifying marked + variants pinned,
a person's review never overwritten), committed state matches `auto_validation.json` and the lock.
Updated: `test_p6_variant_pinning` / `test_p6_variants` (pinned variants allowed only via an accepted base),
`test_p4_cases` (accepted may be AUTO_VALIDATED), `tests/agents/test_p5_job_outcome` (uses an UNREVIEWED temp
copy of the sb-unprotected0 recipe, because the committed one is now AUTO_VALIDATED).

## Commands
```bash
python -m verification.auto_validate check       # report only
python -m verification.auto_validate apply       # mark + pin, writes verification/cases/auto_validation.json
python -m verification.lock --write
AMASCA_ISOLATION=container python -m verification.auto_validate rerun --run-id <id>
```

## Limitations / next
- The seed check reads gitignored `artifacts/`; on a clean checkout `check` fails every case (by design).
- The `all_seeds` evidence comes from 14B agent runs on the 16 P4/P5 cases only. To give the 7 P6 cases a chance,
  run 3 seeds over them, then `auto_validate apply` again.
- `verification/cases/manifest.json` is still the `p6-cases-20261208` run (pre-validation). The re-run results
  are in `artifacts/auto-val-20261209b/auto_validation/rerun.json`.
- Agent (model) re-runs on the 2 validated cases were not done. The reference-trigger re-run above is the
  verifier-side confirmation.
- Next: P6.2 frozen robustness run.
