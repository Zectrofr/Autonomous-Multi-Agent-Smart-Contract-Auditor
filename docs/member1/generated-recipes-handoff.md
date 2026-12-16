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
name): each seed's violating attempt must record `original.sol` and `recipe.json` at the sha256 on disk (the
recipe's pre-acceptance sha256 is kept in `review.pre_acceptance_sha256`, because acceptance rewrites only the
review block), and each control replay must record `control.sol` and `recipe.control.json` likewise. On acceptance the recipe's `review` becomes `{status: AUTO_VALIDATED, reviewer: automated-validation-v2}`,
the recipe + original source enter the trusted lock's `generated` section, and the confirm step replays the
accepted sequence on the **pinned** original and expects `CONFIRMED / PROPERTY_VIOLATION_REPLAYED`. A generated
recipe is **never** set `REVIEWED` and never carries a person's name.

---

## 2. Files changed

Trusted set (re-locked deliberately with `python -m verification.lock --write`; `--check` prints `LOCK OK`,
`109 entries, 0 generated` on the committed lock):
- `verification/recipe.py` - `generation` block in recipe/v2; `AUTO_VALIDATOR_V2`, `GENERATOR_VERSION`;
  `is_generated`, `validate_generation`; `review_accepted(review, generation=None)` and `validate_recipe`
  gate v1/v2 by kind and require the `gen:` / `case:` finding-id prefix.
- `verification/lock.py` - `generated` section (`accepted_generated_files`, `build_generated_lock`,
  `load_generated_lock`); `check_live()` returns (problems, notes): a present generated file that differs is a
  problem, an absent one is a note ("absent data"), an accepted recipe not yet locked is a note. Schema
  unchanged (`amasca.trusted-set-lock/v1`).
- `evidence/validate.py` - independent validator reads the `generated` lock; unpinned recipe/source allowed
  only under `verification/cases/` or `artifacts/generated/`; present files must match, absent are skipped.
- `verification/abi.py` - adds `string` (encoded exactly like `bytes`) and `uint8..uint248` (range-checked),
  so the spec's constructor defaults (uint -> small, string/bytes -> empty) can be encoded.
- `verification/solc_pins.json` - **16 releases added** (24 -> 26 incl. the 10 earlier pins): 0.4.13, 0.4.21,
  0.4.26, 0.5.16, 0.6.10, 0.6.12, 0.7.6, 0.8.0, 0.8.5, 0.8.7, 0.8.9, 0.8.13, 0.8.14, 0.8.15, 0.8.17, 0.8.39.
  Why: a corpus contract is now built with exactly the solc its scan record used, and these are the scan
  compilers of the selected targets (two passes: the 150 of the first ranking, then 0.4.21 and 0.8.13 for the
  final ranking; 0.5.16, 0.6.10, 0.8.9 came from the first pass and stay pinned). All fetched with
  `python -m verification.solc_fetch --pin ...`: host binaries via solc-select (release sha256 checked against
  the official list.json), linux-amd64 static builds downloaded and checked against the same list; both sha256
  values written by `solc_fetch` (canonical JSON, LF), none typed in.

Not trusted:
- `verification/generate.py` - the generator: ABI + Slither/source inference, constructor default args,
  machine-readable skip codes, byte-preserving source writes, control patch + diff, legitimate check on both.
  Now: `static_check` (same inference rules on a source-parsed ABI, no compiler); the scan compiler must be
  pinned (`SOLC_NOT_PINNED`, no fallback to a neighbouring release) and the scan's EVM target is used
  (`target.evm_version`); control-patch positions ignore braces inside strings/comments; `compile_failure_kind`.
- `verification/static_abi.py` (new) - source-parsed ABI: public/external functions, public state-variable
  getters (mappings, arrays), constructor (incl. 0.4 named constructors), payable receive/fallback, parents
  in the same file; comments and string literals stripped first.
- `verification/generated_validate.py` - the v2 checker/accept/confirm, with the sha256 join above; confirm
  writes an `evidence.export` directory (+ minimal `scan/findings.shared.jsonl`) so CONFIRMED becomes a label.
