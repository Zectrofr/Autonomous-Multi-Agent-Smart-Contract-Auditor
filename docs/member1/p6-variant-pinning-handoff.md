# B6-3 variant pinning: handoff (branch `blockchain/p6-variant-pinning`)

From `main` at `0d3d1cb` (PR #16 merged). Scope: backlog B6-3 only. No real case was reviewed; all 23 base cases
and all 46 variants stay UNREVIEWED / unpinned.

## Behaviour

`python -m verification.cases review <case_id> --reviewer NAME` marks the base case REVIEWED (as before), then
calls `verification.variants.pin_variants(case_id)` and prints which variants were pinned and why the others were not.

A variant is pinned only if all of these hold:
- `variant.json` status is `accepted`, and its validation status is `accepted` with `accepted` in its stages;
- `faulty.sol`, `patched.sol`, `recipe.faulty.json` and `recipe.patched.json` hash to the sha256 values recorded
  for its validation;
- the base `faulty.sol` / `patched.sol` still hash to the recorded `base_sha256`;
- the stored reference outcomes still say: faulty has a valid manifest and every replay violated, and patched gives
  UNCONFIRMED / NO_VIOLATION_ESTABLISHED.

Pinning a variant:
- sets the review of both variant recipes to the base review plus `pinned_via`;
- records `"pinned_via": {"base_case_id", "status": "REVIEWED", "reviewer", "date"}` in `variant.json`;
- updates the recipe sha256 in `variant.json` and keeps the previous value as `validated_sha256`, so each
  validation result stays linked to the exact recipe bytes it ran against.

Unaccepted, changed or stale variants are left untouched, and the command reports the reason. Running the
review again is idempotent. An unreviewed base pins nothing.

`verification/lock.py`: `reviewed_case_files` now also adds variant recipes and their sources, but only when
the recipe is REVIEWED with `pinned_via` **and** its `variant.json` is accepted with `pinned_via`. As before,
pinned files enter the lock only on `python -m verification.lock --write`, which you run after reviewing.

`variants.generate_one` now always writes variant recipes as UNREVIEWED. If variants were regenerated after a base
case review, they therefore cannot become REVIEWED without going through `pin_variants`. The committed recipes are
byte-identical, because their base review was already the UNREVIEWED block.

## Lock

`lock.py` is trusted code, so `trusted_set.lock.json` was rewritten (only the `lock.py` hash changed, 37 entries).
`verification.lock --check`: LOCK OK. Evidence from older runs that pinned the earlier `lock.py` hash no
longer matches the live trusted set (same as any trusted-file edit).

## Tests (container mode, `AMASCA_REQUIRE_TOOLCHAIN=1`, `.venv` Python 3.11)

| suite | main (0d3d1cb, per P6.1 handoff) | this branch |
|---|---|---|
| `tests/blockchain` | Ran 157 tests, OK | Ran 162 tests in 574.7s, OK |
| `tests/agents` | Ran 62 tests, OK (skipped=1) | Ran 62 tests in 278.7s, OK (skipped=1) |

New `tests/blockchain/test_p6_variant_pinning.py` works on a temporary copy of `sb-etherstore`:
- reviewing the case pins v1 and v2 (recipes REVIEWED with `pinned_via`, recipe sha256 updated, lock members
  include them, re-review idempotent);
- changing `v2/faulty.sol` after validation leaves v2 unpinned (recipes byte-identical, UNREVIEWED, not in the lock) and still pins v1;
- an edited variant recipe or a non-accepted variant is not pinned;
- `pin_variants` on an unreviewed base changes no file and pins nothing;
- no committed variant carries `pinned_via`, and no variant is a lock member.

## Commands
```bash
python -m verification.cases review <case_id> --reviewer NAME   # then:
python -m verification.lock --write
AMASCA_ISOLATION=container AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/blockchain
AMASCA_ISOLATION=container AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/agents
```

## Files
```
verification/variants.py              pin_variants, _variant_stale; generate_one writes UNREVIEWED variant recipes
verification/cases.py                 review() pins variants, returns/prints the pin report; cases_dir parameter
verification/lock.py                  pinned variant recipes become lock members
verification/trusted_set.lock.json    lock.py hash
tests/blockchain/test_p6_variant_pinning.py   new
docs/backlog.md docs/member1/p6-variant-pinning-handoff.md
```

## Limitations / next
- Staleness is checked with sha256 values stored in `variant.json`. The run manifests themselves are under
  gitignored `artifacts/`, so pinning does not re-open them.
- A pinned variant's validation ran while its recipe was UNREVIEWED, and so is not a CONFIRMED result. After
  pinning and `lock --write`, a variant can only confirm in a new attempt.
- Next: your case reviews (`docs/member1/case-review-sheet.md`), then `lock --write`, then the P6.2 frozen
  robustness run.
