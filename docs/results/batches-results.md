# Recorded batches and label snapshot (regenerated from run outputs)

## Case batch `batch-20261217c`

Settings: model qwen2.5-coder:14b, seed 7, max tries 3, 180.0 s, top-k 5; targets 40; batch-summary sha256 `7f5c5e6a9caf740b`. Cells: attempt records by execution status / verdict (every finding of each target, incl. untested ones).

| kind/side | BUILD_ERROR/None | COMPLETED/CONFIRMED | COMPLETED/UNCONFIRMED | NOT_TESTED/None | REJECTED/None | UNSUPPORTED/None |
|---|---|---|---|---|---|---|
| case/faulty | 0 | 6 | 0 | 2 | 0 | 21 |
| case/patched | 0 | 0 | 6 | 0 | 0 | 21 |
| fixture/faulty | 0 | 1 | 1 | 1 | 0 | 3 |
| fixture/patched | 0 | 0 | 2 | 0 | 0 | 4 |
| variant/faulty | 0 | 8 | 4 | 6 | 0 | 65 |
| variant/patched | 1 | 0 | 10 | 2 | 1 | 64 |

## Generated-recipe batch `gen-batch-20261217`

Generated recipes: 28; accepted: 0; not accepted: 28; seeds [7, 2]; summary sha256 `9b438c95758fe8ee`.

| acceptance criterion failed | recipes |
|---|---|
| control_clean | 28 |
| original_violated | 28 |
| reproducible_seeds | 28 |

Job outcome per seed (verdict / reason):

| outcome | seed 2 | seed 7 |
|---|---|---|
| None / POLICY_REJECTED | 0 | 1 |
| None / UNSUPPORTED_TARGET | 6 | 6 |
| UNCONFIRMED / EVIDENCE_CONTRADICTION | 1 | 1 |
| UNCONFIRMED / NO_VIOLATION_ESTABLISHED | 21 | 20 |

## Label snapshot `5`

Records 1629, attempts 2949, conflicts 0; manifest sha256 `e4d72c6072fcc635`.

| split | POSITIVE | NEGATIVE_SCOPE | UNLABELED |
|---|---|---|---|
| test | 8 | 0 | 82 |
| train | 0 | 0 | 596 |
| unassigned | 7 | 0 | 426 |
| validation | 0 | 0 | 510 |
| total | 15 | 0 | 1614 |
