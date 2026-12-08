# P5 fix losses: handoff (branch `agents/p5-fix-losses`)

PR #9 (P5 model comparison) was merged with a merge commit (`dd0872c`). This branch fixes B5-1, B5-2 and B5-3,
then re-runs the 14B comparison on the same 20 targets with the same budget.

## 1. B5-1: route A/B funding (fixed)
- `verification/chain.py`: the actor's window transactions use a fixed, recorded gas price
  `ACTOR_GAS_PRICE_WEI = 2 gwei`. This covers signed raw transactions and the harness's unlocked path.
- `verification/recipe.py`: `actor_funding(recipe)` gives the gas allowance
  `max_steps × gas_per_tx × ACTOR_GAS_PRICE_WEI` (0.024 ETH for the current recipes). `deploy()` funds the actor
  with `funding_wei + allowance`. The rule comes from the recipe and the verifier, never from the proposal. It is
  recorded in `route_b/run-N/setup.json` (`actor_funding`) and in the manifest (`setup_audit.route_B[].actor_funding`).
- `verification/proposal.py`: extra funds alone would let route B spend more than route A, so the executor treats
  `balance − (allowance − gas paid so far)` as spendable. That equals the route A balance exactly, because a forge
  prank pays no gas. If a step's value exceeds it, the step is not sent. It is recorded as `insufficient_funds` and
  the run continues, as a failed value call does in route A.
- Tests (`tests/blockchain/test_p5_fix_losses.py`):
  - Spending exactly `funding_wei` succeeds on route A (`step.0.success = 1`) and on both route B replays.
  - Spending `funding_wei + 1` fails on route A (`0`) and is `insufficient_funds` on both replays.
  - Both cases end COMPLETED / UNCONFIRMED / NO_VIOLATION_ESTABLISHED.

## 2. B5-2: proposal format losses
- Prompt: the template is now `p5-proposal-v2`. The rules are stricter:
  - `value_wei` must be a JSON string of decimal digits: no JSON number, no unit words, no hex.
  - Only the exact types `uint256`, `address` and `bool`. No aliases such as `uint`.
  - Signatures list the parameter types only.
  - No bytecode in args.
  - One worked example (a made-up target, not a hint), which a test checks is a valid proposal.
- Parser (`agent/bounded.py`, `normalize_proposal`): the only normalisation is that a non-negative JSON integer
  `value_wei` becomes its decimal string. Floats, `"1e18"`, `"1 ether"`, hex, negatives, bools and integer args are
  left as written, so the verifier still rejects them. Each normalisation is recorded in `generator.normalizations`
  in the manifest and in the job's try entry.

**What each change would have fixed in demo-p5-14b.** I re-parsed every recorded POLICY_REJECTED response; each one
was checked against its `response_sha256`.

| rejection class (demo-p5-14b, 41) | count | fixed by normalisation | addressed by the new prompt rules |
|---|---|---|---|
| `value_wei` not a decimal string | 26 | **0** | 26 |
| non-JSON reply | 7 | 0 | 0 (the format rules were already in v1) |
| `'1 ether'` literal in args | 5 | 0 | 5 |
| raw bytecode as an arg literal | 3 | 0 | 3 |

**Correction to the P5 handoff:** it said the 26 `value_wei` rejections were JSON numbers. They are all the
string `"1 ether"`: `value_wei` is a JSON string in every one of them. So the lossless normalisation recovers none
of them, and it must not, because guessing units is forbidden. In demo-p3b (7B, 23 rejections) it would also have
fixed 0. There, 13 were `'1 ether'` args, 5 were signature/ABI types (`uint`, `$victim` and `2 ether` inside a
signature), 2 were `"1 ether"` in `value_wei`, 2 were non-JSON and 1 used a bad call target. The prompt's effect can
only be measured by re-running, which section 5 does.

## 3. Attribution labelling (B5-3, fixed)
- `verification/decide.py`: if no replay shows a violation and the only failed attribution check is
  `window_trace_touches_target`, the result is UNCONFIRMED / NO_VIOLATION_ESTABLISHED. The explanation names the
  failed check. `decision.checks.attribution_ok` stays false, and the new `attribution_failed_checks` lists the
  failed checks per run. `attribution.json` per run is unchanged.
- If a violation is seen, every attribution check is still required (EVIDENCE_CONTRADICTION otherwise). Any other
  failed check, or a missing check detail, is still a contradiction.
- `redecide` reads the per-run checks from `attribution.json`, so the independent re-decision uses the same rule.
- Tests: `AttributionWithoutViolation` covers both directions, other failed checks, and the case with no check detail.

## 4. Lock and suites
- `python -m verification.lock --write`: 37 entries. Only the 8 changed trusted files changed hash (attempt,
  chain, decide, harness, proposal, recipe, redecide, replay). No case recipe became pinned, and all 16 stay
  UNREVIEWED. `--check`: LOCK OK.
- Results with `AMASCA_REQUIRE_TOOLCHAIN=1`, `.venv` Python 3.11:

| mode | tests/blockchain | tests/agents |
|---|---|---|
| host | Ran 125 tests in 503.5s, OK | Ran 49 tests in 220.3s, OK |
| container | Ran 125 tests in 501.7s, OK | Ran 49 tests in 218.3s, OK (skipped=1, the host-only prerelease-solc test) |

## 5. 14B re-run (`demo-p5-fix-14b`)
Same 20 targets, `--max-tries 3 --time-s 180 --max-jobs 40`, container mode, `qwen2.5-coder:14b` (same digest).
Exit 0, 36 registry records, `verification: OK []`. Table from `python -m agent.compare`:

