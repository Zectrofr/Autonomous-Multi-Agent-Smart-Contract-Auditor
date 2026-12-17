# Case positives under the current lock: label snapshot v5 (2026-12-17)

Branch `blockchain/case-positives-v5`. Re-runs the accepted case and fixture targets and their pinned variants under
the current trusted-set lock and builds label snapshot v5, so the case positives no longer depend on v3.

## Why v3's evidence stopped validating

Every attempt's evidence manifest records the sha256 of each trusted file (the trusted set pinned by
`verification/trusted_set.lock.json`) at the time of the run. `evidence.labels` only turns a CONFIRMED attempt into a
POSITIVE when the manifest validates against the **live** lock (`evidence/validate.py`). The generated-recipe work
(PR #48, #50) changed five trusted files: `evidence/validate.py`, `verification/abi.py`, `verification/lock.py`,
`verification/recipe.py` and `verification/solc_pins.json`. The lock was updated with them, so every manifest made
before (batches `batch-20261211b` and `batch-20261211d`, the sources of v3) now fails with five errors of the form
`trusted file evidence/validate.py differs from the pinned lock`. Snapshot v4 therefore recorded those 15 attempts as
`CONFIRMED not labelled` (reason: `CONFIRMED but the evidence manifest is invalid (5 error(s) ...)`) and had
0 POSITIVE. This is the intended behaviour: evidence is only trusted under the code that produced it; it is never
re-labelled by hand. The fix is a fresh run under the current lock.

## Command

Main checkout on `main` (`aa52e0b`), `verification.lock --check` -> `LOCK OK` before and after. Model warm-up first
(`qwen2.5-coder:14b`, digest `9ec8897f747e`, a 5-token request with `keep_alive` 2h), then the batch launched
detached:

```
set AMASCA_ISOLATION=container
python -m pipeline.batch --run-id batch-20261217c --provider ollama --model qwen2.5-coder:14b --seed 7 \
  --time-s 180 --no-labels
python -m evidence.labels build --no-inherit --exports <40 exports of batch-20261217c> \
  <56 exports of gen-batch-20261217>
```

Same settings as the v3 batches: seed 7, 180 s, 3 tries, top-k 5, max tokens 24,000, container mode,
accepted-only (default).

## Batch `batch-20261217c`

Selected 40 targets, skipped 102 unaccepted (same selection as v3): 4 P1 fixture sides, 6 AUTO_VALIDATED base cases
x 2 sides, their 12 pinned variants x 2 sides. Run 2026-12-17 12:59:55 to 14:03:11 UTC (63.3 min of target time);
40 / 40 exported, 0 stage failures.

| kind / side | CONFIRMED | UNCONFIRMED | NOT_TESTED | other | UNSUPPORTED |
|---|---|---|---|---|---|
| fixture / faulty | 1 | 1 | 1 | 0 | 3 |
| fixture / patched | 0 | 2 | 0 | 0 | 4 |
| case / faulty | 6 | 0 | 2 | 0 | 21 |
| case / patched | 0 | 6 | 0 | 0 | 21 |
| variant / faulty | 8 | 4 | 6 | 0 | 65 |
| variant / patched | 0 | 10 | 2 | BUILD_ERROR 1, REJECTED 1 | 64 |

15 CONFIRMED attempts, all on faulty targets; **no patched target was CONFIRMED**. CONFIRMED targets (identical to
v3): `access-faulty`, `eth-telephone` base + v2, `sb-multiowned` base, `sb-simple-dao` base + v1 + v2,
`sb-unprotected0` base + v1 + v2, `sbe-delegatecall-1` base + v1, `swc-simple-ether-drain` base + v1 + v2.
Not confirmed in this run (also as in v3): `reentrancy-faulty`, `eth-telephone` v1, `sb-multiowned` v1 and v2,
`sbe-delegatecall-1` v2. These are unconfirmed, not negative; the reference trigger confirms all of them.
The BUILD_ERROR (`sbe-delegatecall-1--v2.patched`) and REJECTED (`swc-simple-ether-drain--v2.patched`) attempts
carry no verdict and give no label.

## Label snapshot v5

`artifacts/labels/v5/` (gitignored), parent v4, built without inheritance from 96 exports, all made under the
current lock: 40 from `batch-20261217c` and 56 from `gen-batch-20261217` (so v5 keeps v4's generated-recipe
records). The old `batch-20261211b` / `batch-20261211d` exports are not sources.
`labels.jsonl` sha256 `5da44cd13f52238bb0a742644ba45ec387c064d5228ee4fb0e5f45cccb2f4169`,
`manifest.json` sha256 `e4d72c6072fcc635459b48a06683d0371cbb39dc7fb40d54b2bc2b15c7a286d6`.

| label value | count |
|---|---|
| POSITIVE | **15** (v3: 15, v4: 0) |
| NEGATIVE_SCOPE | 0 |
| UNLABELED | 1,614 |
| records / findings | 1,629 |
| attempts | 2,949 |
| conflicts | 0 |

By split: test 8 POSITIVE / 82 UNLABELED; unassigned 7 / 426; train 0 / 596; validation 0 / 510.
By family (POSITIVE / UNLABELED): `fam:ethernaut:telephone` 2 / 4, `fam:sbe:delegatecall-forward` 2 / 4,
`fam:smartbugs:multiowned` 1 / 5, `fam:smartbugs:simple-dao` 3 / 3, `fam:smartbugs:unprotected0` 3 / 3,
`fam:swc:simple-ether-drain` 3 / 2, `unassigned` 1 / 1,570.

The positives are still all on test-split or unassigned sources, so they add 0 training rows: no retrain on v5
(inputs would equal v3's). The promoted models stay `p5-retrain-v3`.

## Files changed

- `tests/blockchain/test_verifier_labels.py`: the real-artifact test now reads `batch-20261217c` (the
  `batch-20261211b` export fails validation under the current lock).
- `docs/member1/case-positives-v5-handoff.md` (this file), `docs/status.md`.

## Tests (this branch, `.venv` Python 3.11, plain `artifacts/` directory)

| suite | result |
|---|---|
| `tests/blockchain` | Ran 212 tests in 653.4s, OK (skipped=1) |
| `tests/agents` | Ran 71 tests in 214.2s, OK (skipped=1) |
| `tests/pipeline` | Ran 36 tests in 6.0s, OK |
| `tests/data` | Ran 190 tests in 19.8s, OK (skipped=1) |
| `tests/ml` | Ran 86 tests in 10.0s, OK |
| `tests/integration` | Ran 17 tests in 3.4s, OK |
| `tests/evaluation` | Ran 16 tests in 0.4s, OK |

The blockchain skip is the real-artifact label test (no `artifacts/batch-20261217c` in the worktree). Run against
the main checkout's artifacts, `test_verifier_labels` tests matching `real`: Ran 2 tests, OK, skipped 0.

## Limitations

- One seed, as in v3; the 5 unconfirmed faulty targets may confirm under another seed.
- Any later change to a trusted file invalidates v5 in the same way; re-run this batch after such a change.
- Fixture targets have no family and no split (`unassigned`).

## Next step

Raise generated-recipe yield and run a second generated batch so verifier labels reach the train split; then
repeat the retrain cycle.
