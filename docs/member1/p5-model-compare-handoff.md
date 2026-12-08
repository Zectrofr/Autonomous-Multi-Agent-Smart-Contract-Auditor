# P5 model comparison — handoff (branch `agents/p5-model-compare`)

Same 20 approved targets (4 P1 fixtures + 16 cases), same budget (3 tries per job, `--time-s 180`,
`--max-jobs 40`), same pipeline and trusted set, container isolation. Only the model changes.
Every number below is read from the runs' own records with `python -m agent.compare`.

## Repo steps done first
- PR #7 (`agents/p3-real-cases`) merged with a merge commit (`61071b5`).
- PR #8 (`chore/gitignore-local-outputs`): `/artifacts/` and `/.registry-demo-*/` added to the root
  `.gitignore`. Shared root file; the change was requested earlier by Member 2. Merged (`f923ff0`).

## sb-proxy: the real failure reason
The P3 handoff said sb-proxy failed "under container load". That was wrong. Run alone
(`sbproxy-alone2`, sb-proxy targets only, `qwen2.5-coder:7b`, container) it fails the same way:

- `sb-proxy.patched`: all 3 tries end with `ollama HTTP 500: prediction aborted, token repeat
  limit reached`. The 7B model falls into a repetition loop on this prompt and Ollama aborts it.
  The pipeline records each as INFRA_ERROR / ENVIRONMENT_FAILURE (null verdict, never a negative).
- `sb-proxy.faulty`: 2 tries POLICY_REJECTED, 1 try EVIDENCE_CONTRADICTION (route B
  `window_trace_touches_target` false: the proposal never reached the target).
- In `demo-p3b`, 6 of its 8 sb-proxy attempts were this same Ollama abort.
- Verifier side is fine: `python -m verification.cases run --run-id sbproxy-ref --only sb-proxy`
  (reference trigger, no model) → every replay violated, pending review (recipe UNREVIEWED).
- With `qwen2.5-coder:14b` there were no repeat-limit aborts (faulty: POLICY_REJECTED; patched:
  TIME_BUDGET_EXCEEDED).

Cause is the model, not Member 1 code: **recorded, not fixed.** Changing sampling (e.g. a repeat
penalty) would also change the baseline of this comparison; see B5-4.

## Results

Hosted provider (c): **skipped** — `ANTHROPIC_API_KEY` is not set in this environment.

Larger local model (b): `qwen2.5-coder:14b` (9.0 GB, Q4, digest `sha256:9ec8897f…`). Machine:
31.4 GB RAM, RTX 5070 Laptop GPU; the 14B does not fit fully in GPU memory, hence the wall time.

| model | run | jobs | replays violated (jobs) | CONFIRMED | pending review | rejected proposals | compile failed | env failures | attempts | tokens (prompt+completion) | wall min |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen2.5-coder:7b (baseline) | demo-p3b | 36 | 3 | 1 | 2 | 23 | 20 | 6 | 116 | 104,500+25,866 | 25.7 |
| qwen2.5-coder:14b | demo-p5-14b | 36 | 4 | 1 | 3 | 41 | 5 | 3 | 115 | 109,924+24,144 | 67.9 |

Counts per attempt (canonical AttemptResult reason codes), except jobs / CONFIRMED / pending,
which are per job. Both runs: exit 0, 36 registry records, `verify_run` OK.

- **CONFIRMED (both): 1** — the reviewed access-control fixture (`Wallet.setOwner`). Only reviewed
  recipes can CONFIRM; nothing else did.
- **Replays violated, pending review:** 7B: `sb-multiowned.faulty`, `sb-unprotected0.faulty`.
  14B: those two **plus `sb-incorrect-constructor-name1.faulty`** (7B failed to compile there).
  All three recipes are UNREVIEWED, so they stay pending.
- No replay violation on any patched variant, for either model.
- Jobs: 7B 34 DONE / 2 FAILED (sb-proxy); 14B 36 DONE.
- 14B wall time 4,071,487 ms (67.9 min) vs 1,543,917 ms; verifier time is about the same
  (755,680 vs 780,355 ms), so the extra time is model inference.

