# P5 job outcome: handoff (branch `agents/p5-job-outcome`)

PR #10 (P5 fix losses) was merged with a merge commit (`1d3c44b`). This branch fixes B5-5: a job's outcome now keeps
its strongest verifier result, not its last try.

## Rule (`agent/outcome.py`, one module used by bounded, report and compare)
- A try's label: `CONFIRMED / ...` > `replays violated, pending review` > any other verdict > no verdict.
  "Pending review" means UNCONFIRMED / EVIDENCE_INCOMPLETE on an UNREVIEWED recipe, with every fresh route B replay
  violated (read from the attempt manifest). It is a report label only. The AttemptResult is never upgraded.
- `agent/bounded.run_job`: a CONFIRMED try (REVIEWED recipe) ends the job, as before. A pending-review try
  (UNREVIEWED recipe) now ends the job too, with the note "replays violated, pending review". Every try entry stores
  its `label`. The job outcome is the first CONFIRMED try, else the first pending-review try, else the last try with
  a verdict, else the last try. The outcome stores the `label` too.
- `agent/report.py`: `counts` is per job (strongest try). The new `try_counts` is per try with the same labels, and
  each entry has `testing.try_labels`.
- `agent/compare.py`: computes everything from the run's records: `jobs/*.json`, canonical
  `verification/*/attempt_result.json` and manifests. It no longer uses the report's job outcomes. New columns:
  replays violated (tries) and recorded outcome differs. The second one lists jobs whose recorded outcome attempt is
  not the strongest try, which happens in pre-B5-5 runs.

## Tests
`tests/agents/test_p5_job_outcome.py` (replaces `test_p5_compare.py`):
- Labels: pending needs an unreviewed recipe and every replay violated. A contradiction is never pending.
- Pick: the strongest try wins over the last try, CONFIRMED beats pending, the first pending try wins, and the old
  fallbacks are unchanged.
- Compare recompute: per-job and per-try counts on a pre-B5-5 run layout. Reason codes come from the canonical
  AttemptResult.
- Real chain (container), UNREVIEWED `sb-unprotected0.faulty`: a `changeOwner($actor)` try ends a 3-try job after
  1 try and is the outcome (still UNCONFIRMED / EVIDENCE_INCOMPLETE). A no-violation try first lets the job continue
  to the pending try.

Suites (container mode, `AMASCA_REQUIRE_TOOLCHAIN=1`, `.venv` Python 3.11):
- `tests/agents`: Ran 56 tests in 261.8s, OK (skipped=1, the host-only prerelease-solc test)
- `tests/blockchain`: Ran 125 tests in 508.7s, OK

No trusted file changed (agent/ is not in the lock), so the lock is unchanged.

## demo-p5-fix-14b recomputed from its records (no re-run)
`python -m agent.compare --run-id demo-p3b --run-id demo-p5-14b --run-id demo-p5-fix-14b`

| model | run | jobs | replays violated (jobs) | CONFIRMED (jobs) | pending review (jobs) | replays violated (tries) | recorded outcome differs | rejected proposals | compile failed | env failures | attempts | tokens (prompt+completion) | wall min |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen2.5-coder:7b | demo-p3b | 36 | 3 | 1 | 2 | 5 | 1 | 23 | 20 | 6 | 116 | 104,500+25,866 | 25.7 |
| qwen2.5-coder:14b | demo-p5-14b | 36 | 5 | 1 | 4 | 10 | 4 | 41 | 5 | 3 | 115 | 109,924+24,144 | 67.9 |
| qwen2.5-coder:14b | demo-p5-fix-14b | 36 | 6 | 1 | 5 | 8 | 5 | 7 | 8 | 0 | 113 | 142,698+24,787 | 76.2 |

- demo-p5-fix-14b, per job: CONFIRMED 1 (`Wallet.setOwner` fixture). Pending review 5: sb-reentrance,
  sb-simple-dao, sb-multiowned, sb-unprotected0 and sb-wallet-04-confused-sign (all faulty). The recorded job
  outcomes showed 1 pending. These match the hand count in the P5 fix-losses handoff (6 jobs / 8 tries).
- Per try (105 job tries): NO_VIOLATION 81, pending review 7, COMPILATION_FAILED 8, POLICY_REJECTED 7,
  TIME_BUDGET_EXCEEDED 1, CONFIRMED 1. The 113 attempts also include the 8 NOT_SCHEDULED unsupported targets.
- Recorded outcome differs (5): reentrance t2→t1, simple-dao t3→t1, multiowned t3→t1, unprotected0 t3→t1 (same
  label, earlier try) and wallet-04 t3→t2.
- Under the new stop rule 9 of those tries would not have run (2+2+2+2+1). Their tokens and wall time are still in
  the table, so the resource columns are not what a B5-5 run would cost. Only a re-run measures that.
- No record was rewritten. The registry records and `report.json` of old runs keep the outcome they recorded.

## Limitations
- The old runs' `report.json` still has last-try job outcomes. Only `agent.compare` recomputes them.
- One seed per configuration, as before.

## Next
Review the 6 case recipes with replayed violations; integrate Member 2's scanner and ranker.
