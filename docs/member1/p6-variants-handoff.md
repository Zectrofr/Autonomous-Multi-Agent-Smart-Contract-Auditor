# P6.1 paired variants: handoff (branch `blockchain/p6-variants`)

From `main` at `7246158` (after merging #13, #14, #15). Scope: guide P6.1 "Valid transformations" only:
paired faulty/patched variants of each base case, with the transformation recorded and compilation, normal-
behaviour checks and a working reference trigger evaluated by the trusted oracle. P6.2 (frozen robustness run)
and P6.3 (depth / multi-transaction challenge stratum) are not started. Pushed for review, **not merged**.

## Result (run `p6-variants-20261208`, container mode)

| case | tried | compiled | legit ok | faulty kept | patched kept | accepted |
|---|---|---|---|---|---|---|
| sb-reentrance | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-simple-dao | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-reentrancy-dao | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-reentrancy-simple | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-etherstore | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-privatebank | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-personal-bank | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-incorrect-constructor-name1 | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-unprotected0 | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-multiowned | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-wallet-03-wrong-constructor | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-wallet-04-confused-sign | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-wallet-02-refund-nosub | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-arbitrary-location-write | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-proxy | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-rubixi | 2 | 2 | 2 | 2 | 2 | 2 |
| sb-x-wallet | 2 | 2 | 2 | 2 | 2 | 2 |
| sbe-etherstore | 2 | 2 | 2 | 2 | 2 | 2 |
| swc-simple-ether-drain | 2 | 2 | 2 | 2 | 2 | 2 |
| sbe-delegatecall-1 | 2 | 2 | 2 | 2 | 2 | 2 |
| sbe-delegatecall-2 | 2 | 2 | 2 | 2 | 2 | 2 |
| eth-fallback | 2 | 2 | 2 | 2 | 2 | 2 |
| eth-telephone | 2 | 2 | 2 | 2 | 2 | 2 |
| **total** | 46 | 46 | 46 | 46 | 46 | 46 |

23 base cases (21 independent families), 46 variants tried, 46 accepted; every base case has 2. The fallback
design v3 is tried only for a case with fewer than 2 accepted, so it was never needed. 0 excluded in this run.

"Accepted" means a valid variant pair, not CONFIRMED: every base recipe is still UNREVIEWED, and a variant
recipe is not in the lock, so no variant can confirm. The faulty variant's verdict is UNCONFIRMED /
EVIDENCE_INCOMPLETE with a valid manifest and every route B replay violated, and the patched variant gives
UNCONFIRMED / NO_VIOLATION_ESTABLISHED.

Variant counts do not add independent samples. Variants share the base case's `family_id`, so a family-grouped
split keeps a base case and its variants on the same side. Independent families are still 21 against the guide's
proposed target of 30, so the statistical strength is reduced and this must be disclosed.

## Negative control (the validator rejects broken variants)

Two variants of `sb-multiowned` were broken on purpose, then validated (run `p6-variants-negctl`) and deleted:
- patched.sol replaced by the faulty variant (fix removed): **excluded at patched_kept**, "patched variant +
  reference gave UNCONFIRMED / EVIDENCE_INCOMPLETE".
- faulty.sol replaced by the patched variant (defect removed): **excluded at faulty_kept**, "faulty variant +
  reference gave UNCONFIRMED / NO_VIOLATION_ESTABLISHED, route B replays violated [False, False]".

## Rewrites (`verification/variants.py`)

The same rewrite list runs on the faulty and the patched source, so the pair stays aligned. Each rewrite is
driven by the case's own pinned solc AST (compact AST, or legacy AST for 0.4.11), and a rewrite is recorded only
if it changed the source.

| op | what | safety rule |
|---|---|---|
| split_function | moves the largest public function's body into a new private helper, which the public function then calls | modifiers stay on the public function; skipped if a parameter is unnamed |
| inline_modifier | inlines a parameterless modifier whose `_;` is last, but only where it is the function's last modifier | skipped if the modifier and the body declare the same local |
| dead_code | adds a private constant and a private function that nothing calls | constants use no storage |
| reorder_members | reorders contract members | storage variables keep their relative order, so the storage layout is unchanged (8 recipes read storage slots; 3 cases use delegatecall) |
| rename | renames locals, parameters, private/internal functions, modifiers and non-public state variables, keeping natspec in step | never renames public/external names, contracts, struct members, events, anything reached with `.`, named arguments, or names in the recipe or reference trigger, so selectors, getters, slots and calldata are unchanged |
| format | strips comments after the first pragma (the licence header is kept), re-indents (4 spaces / tab / 2 spaces), changes blank lines, and adds neutral `// --` comments in v2 | — |

| design | rewrites |
|---|---|
| v1 | dead_code, reorder_members(seed 11), rename(seed 11), format(4 spaces, no comments, 1 blank line) |
| v2 | split_function, inline_modifier, dead_code, rename(seed 22), format(tab, no comments, no blank lines, added comments) |
| v3 (fallback) | reorder_members(33), split_function, rename(33), format(2 spaces, comments kept) |

How often each rewrite applied across the 46 accepted variants: dead_code 46, rename 46 (3-30 names each),
format 46, reorder_members 23, split_function 22 (one v2 case had no public function to split), and
inline_modifier 3. On sb-unprotected0 v2 the patched side also inlines the modifier that the fix adds, which is
recorded as `rewrites_patched`.

Validation stages per variant: compiled (target and aux contracts, both sides, pinned solc) → selectors equal the
base case's → legitimate checks on both variant recipes → faulty + reference (all replays violate) → patched +
reference (NO_VIOLATION_ESTABLISHED). A variant that fails a stage is excluded with its reason and is never
offered as a target.

## Storage

`verification/cases/<case>/variants/<v1|v2>/`:
- `faulty.sol` and `patched.sol`.
- `recipe.{faulty,patched}.json`: the base recipe with only `target.source`, `case_id` (`<case>~<vid>.<side>`),
  `finding_id` and `description` changed.
- `variant.json` (`amasca.variant/v1`): the rewrite list (rename map, split/inline targets, seeds), base and
  variant sha256 per side, recipe sha256, and the validation evidence (stages, legitimate results, both
  reference outcomes with attempt id, environment id, manifest path, replay flags).

The manifest is `verification/cases/variants-manifest.json`. The run artefacts are in `artifacts/p6-variants-20261208/`,
which is gitignored. Reference triggers are reused unchanged from `verification/reference/cases/`, because the ABI
is unchanged; they stay evaluator-only and are never copied into a variant folder (a test asserts this).

## Agent side and leakage

- `agent.targets.load_targets(include_variants=True)` adds the accepted variants as `kind="variant"` targets. It is
  opt-in, so the existing demo and compare runs are unchanged. The join is still by source sha256 and category.
- The leakage test (`tests/agents/test_p31_jobs.py::PromptHygiene`) now runs every variant recipe through
  `build_prompt`, accepted or not: 46 case recipes plus 92 variant recipes. It checks that no reference name,
  proposal id, calldata, `evaluator_only` marker, benchmark label, review or patch text, or exclusion reason
  reaches the prompt. **Passes.**

## Lock

`verification.lock --check`: LOCK OK. `variants.py` is not trusted code and no trusted-set file changed. Variant
recipes are unpinned, like their base cases.

## Tests (container mode, `AMASCA_REQUIRE_TOOLCHAIN=1`, `.venv` Python 3.11)

| suite | main after merges (7246158) | this branch |
|---|---|---|
| `tests/blockchain` | Ran 145 tests in 541.7s, OK | Ran 157 tests in 542.7s, OK |
| `tests/agents` | Ran 60 tests in 255.7s, OK (skipped=1) | Ran 62 tests in 260.1s, OK (skipped=1) |

New tests:
- `tests/blockchain/test_p6_variants.py`: the manifest reconciles with the variant files; the pairing, sha256s,
  family and recipe equal the base except for the source; accepted variants have full evidence and excluded ones
  have reasons; only accepted variants become targets; no reference contract appears in a variant. Each rewrite
  compiles and keeps the selectors, rename spares public names, reorder keeps storage order, dead code is never
  called, split and inline behave as described, and format keeps the header.
- `tests/agents/test_p6_variant_targets.py`: variants are opt-in, accepted only, keep the base family and category,
  and have a different source_id.

## Commands
```bash
AMASCA_ISOLATION=container python -m verification.variants run --run-id p6-variants-20261208
python -m verification.variants report
python -m verification.lock --check
AMASCA_ISOLATION=container AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/blockchain
AMASCA_ISOLATION=container AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/agents
```

## Files
```
verification/variants.py                                   new: generator + validator + manifest
verification/cases/<23 cases>/variants/{v1,v2}/            new: 46 variant pairs
verification/cases/variants-manifest.json                  new
agent/targets.py                                           include_variants (opt-in)
tests/blockchain/test_p6_variants.py                       new
tests/agents/test_p6_variant_targets.py                    new
tests/agents/test_p31_jobs.py                              leakage test covers variant recipes
docs/member1/p6-variants-handoff.md docs/backlog.md
```
Only Member 1 folders were edited.

## Limitations / next
- Public ABI names (functions, events, public state) are never renamed, because the recipe signatures, property
  getters and the reference calldata depend on them. Renaming them needs a selector-aware rewrite of the recipe
  and reference (B6-1).
- Inlining is limited to modifiers. Private-function inlining is not implemented (B6-2).
- Behaviour preservation is checked by the case's legitimate checks and the reference trigger, not proven in
  general. The guide's wording applies: do not claim all variants are semantics-equivalent.
- The variants are a single honest-actor, single-reference-trigger stratum. The proxy/multi-transaction challenge
  stratum (P6.3) is not built.
- Next: P6.2, the frozen robustness run on clean vs transformed sets
  (`load_targets(include_variants=True)`), after your review of the base cases. Reviewing a base case does not
  pin its variants; that needs a lock decision (B6-3).
