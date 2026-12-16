# New-contract report and demo (handoff)

Branch `blockchain/demo`, from `main` at `b5b865c` (PR #48 generated recipes). Part B: a clearer `pipeline.run`
report with an explicit per-finding **test status**, a runnable `docs/demo.md` walkthrough for three contracts,
and a fresh demo contract the generator can fill.

Neutral wording throughout (original / control, check sequence, reference trigger, actor, faulty / patched).

---

## 1. What changed

### Report test-status column (`pipeline/run.py`, `pipeline/stages.py`, `agent/pipeline.py`)
- `pipeline.run.test_status(row, generation)` maps every finding to one phrase:
  - `tested: case recipe` / `tested: variant` / `tested: fixture` / `tested: generated recipe (<review status>)`
  - `not tested: ranked below top-k (NOT_SCHEDULED)`
  - `not testable: no template for category X` (generator has no template), or
    `not testable: UNSUPPORTED_TARGET (<generator skip reason>)` (the generator tried and skipped).
- `render_markdown` now prints a header note **"Not tested and not testable findings are unknown, not safe."**,
  labels the score column **"model score"** (ranking prediction, not a verdict), and shows the `verdict /
  reason_code` only for tested findings (`-` otherwise). `test_status` is also stored on each `report.json` row.
  "pending review" is rendered for a generated recipe whose replays all violated but is still UNREVIEWED.
- `review_status` is carried from the matched target through the select entry and summary into the report row,
  so a generated recipe's row shows its review status.
- **Generator fallback fix**: the in-pipeline generator (`RealStages.generate_recipes`) needs the flagged
  contract name, but the shared/proposal Finding location has no `contract` field (schema forbids it). It now
  takes `internal_locs` (finding_id -> the internal finding's location, which carries the contract) from
  `pipeline.run`, so the fallback can actually build a recipe from a live Slither finding. Before this fix it
  always skipped with `FLAGGED_FUNCTION_NOT_FOUND`.

### Demo assets
- `docs/demo/RewardPool.sol` -- a small reward pool written for the demo (NOT from the corpus). `withdraw`
  pays before reducing the recorded balance; the generator fills the reentrancy template from it.
- `docs/demo.md` -- the three-contract walkthrough (exact commands + expected / real report lines).

### Tests (`tests/pipeline/test_e2e_runner.py`)
- `TestStatus`: every test-status branch (job kinds, generated review status, not-scheduled, no-template,
  generator-skip reason, generatable-but-no-skip).
- `ReportRendering`: a run with a testable case-recipe finding **and** a ranked-but-not-testable finding; the
  not-testable finding renders as unknown (verdict `None`, test status `not testable: no template ...`), and
  the report.md carries the header note and the "model score" label.
- `GenerateFallback`: the generator fallback resolves the contract name from the internal finding (reaches the
  generator), and records a skip (never crashes) when there is no internal contract.

---

## 2. Commands (the demo, real output)

Setup: `export PATH="$HOME/.foundry/bin:/c/MajorProject/AMASCA/.venv/Scripts:$PATH"`, `AMASCA_ISOLATION=auto`,
`python -m verification.lock --check` -> `LOCK OK`.

```bash
# (a) known case faulty -> CONFIRMED (14B)
python -m pipeline.run --contract verification/cases/sb-multiowned/faulty.sol \
    --run-id demo-multiowned-faulty --provider ollama --model qwen2.5-coder:14b --top-k 5 --max-tries 3

# (b) patched -> UNCONFIRMED / NO_VIOLATION_ESTABLISHED (14B)
python -m pipeline.run --contract verification/cases/sb-multiowned/patched.sol \
    --run-id demo-multiowned-patched --provider ollama --model qwen2.5-coder:14b --top-k 5 --max-tries 3

# (c) fresh contract: build a generated recipe, then run the pipeline
python -m verification.generate from-file docs/demo/RewardPool.sol \
    --category reentrancy --function RewardPool.withdraw --contract RewardPool --out artifacts/generated
python -m pipeline.run --contract docs/demo/RewardPool.sol --run-id demo-rewardpool \
    --provider ollama --model qwen2.5-coder:14b --top-k 5 --max-tries 3
# (c) v2 acceptance (makes CONFIRMED possible): 2 seeds + control replay
python -m pipeline.batch_generated --run-id demo-rewardpool-batch \
    --gen-dirs artifacts/generated/gen-167d247b3072f3dd --provider ollama --model qwen2.5-coder:14b --seeds 7 2
```

Real output captured on this branch (scripted/mock provider; AMASCA_ISOLATION=auto, Docker up):

- generator `from-file`: `{"gen_id": "gen-167d247b3072f3dd", ..., "changed_lines": 5}` (exit 0: both compile,
  control patch 5 lines, legitimate check passes on original and control).
- `pipeline.run` on RewardPool (mock provider): 3 findings; the reentrancy finding ->
  `tested: generated recipe (UNREVIEWED)` -> **replays violated, pending review**; the solc-version and
  low-level-calls findings -> `not testable: no template for category ...` (verdict `-`). Report at
  `artifacts/demo-rewardpool-mock/report.md`.
- v2 accept/confirm on RewardPool (mock, seeds 7 2): `accept {qualifies:true, failed:[], marked:true,
  confirm:true}`, `labels.by_label_value POSITIVE:1`, `status_counts {accepted:1}`. The trusted lock was backed
  up and restored around the run; `git status` shows `verification/trusted_set.lock.json` unchanged.

The (a)/(b) 14B report lines in `docs/demo.md` are marked placeholders for the lead to fill from the real 14B
runs (the e2e-runner handoff already recorded CONFIRMED for faulty and UNCONFIRMED / NO_VIOLATION_ESTABLISHED
for patched under 14B, container mode).

---

## 3. Tests (real output, .venv Python 3.11)

```
===== tests/pipeline =====
Ran 28 tests in 3.008s
OK
===== tests/agents (AMASCA_ISOLATION=auto) =====
Ran 62 tests in 215.412s
OK (skipped=1)
===== tests/blockchain (AMASCA_ISOLATION=auto) =====
Ran 212 tests in 611.466s
OK (skipped=1)     # rerun; the first run had 1 failure, see Limitations
```

`python -m verification.lock --check` -> `LOCK OK` (no trusted file changed on this branch).

---

## 4. Limitations
- (a)/(b) require the 14B model (CONFIRMED needs a real violating sequence); their report lines in `docs/demo.md`
  are placeholders. The real pasted output is from the fresh-contract path and from scripted-provider runs,
  clearly labelled as such.
- The scripted (mock) provider replays a known attack sequence; it demonstrates the report format and the
  generated-recipe / v2 path, not model capability.
- The generator fallback yield is low (see the generated-recipes handoff): the two templates fit simple ether
  vaults and owner-withdraw contracts. RewardPool was written to fit the reentrancy template.

- On the first full `tests/blockchain` run, `test_p13_integrity.TrustedSetLock.test_lock_matches_committed_files`
  failed (212 tests, failures=1). Cause: the scripted v2 accept run had left
  `artifacts/generated/gen-167d247b3072f3dd` marked AUTO_VALIDATED in the worktree, so `build_lock()` added it
  to the `generated` section, which the committed lock does not have. Fix: the accepted copy was replaced with a fresh
  UNREVIEWED one from the generator; the module then passed (`OK`) and the full suite was rerun (tail below). The
  same thing happens to anyone who runs step 3 of the demo and keeps the result. `docs/demo.md` now warns about it.

## 5. Unresolved
- None from this task. (Pre-existing: `p5_retrain` does not yet join corpus-generated labels; fixed deploy gas
  in the trusted recipe setup -- both recorded in the generated-recipes handoff.)

## 6. Next
- Lead: run (a), (b) and (c) with 14B and paste the real report lines into `docs/demo.md` (replace the marked
  placeholders).

## Addendum (2026-12-17): 14B runs

The three `docs/demo.md` walkthroughs were run with qwen2.5-coder:14b (container mode, `--top-k 5 --max-tries 3
--time-s 180`, promoted C1 `p5-retrain-v3/unmatched_as_0`); the real report lines are now in `docs/demo.md`.
`verification.lock --check` -> `LOCK OK` before and after.

| run | verdict / reason_code | LLM calls | agent ms |
|---|---|---|---|
| `demo-multiowned-faulty` | CONFIRMED / PROPERTY_VIOLATION_REPLAYED; registry records 1, verify ok=True | 1 | 49,364 |
| `demo-multiowned-patched` | UNCONFIRMED / NO_VIOLATION_ESTABLISHED | 3 | 109,837 |
| `demo-rewardpool` | UNCONFIRMED / NO_VIOLATION_ESTABLISHED (generated recipe `gen-167d247b3072f3dd`, UNREVIEWED) | 3 | 149,913 |

The 14B model found no violating sequence for RewardPool in 3 tries, so step 3 (v2 accept) was not run with 14B; the
accept/confirm result in the walkthrough stays the labelled scripted-provider run. The placeholders listed under
Limitations and Next above are filled.