- `evidence/labels.py` - `recipe_acceptance` passes the recipe's `generation` to `review_accepted` and reads the
  split from `generation.corpus.split` (the generated source sha is not in the P4 scan set); `aggregate`
  prefers that split. Keeps PR #47 behaviour (manifest object, no projection).
- `pipeline/select_generated.py` - **P5.1 selection, three stages** (section 5).
- `pipeline/batch_generated.py` - batch runner: N seeds per recipe, accept, confirm, label snapshot;
  `--selection` takes the stage-(c) GENERATED rows of a selection snapshot.
- `pipeline/run.py`, `pipeline/stages.py`, `agent/pipeline.py`, `agent/targets.py` - generator fallback wired
  into the pipeline (each job reports its recipe kind; findings with no recipe carry the generator skip reason).
- `tests/blockchain/test_generated_recipes.py` - unit + end-to-end tests (18).

---

## 3. Commands

```bash
export PATH="$HOME/.foundry/bin:/c/MajorProject/AMASCA/.venv/Scripts:$PATH"
export AMASCA_ISOLATION=auto            # Docker running: container builds use the linux release binaries

# P5.1 selection: stage a (static, all candidates) + stage b (rank F) + stage c (full generator on the 150)
python -u -m pipeline.select_generated --run-id sel-001 --generate [--replacements K]

# one recipe from a file (no scan record: pragma-line fallback compiler)
python -m verification.generate from-file SRC.sol --category reentrancy --function Vault.withdraw --contract Vault

# accept + confirm one generated recipe given two seed runs
python -m verification.generated_validate accept --gen-dir artifacts/generated/gen-XXXX \
    --seed-runs RUN1 RUN2 --run-id gen-XXXX-confirm
```

---

## 4. Tests (real output)

`python -m unittest discover -s tests/blockchain -p "test_generated_recipes.py"` (AMASCA_ISOLATION=auto):

```
Ran 18 tests in 172.551s
OK
```

Schema gating (v1/v2 by kind, finding prefix), category map, lock `generated` section (accepted only), static
ABI parse (inheritance, 0.4 constructor/fallback/constant, private/internal excluded, comment braces), static
check uses the same rules, scan compiler must be pinned, compile-failure kinds, sha256 join, ABI `string`/`uintN`,
selection strata (120 + 30, probability exactly 30/(N-120), seeded, took-all), separate replacement stratum,
and end to end: a reentrancy and an access-control recipe from local contracts, 2 scripted-provider seeds each
through `pipeline.batch_generated`, v2 accept (5 criteria + join), lock, confirm CONFIRMED, exactly 1 POSITIVE
label in the **train** split; a skip contract gives its reason code; an UNREVIEWED generated recipe is never
CONFIRMED.

Full suites: see "Suites" at the end.

---

## 5. Selection dry run (real numbers; `results.jsonl` of the P4.2 scan, model `C1:p5-retrain-v3/unmatched_as_0`)

Run `sel-v2-full`, seed 7, budget 150, AMASCA_ISOLATION=auto.

**Candidates:** 46,817 scanned contracts with a reentrancy / access-control finding (train 37,502, validation
9,315; TEST excluded).

**Stage (a) static fillability:** all 46,817 checked, no cap needed (106-197 s depending on load; 6 workers).
Order fixed (validation by source_id, then train shuffled with seed 7) in case a cap is ever needed.
The scan compilers of all candidates are official releases (official-list check on, 0 `SOLC_NOT_OFFICIAL`).
**|F| = 1,378** (train 1,095, validation 283). Skips (one reason per candidate = its first eligible finding):

| reason | count |
|---|---:|
| FLAGGED_FUNCTION_NOT_FOUND (flagged function private/internal, so not in the ABI) | 23,506 |
| FLAGGED_FUNCTION_UNSUPPORTED (overloaded, or withdraw signature not `()` / `(uint256)`) | 8,814 |
| NO_OWNER_ACTION | 3,053 |
| NO_RECORDED_BALANCE_GETTER | 2,790 |
| NO_DEPOSIT_FUNCTION | 2,115 |
| MULTIPLE_CANDIDATES | 2,100 |
| CONSTRUCTOR_ARGS_UNSUPPORTED (address[], bytes32, structs, other arrays) | 1,874 |
| NO_OWNER_READ | 1,026 |
| NO_FUNDING_PATH | 137 |
| IMPORTS_UNRESOLVED | 9 |
| STATIC_PARSE_FAILED | 9 |
| IMPORTS_NEED_LIBRARIES (scan used library imports) | 6 |

