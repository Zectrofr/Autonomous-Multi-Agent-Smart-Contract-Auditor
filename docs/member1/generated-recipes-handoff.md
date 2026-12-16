# Generated recipes + P5.1 selection (handoff)

Branch `blockchain/generated-recipes`. Builds a recipe for a scanned contract that has **no** case recipe,
from two templates, derives a minimal control patch, auto-validates it under a new policy, pins it in the lock,
confirms it, and turns the confirmation into a training label in the contract's corpus split. Plus the P5.1
selection that chooses which contracts get a generated recipe.

Neutral wording throughout: original / control, check sequence, reference trigger, actor.

---

## 1. Acceptance policy `automated-validation-v2` (written before the checker)

A generated recipe (and its generated control) may be marked `AUTO_VALIDATED` with reviewer
`automated-validation-v2` **only when every one of the following holds**. Anything unknown, missing, timed-out or
contradicted fails the policy (never a negative label). The policy is distinct from `automated-validation-v1`
(the case-recipe policy, unchanged); v2 applies **only** to recipes whose `generation.kind == "generated"`, and
v1 never accepts a generated recipe nor v2 a case recipe.

1. **legitimate_both** - the recipe's legitimate-behaviour check passes on the **original** and on the
   **control** (both compile and the honest sequence leaves the property un-violated).