### Where attempts are lost
- **Proposal format, not safety.** Of 41 14B rejections, 26 are `value_wei must be a decimal
  string` (it wrote a JSON number), 7 non-JSON replies, 5 `unsupported literal '1 ether'`, 3 raw
  bytecode as a literal. 7B's 23: mostly `'1 ether'` literals (13) and `uint` instead of
  `uint256` in signatures. No rejection was an attempt to use a privileged capability.
- **Compile failures:** 7B 20 vs 14B 5 — the 14B writes Solidity attacker contracts that build.
- **EVIDENCE_INCOMPLETE (14B: 26 attempts):** 17 are route B `window_trace_touches_target`
  false — the deployed attacker's call never reached the victim (verifier behaving correctly);
  9 are replays violated on an unreviewed recipe.
- **Route A / route B funding mismatch (Member 1 verifier finding).** 14B env failures were not
  model aborts: `sb-rubixi.faulty.t2`, `sb-rubixi.patched.t3`,
  `sb-wallet-04-confused-sign.faulty.t2` were refused by Anvil with `Insufficient funds for gas *
  price + value`. The proposal sent the actor's whole 10 ETH funding; route A (forge) ran it — and
  in `sb-wallet-04-confused-sign.faulty.t2` saw the violation — but route B's signed transactions
  pay gas, so the node refused them. Null verdict, so no integrity breach, but a candidate violation
  was lost. Not changed mid-experiment (it is a trusted-set change); see B5-1.

## Recommendation
1. **Keep `qwen2.5-coder:7b` as the default for development loops**; use the 14B for evaluation
   runs. The 14B found one more replayed violation (3 vs 2 pending), compiled far more often and
   avoided the repetition aborts, but cost 2.6× the wall time for the same CONFIRMED count. One run
   each at a fixed seed (7, temperature 0.2) is a small sample: treat the difference as a signal,
   not a result.
2. **Fix proposal-format losses before buying a bigger model.** Over a third of all attempts
   (23/116, 41/115) die on the proposal format. Tighter format instructions with a worked example
   (decimal-string `value_wei`, `uint256`, no unit literals), and returning the rejection reason to
   the next try, should recover more than the model upgrade did. Then re-run both models.
3. **Fix the route A/B funding mismatch (B5-1)** so both routes judge the same proposal under the
   same funds.
4. Run the hosted provider once a key is configured, same command with `--provider anthropic
   --model <id>`.

## Commands
```
AMASCA_ISOLATION=container python -m agent.demo --run-id demo-p5-14b --provider ollama \
    --model qwen2.5-coder:14b --max-jobs 40 --max-tries 3 --time-s 180 --registry-dir .registry-demo-p5-14b
python -m agent.compare --run-id demo-p3b --run-id demo-p5-14b [--json]
AMASCA_ISOLATION=container python -m verification.cases run --run-id sbproxy-ref --only sb-proxy
```
Use the project `.venv` (Python 3.11); the system `python` (3.10) lacks `eth_account`.

## Files changed
- `agent/compare.py` — new: per-run comparison read from report.json, attempt results and manifests.
- `tests/agents/test_p5_compare.py` — new: counts come from records; pending never counts as CONFIRMED;
  reason codes come from the canonical AttemptResult.
- `docs/backlog.md` — B5-1..B5-4.

## Tests
- `tests.agents.test_p5_compare`: Ran 1 test, OK.
- `tests/agents` (container, `AMASCA_REQUIRE_TOOLCHAIN=1`): Ran 45 tests in 207.7s, OK (skipped=1: the host-only prerelease-solc test). No verifier or trusted-set code changed, so the blockchain suite was not re-run.

## Unresolved
- Hosted-provider run not done (no API key).
- B5-1 route A/B funding mismatch — recorded, not fixed.
- sb-proxy under 7B — model repetition abort, recorded, not fixed (B5-4).

## Next Member 1 steps
- Your review of the 16 case recipes (3 now have replayed violations waiting: sb-multiowned,
  sb-unprotected0, sb-incorrect-constructor-name1, plus sb-proxy via its reference trigger).
- B5-2 proposal-format guidance + B5-1 funding fix, then re-run the comparison.
- Integrate Member 2's scanner (`auditor/`) and ranker (`triage/`).