**Stage (b) ranking of F:** 150 = 120 rank (probability 1.0) + 30 exploration, probability exactly
**30/(1378-120) = 0.023847**, seed 7. Selected: train 107, validation 43; reentrancy 141, access-control 9.
Scan compilers of the 150: 0.4.26 x59, 0.8.39 x52, 0.6.12 x9, 0.7.6 x8, 0.5.17 x6, 0.8.15/0.8.17/0.8.5/0.8.7 x2,
0.4.13/0.4.19/0.4.21/0.4.23/0.4.25/0.8.0/0.8.13/0.8.14 x1 (all pinned).

**Stage (c) full generator on the 150** (pinned scan compiler + scan EVM target, control patch, anvil
legitimate check on original and control; 654 s):

| outcome | count |
|---|---:|
| GENERATED (both compile, patch 1..10 lines, legitimate check passes on original and control) | **14** |
| LEGITIMATE_CHECK_FAILED | 134 |
| COMPILE_FAILED (abstract contract, no creation bytecode) | 1 |
| MULTIPLE_CANDIDATES (compiled ABI found a second candidate the static parse did not) | 1 |

By stratum: rank 12 generated / 120, exploration 2 / 30. Generated: train 9 (reentrancy 6, access 3),
validation 5 (reentrancy 4, access 1). Skipped targets keep their logged selection (no silent replacement).

Compiler coverage is solved: the first dry run's 101 `COMPILE_FAILED` were the wrong compiler (pinned
neighbour instead of the scan's own release, raw text instead of the scan's preprocessed build copy). With the
scan compiler + build copy, 1 of 150 fails to compile and that one is a genuine abstract contract (0 import,
0 evm_version, 0 pragma failures). Host-mode nightly builds played no part: these runs used
AMASCA_ISOLATION=auto (container, linux release binaries).

The 134 legitimate-check failures of the 150, grouped by recorded detail (exact counts):

| group | count |
|---|---:|
| reentrancy: honest setup deposit reverts (`buy()`, `deposit()`, `addLiquidity()`, `regUser(address)`, ...: sale not open, minimums, whitelists) | 74 |
| reentrancy: honest withdraw does not pay the recorded amount in ether (token/share balances, fees): `sender_received` / `target_paid` (+ `all_tx_ok` / `recorded_after` / `oracle_not_violated`) fail | 38 |
| target deployment reverts with the default constructor args (below the gas limit) | 12 |
| access-control: owner action reverts (e.g. `withdraw()` is `onlyOwner whenPaused`): `all_tx_ok`, `sender_received`, `target_paid` | 4 |
| target deployment out of gas exactly at the verifier's fixed 5,000,000 deploy gas (see Unresolved) | 4 |
| RPC error on a getter (`eth_call` execution reverted) | 1 |
| RPC `-32602` on deployment: unlinked library placeholders in the bytecode | 1 |

These are template-fit failures of real contracts (plus the two verifier limits named), not toolchain errors.
The library case now gets its own skip code (`LIBRARY_LINKING_REQUIRED`, checked after compile); the numbers
above are from the run before that code existed.

**Replacement stratum** (drawn because stage (c) left 14 usable, far fewer than ~100): 300 drawn uniformly,
seed 8, from F minus the 150 selected; probability exactly **300/1228 = 0.244300**, logged per row as stratum
`replacement` (the 150 keep their own rows and outcomes). Stage (c) on the 300:

| outcome | count |
|---|---:|
| GENERATED (legitimate check passes on original and control) | **14** |
| LEGITIMATE_CHECK_FAILED | 261 |
| SOLC_NOT_PINNED (scan compiler not pinned: 0.4.16, 0.6.0, 0.6.6, 0.7.0, 0.7.1, 0.7.4, 0.7.5, 0.8.2, 0.8.4, 0.8.6, 0.8.10, 0.8.11, 0.8.12, 0.8.16, 0.8.18, 0.8.19) | 21 |
| COMPILE_FAILED (abstract contract; 0.4.26, 0.8.9, 0.8.39) | 3 |
| CONTROL_COMPILE_FAILED (`require(msg.sender == this.owner())` where `owner()` returns a contract type) | 1 |

