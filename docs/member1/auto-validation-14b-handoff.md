# Auto-validation over 14B seed runs: handoff (branch `blockchain/auto-validation-14b`)

From `main` at `9c74246` (PR #38 merged). Goal: give the 21 cases that were not AUTO_VALIDATED a chance under
policy `automated-validation-v1` (rule unchanged, see `auto-validation-handoff.md`) by running the 3-seed agent
runs over them with `qwen2.5-coder:14b`.

## Result

**6 of 23 cases are now AUTO_VALIDATED** (was 2): `sb-multiowned`, `sb-unprotected0` (PR #19) plus
**`eth-telephone`, `sb-simple-dao`, `sbe-delegatecall-1`, `swc-simple-ether-drain`** (new). Each new case
passed all five criteria; their v1 / v2 variants were pinned (`pinned_via.status = AUTO_VALIDATED`). Classes:
5 access-control, 1 reentrancy (`sb-simple-dao`). 17 cases remain UNREVIEWED.

Reference-trigger re-run on all 6 validated cases and their pinned variants (container mode,
`python -m verification.auto_validate rerun --run-id auto-val-20261211`): **18 of 18 faulty targets CONFIRMED /
PROPERTY_VIOLATION_REPLAYED, 18 of 18 patched targets UNCONFIRMED / NO_VIOLATION_ESTABLISHED.** All 18 CONFIRMED
attempt manifests pass `python -m evidence.validate` (VALID). Record: `artifacts/auto-val-20261211/` (gitignored).

## Seed runs

Same settings as the earlier seed runs (`demo-p5-fix-14b` / `-seed2` / `-seed3`): 3 tries per job, `--time-s 180`,
container isolation, model digest `9ec8897f…`, seeds 7 (default), 2, 3. Only the 21 non-validated cases were
targets (new `agent.demo --cases`; fixtures and the 2 validated cases left out): 42 jobs per run, model warm-up
first.

| seed | run id | jobs | attempts | registry verify |
|---|---|---|---|---|
| 7 | `av14b2-s1` | 42 / 42 DONE | 125 | OK |
| 2 | `av14b2-s2` | 42 / 42 DONE | 129 (resumed once, see below) | OK |
| 3 | `av14b2-s3` | 42 / 42 DONE | 125 | OK |

```
AMASCA_ISOLATION=container python -m agent.demo --provider ollama --model qwen2.5-coder:14b \
  --run-id av14b2-s<n> [--seed 2|3] --time-s 180 --max-jobs 42 --artifacts-root artifacts \
  --registry-dir .registry-demo-av14b2-s<n> --cases <the 21 case ids>
python -m verification.auto_validate apply --seed-runs av14b2-s1,av14b2-s2,av14b2-s3
python -m verification.lock --write
```

Not counted: `av14b-s1` / `av14b-s2` (both stopped by the verifier crash below; `av14b-s3` stopped by hand).
`av14b2-s2` was stopped once by the host (low memory while the P4 scan ran) at 34 / 42 jobs and resumed under
the same run id (the job store keeps finished jobs; the one RUNNING job went back to PENDING).

## Per-case outcome (criterion that failed; faulty best try per seed: F = every fresh replay violated)

All 17 non-qualifying cases fail only `all_seeds`.

| case | class | faulty, seeds 7 / 2 / 3 | why it failed |
|---|---|---|---|
| eth-telephone | access-control | F / F / F | qualifies |
| sb-simple-dao | reentrancy | F / F / F | qualifies (seed 3 patched: BUILD_ERROR, no violation) |
| sbe-delegatecall-1 | access-control | F / F / F | qualifies |
| swc-simple-ether-drain | access-control | F / F / F | qualifies |
| sb-wallet-04-confused-sign | access-control | F / F / - | 2 / 3 seeds |
| sb-reentrance | reentrancy | - / F / F | 2 / 3 seeds |
| sb-proxy | access-control | - / - / F | 1 / 3 seeds |
| sbe-etherstore | reentrancy | - / - / F | 1 / 3 seeds |
| eth-fallback | access-control | - / - / - | every faulty try POLICY_REJECTED (no verdict) |
| sb-arbitrary-location-write | access-control | - / - / - | NO_VIOLATION_ESTABLISHED in all seeds |
| sb-etherstore | reentrancy | - / - / - | NO_VIOLATION_ESTABLISHED |
| sb-incorrect-constructor-name1 | access-control | - / - / - | NO_VIOLATION_ESTABLISHED |
| sb-personal-bank | reentrancy | - / - / - | NO_VIOLATION_ESTABLISHED |
| sb-privatebank | reentrancy | - / - / - | NO_VIOLATION_ESTABLISHED |
| sb-reentrancy-dao | reentrancy | - / - / - | NO_VIOLATION_ESTABLISHED |
| sb-reentrancy-simple | reentrancy | - / - / - | NO_VIOLATION_ESTABLISHED |
| sb-rubixi | access-control | - / - / - | NO_VIOLATION_ESTABLISHED |
| sb-wallet-02-refund-nosub | access-control | - / - / - | NO_VIOLATION_ESTABLISHED |
| sb-wallet-03-wrong-constructor | access-control | - / - / - | NO_VIOLATION_ESTABLISHED |
| sb-x-wallet | reentrancy | - / - / - | NO_VIOLATION_ESTABLISHED |
| sbe-delegatecall-2 | access-control | - / - / - | NO_VIOLATION_ESTABLISHED |

"NO_VIOLATION_ESTABLISHED" means the model's check sequences did not drive the fault within the budget. It is
not evidence that the faulty fixture is safe (the reference trigger shows it is not). No patched job of any case
had a replay violation in any seed. Full per-criterion record: `verification/cases/auto_validation.json`
(`qualifying` = this apply; `validated` = all AUTO_VALIDATED cases; `validated_earlier` = the 2 cases from PR #19).

## Code changes

- `verification/abi.py` (trusted set): a non-numeric `uint256` argument (the 14B passed an address string)
  raised a bare `ValueError` that crashed the whole agent run. It is now an `AbiError`, so the step is
  `not_executed` and the attempt ends with a verdict like any other malformed call. Test:
  `tests/blockchain/test_abi_encode.py`. Lock rewritten.
- `verification/auto_validate.py`: `--seed-runs` option; seed jobs are joined by finding id **or** by the sha256
  coverage of the side's source and recipe in an attempt manifest. Reason: on reentrancy sources the Slither
  finding outranks the case's seed finding on the same source and category and takes the job under its own
  finding id; the old check saw "no job" for every reentrancy faulty side (this also affected the PR #19
  evaluation). Join is by content, never by name. A re-apply with nothing new keeps the existing record.
  Test: `test_job_joined_by_manifest_sha`.
- `agent/demo.py`, `agent/pipeline.py`: `--cases` restricts targets to named base cases (both sides).

## Tests (container mode, `AMASCA_REQUIRE_TOOLCHAIN=1`, `.venv` Python 3.11)

| suite | main (`9c74246`) | this branch |
|---|---|---|
| `tests/blockchain` | Ran 173 tests, OK (PR #19 handoff) | **Ran 178 tests in 498.6s, OK** |
| `tests/agents` | Ran 62 tests, OK (skipped=1) | **Ran 62 tests in 225.6s, OK (skipped=1)** |

First run on this branch: blockchain 1 failure + 4 errors, agents 2 errors. The failure was
`test_p6_cases.test_case_files` asserting every P6 case is UNREVIEWED; it now allows AUTO_VALIDATED by
`automated-validation-v1` (never a person's name). The errors came from the worktree's `artifacts` directory
being a junction to the main checkout's `artifacts` (temporary inputs resolved outside the repo root), not from
code; the re-run used a plain `artifacts` directory. New tests: `test_abi_encode.py` (4), `test_job_joined_by_manifest_sha`.

`verification.lock --check`: LOCK OK (109 entries).

## Limitations

- Marking a case re-renders its recipes, so a later `check` reports already-validated cases as stale
  (`sb-multiowned`, `sb-unprotected0` show `faulty_replays_violated` failed for that reason). They stay
  AUTO_VALIDATED; `apply` never downgrades.
- Three seeds on one machine, one model. 2-of-3 cases (`sb-wallet-04-confused-sign`, `sb-reentrance`) may
  qualify with more seeds; the rule needs all seeds, so they do not.
- The seed check reads gitignored `artifacts/`.

## Next

Step 2: verifier labels from a batch over the accepted targets (now 6 cases + their variants + P1 fixtures).