2. **original_violated** - the agent produced a violating check sequence, and replaying that exact sequence on
   the **original** gives, on every fresh route-B replay, a property violation (the verifier's oracle). An
   UNREVIEWED generated recipe is never CONFIRMED, so acceptance uses the agent's "replays violated, pending
   review" outcome as the violating sequence.
3. **control_clean** - replaying that same sequence on the **control** returns `UNCONFIRMED` with reason
   `NO_VIOLATION_ESTABLISHED` and a valid evidence manifest (the patch removes the violation).
4. **small_patch** - the control patch changes `1..10` lines (strictly more than zero, at most ten), measured
   from the recorded unified diff.
5. **reproducible_seeds** - criteria 2 and 3 hold in **each of at least two independent agent seed runs**.

Joins are by the recipe / source `sha256` recorded in the attempt manifests (never by filename or contract
name). On acceptance the recipe's `review` becomes `{status: AUTO_VALIDATED, reviewer: automated-validation-v2}`,
the recipe + original source enter the trusted lock's `generated` section, and the confirm step replays the
accepted sequence on the **pinned** original and expects `CONFIRMED / PROPERTY_VIOLATION_REPLAYED`. A generated
recipe is **never** set `REVIEWED` and never carries a person's name.

---

## 2. Files changed

Trusted set (every edit re-locked with `python -m verification.lock --write`; `--check` prints `LOCK OK`):
- `verification/recipe.py` - `generation` block in recipe/v2; `AUTO_VALIDATOR_V2`, `GENERATOR_VERSION`;
  `is_generated`, `validate_generation`; `review_accepted(review, generation=None)` and `validate_recipe`
  gate v1/v2 by kind and require the `gen:` / `case:` finding-id prefix.
- `verification/lock.py` - `generated` section (`accepted_generated_files`, `build_generated_lock`,
  `load_generated_lock`); `check_live()` returns (problems, notes): a present generated file that differs is a
  problem, an absent one is a note ("absent data"), an accepted recipe not yet locked is a note. Schema
  unchanged (`amasca.trusted-set-lock/v1`).
- `evidence/validate.py` - independent validator reads the `generated` lock; unpinned recipe/source allowed
  only under `verification/cases/` or `artifacts/generated/`; present files must match, absent are skipped.

Not trusted:
- `verification/generate.py` - the generator (ABI + Slither/source inference, constructor default args,
  machine-readable skip codes, byte-preserving source writes, control patch + diff, legitimate check on both).
- `verification/generated_validate.py` - the v2 checker/accept/confirm; confirm now also writes an
  `evidence.export` directory (+ a minimal `scan/findings.shared.jsonl`) so the CONFIRMED attempt becomes a
  label.
- `evidence/labels.py` - `recipe_acceptance` passes the recipe's `generation` to `review_accepted`, and reads
  the split from `generation.corpus.split` for generated recipes (the generated source sha is not in the P4
  scan set); `aggregate` prefers that split. Keeps PR #47 behaviour (manifest object, no projection).
- `pipeline/select_generated.py` - **P5.1 selection** (ranking, budget, strata, logs, dry-run generation).
- `pipeline/batch_generated.py` - batch runner: N seeds per recipe, accept, confirm, label snapshot.
- `pipeline/run.py`, `pipeline/stages.py`, `agent/pipeline.py`, `agent/targets.py` - generator fallback wired
  into the pipeline (each job reports its recipe kind; findings with no recipe carry the generator skip reason).
- `tests/blockchain/test_generated_recipes.py` - unit + end-to-end tests.

---

## 3. Commands

```bash
# one generated recipe from a scan record (host toolchain)
python -m verification.generate from-file SRC.sol --category reentrancy \
    --function Vault.withdraw --contract Vault --split train

# P5.1 selection over the real corpus (ranking only, ~25 s)
python -m pipeline.select_generated --run-id sel-001

# selection + generator dry run over the selected candidates (cap in minutes)
python -m pipeline.select_generated --run-id sel-001 --dry-run-generate 150 --dry-run-minutes 30

# accept + confirm a generated recipe (two seed run dirs already produced)
python -m verification.generated_validate accept --gen-dir artifacts/generated/gen-XXXX \
    --seed-runs RUN1 RUN2 --run-id gen-XXXX-confirm
```

---

## 4. Real test output

`python -m unittest discover -s tests/blockchain -p "test_generated_recipes.py" -v` (host toolchain, anvil + solc):

```
Ran 11 tests in 136.784s
OK
```
(CategoryMap, LockGenerated, Schema x3, Selection x3; EndToEnd: `test_batch_accept_confirm_labels`,
`test_skip_contract_has_reason_code`, `test_unaccepted_generated_never_confirms`.) The end-to-end test generates
a reentrancy and an access-control recipe from local contracts, runs 2 scripted-provider seeds each, accepts
(5 criteria), confirms CONFIRMED, and asserts exactly 1 POSITIVE label in the **train** split (never test).

Full suites: see "Suites" at the end (filled in on the final run before push).

---

## 5. Dry-run numbers (real, over `C:/MajorProject/corpus/scan/results.jsonl`, 100k scanned)

**Selection** (`sel-dryrun`, model `C1:p5-retrain-v3/unmatched_as_0`, budget 150, seed 7, ~24 s):
- candidates (scanned train+validation with a fillable reentrancy/access finding, TEST excluded):
  **46,817** - train 37,502, validation 9,315.
- selected 150 = **120 rank** (probability 1.0) + **30 exploration** (uniform random, seed 7, probability
  30/46,697). By split: train 133, validation 17. By category: access-control 124, reentrancy 26.

**Generator dry run** over the 150 selected candidates (`sel-genrun`, cap 14 min, finished in 2m39s):
- attempted 150, **generated 0**. Skip reasons:
  COMPILE_FAILED 101, FLAGGED_FUNCTION_NOT_FOUND 29, CONSTRUCTOR_ARGS_UNSUPPORTED 10, NO_OWNER_ACTION 4,
  FLAGGED_FUNCTION_UNSUPPORTED 2, NO_FUNDING_PATH 2, NO_OWNER_READ 2.

The generator machinery works end to end on contracts compilable with the pinned solc set (the e2e tests build,
patch, accept and confirm real recipes on solc 0.8.28). On the real corpus **0** of the top-150 selected
compiled, because the pinned solc set (0.4.11-0.4.25, 0.5.17, 0.8.28) does not cover the corpus compilers
(mostly 0.6.x-0.8.x), so `COMPILE_FAILED` dominates. This is a real result, not a failure of the pipeline.

---

## 6. Limitations

- **Pinned solc coverage is the bottleneck.** Most corpus candidates need a solc not in the pinned set, so the
  generator skips them at `COMPILE_FAILED`. Expanding `verification.solc_fetch` / the pinned set to the common
  0.6.x-0.8.x releases would unlock the bulk of the 46,817 candidates. Until then, generated recipes come from
  the minority of candidates on a pinned compiler.
- **C1 ranking approximation.** Selection scores the corpus Finding record (rule_id, category, solc, line span);
  detector impact/confidence are not stored in `results.jsonl`, so they are encoded absent (-1). This is a
  documented approximation used only for ranking (recorded in `scorer_note`).
- **Host Slither in the live pipeline** still errors on some sources (JSONDecodeError); generation from a scan
  record works, but running the full scan+generate pipeline on arbitrary corpus sources is not reliable on host.
  Tests stub the scan.

---

## 7. Unresolved

- **p5_retrain does not yet join corpus-generated labels.** `triage/p5_retrain` joins verifier labels by
  `finding_id` to the benchmark findings table (`corpus/scan-bench/labels/findings.jsonl`, 43,518 rows), **not**
  the 100k corpus scan findings. Generated labels carry corpus finding ids (`gen:...`), so they would **not**
  join and would contribute 0 training rows until `p5_retrain` is extended to add the corpus findings rows for
  generated labels. The label snapshot now assigns the correct split; the retrain join is the remaining piece.
- The generated `0` on the real corpus (above) means no generated training labels exist yet; the first real
  generated labels depend on expanding the pinned solc set.

---

## 8. Exact GPU batch commands (for the lead; needs Docker/Ollama + 14B)

Run after a selection + generation produce gen dirs under `artifacts/generated/`. One job at a time, 2 seeds per
recipe, warm-up handled per run, resumable (re-run the same command to continue).

```bash
export PATH="$HOME/.foundry/bin:/c/MajorProject/AMASCA/.venv/Scripts:$PATH"
export AMASCA_ISOLATION=container          # Docker Desktop running

# 1. select + generate recipes for the selected candidates (cap the fill time as needed)
python -m pipeline.select_generated --run-id gen-sel-$(date +%Y%m%d) --dry-run-generate 150 --dry-run-minutes 60

# 2. batch: 2 seeds (7, 2) per generated recipe with 14B, accept + confirm, then build the label snapshot
python -m pipeline.batch_generated --run-id gen-batch-$(date +%Y%m%d) \
    --selection artifacts/gen-sel-YYYYMMDD/selection \
    --provider ollama --model qwen2.5-coder:14b --seeds 7 2

#    (or pass explicit gen dirs instead of --selection)
# python -m pipeline.batch_generated --run-id gen-batch-... --gen-dirs artifacts/generated/gen-AAAA artifacts/generated/gen-BBBB --provider ollama --model qwen2.5-coder:14b

# 3. verify the lock and the new label snapshot
python -m verification.lock --check
python -m evidence.labels verify
```

The batch writes `artifacts/<run-id>/generated-batch-summary.json` (per-recipe seed status, accept criteria,
confirm verdict) and the next `artifacts/labels/v<N>` snapshot. Launch long GPU runs detached (WMI
`cmd /c ... < NUL`) so a memory reap cannot kill them, per the project note.

---

## Suites (final run before push)

```
(filled in on the final run)
```