The 261 legitimate failures: setup step reverts 165 (162 reentrancy, 3 access-control), deployment reverts
with default args 40, honest withdraw / owner action does not pay in ether 36, getter `eth_call` revert 1,
RPC `-32602` on deployment 10
(unlinked libraries, verified on 3 of them by recompiling: placeholders present), deployment out of gas at
5,000,000 9. The 21 `SOLC_NOT_PINNED` were not re-run: pinning was done for the 150 selected targets only; the
skip is recorded and the targets keep their rows.

**Usable generated recipes: 28** (14 from the 150: rank 12, exploration 2; 14 from the replacement stratum).
By split / category: train 21 (reentrancy 15, access-control 6), validation 7 (reentrancy 6, access-control 1);
0 test. These are the batch targets (`stage_c == GENERATED` rows of `selection.jsonl`).

Raw outputs (not committed): `artifacts/.../sel-v2-full/selection/{static.jsonl, selection.jsonl,
stage_c.progress.jsonl, summary.json}` in the scratch artifacts root used for the dry run; the generated
recipes of stage (c) are under `artifacts/generated/` of this worktree (gitignored, UNREVIEWED).

---

## 6. Limitations

- **Yield is low**: |F| is 2.9 % of the candidates and about 1 in 10 of the selected passes the legitimate
  check. The two templates fit simple ether vaults and owner-withdraw contracts; most corpus findings sit in
  token contracts (private/internal flagged functions, token balances that are not ether).
- **C1 ranking approximation**: selection scores the corpus Finding record (rule_id, category, solc, line span);
  detector impact/confidence are not in `results.jsonl`, so they are encoded absent (-1). Used only for ranking;
  recorded as `scorer_note`.
- **Static vs compiled ABI**: the static parse is a pre-filter; disagreements surface in stage (c) with their
  reason (1 of 150 here: MULTIPLE_CANDIDATES).
- **Host Slither in the live pipeline** still errors on some sources (JSONDecodeError); generation from a scan
  record works; tests stub the scan.

---

## 7. Unresolved

- **p5_retrain does not yet join corpus-generated labels.** `triage/p5_retrain` joins verifier labels by
  `finding_id` to the benchmark findings table (`corpus/scan-bench/labels/findings.jsonl`), not the 100k corpus
  scan findings. Generated labels carry corpus finding ids, so they contribute 0 training rows until
  `p5_retrain` adds the corpus findings rows for generated labels. The label snapshot already assigns the
  correct split (train / validation / test from `generation.corpus.split`).
- **Fixed deploy gas (5,000,000) in the trusted recipe setup** makes 4 of the 150 targets fail deployment out of
  gas. Raising it is a trusted-code change (`verification/recipe.py`) and a lock rewrite; left for the lead.
- **test_p5_job_outcome under host mode**: `tests/agents/test_p5_job_outcome.py`
  `PendingStopsJob.test_unreviewed_replay_violation_ends_job_and_is_the_outcome`
  (`AssertionError: 'PENDING' != 'DONE'`) and `PendingStopsJob.test_no_violation_keeps_trying`
  (`AssertionError: 1 != 2`) fail with AMASCA_ISOLATION=host because the Windows solc 0.4.15 build identifies
  as a nightly and the verifier refuses it (INFRA_ERROR / ENVIRONMENT_FAILURE, "use container mode"). This is
  environmental, not a code bug: with AMASCA_ISOLATION=auto (Docker running) all 8 tests pass on this branch
  (`Ran 8 tests in 32.707s OK`), as on main.

---

## 8. Exact GPU batch commands (for the lead; Docker + Ollama + 14B)

One job at a time, 2 seeds (7, 2) per generated recipe, warm-up before the first job of each run, resumable
(re-run the same command to continue; seeds with an export are skipped, accepted recipes stay accepted).