| model | run | jobs | replays violated (jobs) | CONFIRMED | pending review | rejected proposals | compile failed | env failures | attempts | tokens (prompt+completion) | wall min |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen2.5-coder:7b | demo-p3b | 36 | 3 | 1 | 2 | 23 | 20 | 6 | 116 | 104,500+25,866 | 25.7 |
| qwen2.5-coder:14b | demo-p5-14b | 36 | 4 | 1 | 3 | 41 | 5 | 3 | 115 | 109,924+24,144 | 67.9 |
| qwen2.5-coder:14b | demo-p5-fix-14b | 36 | 2 | 1 | 1 | 7 | 8 | 0 | 113 | 142,698+24,787 | 76.2 |

Attempt reason codes (fix run): NO_VIOLATION_ESTABLISHED 81, EVIDENCE_INCOMPLETE 7 (all replays violated on an
unpinned recipe), POLICY_REJECTED 7, COMPILATION_FAILED 8, NOT_SCHEDULED 8, TIME_BUDGET_EXCEEDED 1,
PROPERTY_VIOLATION_REPLAYED 1. There were no EVIDENCE_CONTRADICTION and no ENVIRONMENT_FAILURE. 11 attempts got
the new label (no violation, target not reached). Before this change they would have been EVIDENCE_CONTRADICTION.

- **Rejections 41 → 7.** The 7 are 6 × `"1 ether"` in `value_wei` and 1 × a wrong property_id. The prompt fixed
  most of the format losses. The normalisation fired 0 times.
- **Env failures 3 → 0.** The 3 old ones were all the B5-1 funding refusal.
- **Compile failures 5 → 8, and prompt tokens +30%** because the system prompt is longer. Verifier time rose
  from 755.7 s to 1,162.7 s, because more proposals now reach the chain.
- **The job-level "replays violated" count fell from 4 to 2. That count hides results.** A job keeps trying after
  a replay-violated try on an unreviewed recipe (it stops only on CONFIRMED). `agent/bounded._pick_outcome` then
  reports the last try's verdict. Counting jobs with any replay-violated try, read from the manifests:

| run | jobs with a replay-violated try | which (try numbers) |
|---|---|---|
| demo-p3b | 3 | access-faulty (1), sb-multiowned.faulty (1), sb-unprotected0.faulty (1,2,3) |
| demo-p5-14b | 5 | access-faulty (1), sb-incorrect-constructor-name1.faulty (1,2), sb-multiowned.faulty (1,2,3), sb-unprotected0.faulty (1,2,3), sb-wallet-04-confused-sign.faulty (1) |
| demo-p5-fix-14b | 6 | access-faulty (1), sb-multiowned.faulty (1), sb-unprotected0.faulty (1,2,3), sb-wallet-04-confused-sign.faulty (2), **sb-reentrance.faulty (1)**, **sb-simple-dao.faulty (1)** |

  sb-reentrance and sb-simple-dao are the first reentrancy cases to show a replayed violation in any run.
  sb-incorrect-constructor-name1 had none this time; with one seed, that is sampling variance. No patched variant
  showed a violation in any run. Each of these is still "pending review" at best: only reviewed and pinned recipes
  can CONFIRM, and CONFIRMED is still only the reviewed `Wallet.setOwner` fixture.

## Commands
```
python -m verification.lock --write && python -m verification.lock --check
AMASCA_ISOLATION=host|container AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/blockchain
AMASCA_ISOLATION=host|container AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/agents
AMASCA_ISOLATION=container python -m agent.demo --run-id demo-p5-fix-14b --provider ollama \
    --model qwen2.5-coder:14b --max-jobs 40 --max-tries 3 --time-s 180 --registry-dir .registry-demo-p5-fix-14b
python -m agent.compare --run-id demo-p3b --run-id demo-p5-14b --run-id demo-p5-fix-14b
```

## Files changed
- `verification/chain.py`, `recipe.py`, `proposal.py`, `replay.py`, `harness.py`: B5-1.
- `verification/decide.py`, `redecide.py`, `attempt.py`: attribution labelling, plus per-run attribution checks and
  actor funding in the manifest.
- `verification/trusted_set.lock.json`: regenerated.
- `agent/bounded.py`: prompt v2 and `normalize_proposal` / `parse_response_ex`.
- `tests/blockchain/test_p5_fix_losses.py`, `tests/agents/test_p5_format.py`: new.
- `docs/backlog.md`: B5-1..B5-3 marked done; B5-5 and B5-6 added.

## Limitations
- One run per configuration at seed 7. The before/after difference is a signal, not a result.
- The prompt change and the verifier fixes landed together, so their effects on the counts are not separated
  (except rejections and env failures, which map directly).
- The job-level outcome hides replay-violated tries (B5-5). It is not fixed here, so the comparison stays
  like-for-like.
- 6 `"1 ether"` `value_wei` rejections remain. They need feedback or the model, never unit guessing.

## Next Member 1 steps
1. B5-5: make the job outcome keep the strongest evidence (a replay-violated try over a later no-violation one), or
   stop the job after replays violate on an unreviewed recipe. Then update `agent.compare`.
2. Review the case recipes: sb-unprotected0, sb-multiowned, sb-incorrect-constructor-name1, sb-wallet-04,
   sb-reentrance and sb-simple-dao now have replayed violations waiting.
3. Integrate Member 2's scanner and ranker.