```bash
cd C:/MajorProject/AMASCA            # after merge; or the worktree before merge
export PATH="$HOME/.foundry/bin:/c/MajorProject/AMASCA/.venv/Scripts:$PATH"
export AMASCA_ISOLATION=auto
python -m verification.lock --check                    # must print LOCK OK

# 1. selection + full generation (CPU + Docker, ~15 min; the GENERATED rows are the batch targets)
python -u -m pipeline.select_generated --run-id gen-sel-001 --generate --replacements 300

# 2. batch: 2 seeds per generated recipe with 14B, v2 accept (control replay, join), lock write, confirm,
#    then the next label snapshot (artifacts/labels/v4 if v3 is the latest)
python -u -m pipeline.batch_generated --run-id gen-batch-001 \
    --selection artifacts/gen-sel-001/selection \
    --provider ollama --model qwen2.5-coder:14b --seeds 7 2

# 3. checks
python -m verification.lock --check
python -m evidence.labels show
```

Launch long runs detached (WMI `cmd /c ... < NUL`) so a memory reap cannot kill them. The batch summary is
`artifacts/gen-batch-001/generated-batch-summary.json`; accepted recipes are pinned in the lock's `generated`
section (gitignored data; on a fresh clone `lock --check` reports them as absent data, not a failure).

---

## Suites (AMASCA_ISOLATION=auto, final run before push)

`python -m verification.lock --write` -> `wrote verification/trusted_set.lock.json (109 entries, 0 generated)`;
`python -m verification.lock --check` -> `LOCK OK`. Then `python -m unittest discover -s tests/<suite>`:

```
===== tests/blockchain =====
Ran 212 tests in 595.862s
OK (skipped=1)
===== tests/agents =====
Ran 62 tests in 227.096s
OK (skipped=1)
===== tests/data =====
Ran 190 tests in 16.123s
OK (skipped=1)
===== tests/ml =====
Ran 78 tests in 4.605s
OK
===== tests/integration =====
Ran 17 tests in 3.051s
OK
===== tests/pipeline =====
Ran 19 tests in 2.357s
OK
```

(`tests/agents` includes `test_p5_job_outcome.py`, 8/8 passing under auto; see Unresolved for host mode.)

---

## Addendum (2026-12-17): prompt size against the model context

Found in the first GPU batch run `gen-batch-20261217` (stopped after its first target). Corpus sources are
flattened with their libraries; the first target's prompt was 47,700 characters (system 2,771 + user 44,929),
while the Ollama provider ran with `num_ctx` 8192. Ollama truncated the prompt silently (backend-reported
`prompt_tokens` 4,098), the format instructions were lost, and all 3 tries answered in prose:
`REJECTED / POLICY_REJECTED` ("Expecting value: line 1 column 1"; "op must be deploy or call, got None").
These are not negatives, but the GPU time was wasted, and 14 of the 28 generated sources are above about
20,000 characters.

Fix (branch `blockchain/prompt-fit`, agent code only, no trusted file, lock unchanged):

- `agent/providers.py`: `OllamaProvider` refuses a call whose estimated prompt plus answer budget exceeds
  `num_ctx` (`PromptTooLarge`, no request is sent). Estimate: characters / 3, conservative against the measured
  3.6-4.5 characters per token over 431 earlier qwen2.5-coder prompts. `num_ctx` stays 8192 by default
  (8 GB GPU), configurable with `AMASCA_OLLAMA_NUM_CTX`.
- `agent/bounded.py`: when the full prompt does not fit, the target source is shown as an excerpt: the target
  contract, the contracts it inherits from (transitively) and the libraries a kept declaration uses
  (`using L for`); the prompt says it is an excerpt, that line numbers are not kept, and names the omitted
  declarations. Prompts that fit are unchanged (same text as before). If the excerpt still does not fit, the
  try is recorded `UNSUPPORTED / UNSUPPORTED_TARGET` ("prompt does not fit the model context") with no model
  call and the job stops: unknown, never a negative.
- Measured on the 28 generated recipes of `gen-sel-20261217` (limit (8192 - 2048) x 3 = 18,432 characters):
  22 fit (8 of them only through the excerpt), 6 do not fit even as an excerpt (`gen-90acc15fab3064ce`,
  `gen-1a00119317937205`, `gen-8793170c5e480196`, `gen-d63b8cea449ab743`, `gen-f46b6cb269dc58cc`,
  `gen-4d1442b68ce0ed5b`) and will be recorded unsupported.
- Tests: `tests/agents/test_prompt_fit.py` (9 tests: excerpt keeps bases and used libraries, a brace inside a
  string literal, unknown target, unchanged prompt when it fits, excerpt when it does not, no request on an
  over-long prompt, estimate, `num_ctx` from the environment, job outcome UNSUPPORTED with no model call).

```
tests/agents    Ran 71 tests in 227.600s  OK (skipped=1)
tests/pipeline  Ran 28 tests in 3.207s    OK
python -m verification.lock --check        LOCK OK
```

The batch is restarted after this merges; the two seed directories of the first target from the stopped run
are moved aside (kept as the record of the truncated-prompt failure), so the resumable batch re-runs them.

## Batch result (2026-12-17): `gen-batch-20261217` and label snapshot v4

Run after PR #50, 14B (qwen2.5-coder:14b), container mode, seeds 7 and 2, selection `gen-sel-20261217` reused.
Driver ended `BATCH_EXIT 0 17-12-2026 4:37:06`; `verification.lock --check` -> `LOCK OK` before and after.
Numbers from `artifacts/gen-batch-20261217/generated-batch-summary.json` and `artifacts/labels/v4/`.

| | count |
|---|---|
| targets (generated recipes) / seed runs / exports | 28 / 56 / 56 |
| accepted under `automated-validation-v2` | **0** (28 `not_accepted`) |
| CONFIRMED | **0** |
| failed criteria (every target) | original_violated, control_clean, reproducible_seeds |

Outcome of the agent on the **original** side, per target (both seeds):

| outcome | targets |
|---|---|
| COMPLETED / UNCONFIRMED / NO_VIOLATION_ESTABLISHED (one target: 1 of 2 seeds REJECTED / POLICY_REJECTED) | 21 |
| COMPLETED / UNCONFIRMED / EVIDENCE_CONTRADICTION (`gen-572af7e21790126e`) | 1 |
| UNSUPPORTED / UNSUPPORTED_TARGET (prompt does not fit the 8,192-token context, see addendum) | 6 |

No seed found a violating sequence on any original, so the control replay and the seed-agreement check had nothing
to test; `control_clean` and `reproducible_seeds` fail as a consequence, not on their own evidence. All batch
attempts: UNSUPPORTED / UNSUPPORTED_TARGET 2,340 (the contracts' other findings, no recipe), NOT_TESTED /
NOT_SCHEDULED 336, COMPLETED / NO_VIOLATION_ESTABLISHED 41, COMPLETED / EVIDENCE_CONTRADICTION 2, REJECTED /
POLICY_REJECTED 1.

**Snapshot v4** (`artifacts/labels/v4`, parent v3, rule `verifier-labels-v1`, 96 sources = 56 new + 40 inherited):
1,629 records, **POSITIVE 0, NEGATIVE_SCOPE 0, UNLABELED 1,629**, 0 conflicts. By split: train 596, validation 510,
test 90, unassigned 433 (all UNLABELED). By source: `gen-batch-20261217` 1,400, `batch-20261211d` 161,
`batch-20261211b` 68 (all UNLABELED).

v3's 15 POSITIVE labels are not in v4: the 15 inherited CONFIRMED attempts are recorded as "CONFIRMED but the
evidence manifest is invalid (5 error(s): trusted file evidence/validate.py differs from the pinned lock)". The
label builder validates old evidence against the current lock, and `evidence/validate.py` changed in PR #48. This
is the designed behaviour (evidence is only trusted under the code that produced it). Re-running the case batch
under the current lock restores them; not done here (see Unresolved).

### Unresolved (batch)
- 0 generated recipes accepted, so verifier labels still add no training rows.
- v3's 15 positives dropped out of v4 after the trusted-code change; re-run the case batches (`batch-20261211b`
  fixtures + cases, `batch-20261211d` variants) under the current lock to re-establish them (they were test /
  unassigned split, so training rows are unchanged either way).
- 6 of 28 targets cannot run with the 8,192-token context (UNSUPPORTED_TARGET).
