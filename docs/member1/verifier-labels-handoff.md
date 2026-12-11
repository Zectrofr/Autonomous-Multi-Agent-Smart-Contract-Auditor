# Verifier labels and batch runs: handoff (branch `blockchain/verifier-labels`)

From `main` at `74fbf01` (PR #40 auto-validation, PR #41 lock fix). P5.1 groundwork: ReviewedLabel records built from
verifier exports, versioned snapshots, and a batch runner over the approved targets.

## What was built

- `evidence/labels.py` (`python -m evidence.labels build|show`): one ReviewedLabel per finding (schema
  `0.1.0-proposal`) from `export/attempts.jsonl` + `export/index.json`. Rule `verifier-labels-v1`:
  - APPROVED POSITIVE only for CONFIRMED with a valid evidence manifest (`evidence.validate`) and an accepted recipe
    review (REVIEWED or AUTO_VALIDATED, read from the sha-checked recipe copy in the attempt evidence; v1 fixture
    recipes count as reviewed, the verifier's own gate).
  - APPROVED NEGATIVE_SCOPE only for VERIFIED_NEGATIVE_SCOPE (also needs a valid manifest and an accepted recipe).
  - Everything else UNLABELED: unconfirmed, untested, unsupported, failed, timed out. Never a negative.
  - Conflicting candidates, sources or scopes for one finding: excluded and counted (`conflicts.json`).
  - `label_source`: the schema requires an object, so kind `EXECUTION_REVIEW` with `reviewer_id: "verifier"`.
  - Attempt ids are written `<run>/<attempt_id>` (attempt ids repeat across runs).
- Snapshots `artifacts/labels/v<N>/`: `labels.jsonl`, `decisions.jsonl` (one row per attempt with its rule
  outcome), `conflicts.json`, `manifest.json` (counts by value / family / split, sha256 of labels and decisions,
  parent version and manifest sha256, source run ids and export sha256s, rule version). Never overwritten; the next
  build is N+1. Family: the recipe's `family_id`; split: the P4 scan-set row whose `raw_sha256` equals the source
  sha256, else `unassigned` (never guessed).
- `pipeline/batch.py` (`python -m pipeline.batch`): runs `pipeline.run` over every approved target (P1 fixtures,
  base cases, accepted variants; faulty and patched), one export per target, resumable, crashes recorded with the
  error (never a negative). **Owner decision: accepted-only by default** (`--accepted-only`; `--all-targets` for
  the old behaviour): unaccepted targets cannot produce labels and are skipped and counted.

## Runs

Settings: `qwen2.5-coder:14b` (digest `9ec8897f…`), seed 7, `--time-s 180`, 3 tries, top-k 5, container mode.

```
AMASCA_ISOLATION=container python -m pipeline.batch --run-id batch-20261211b --provider ollama \
  --model qwen2.5-coder:14b --seed 7 --time-s 180 --no-labels
AMASCA_ISOLATION=container python -m pipeline.batch --run-id batch-20261211d --kinds variant ... (same)
python -m evidence.labels build --no-inherit --exports <16 non-variant exports of batch-20261211b> \
  <24 exports of batch-20261211d>
```

Selected 40 targets, **skipped 102 unaccepted** (17 UNREVIEWED base cases x 2 sides = 34, their 34 variants x 2
sides = 68). Selected: 4 P1 fixture sides, 6 AUTO_VALIDATED base cases x 2 sides = 12, their 12 pinned variants
x 2 sides = 24.

| run | targets | attempts by outcome |
|---|---|---|
| `batch-20261211` | 40 | every attempt INFRA_ERROR / ENVIRONMENT_FAILURE: lock mismatch on `verification/abi.py` (fixed in PR #41). Not used; snapshot v1 records it |
| `batch-20261211b` | 40 (16 usable) | 7 CONFIRMED, 25 UNCONFIRMED / NO_VIOLATION_ESTABLISHED, 3 NOT_TESTED, 2 POLICY_REJECTED. The 24 variant targets failed before any attempt (run id with `~`, see below); snapshot v2 records it |
| `batch-20261211c` | stopped | the job id still carried `~`; stopped after the first target, not used |
| `batch-20261211d` | 24 variants | 8 CONFIRMED, 39 UNCONFIRMED / NO_VIOLATION_ESTABLISHED, 8 NOT_TESTED, 6 POLICY_REJECTED, 3 COMPILATION_FAILED; 0 stage errors |

## Label snapshot v3 (the one to use)

`artifacts/labels/v3/` (gitignored), built from 40 exports (16 from `batch-20261211b`, 24 from `batch-20261211d`),
no inheritance. `labels.jsonl` sha256 `962837235c169e1d41093eb561d4384292851054342845e94d04b3de383f18ea`.
v1 (lock failure) and v2 (variants unusable) are kept as records, all their labels UNLABELED or superseded by v3.

| label value | count |
|---|---|
| POSITIVE (APPROVED) | **15** |
| NEGATIVE_SCOPE | 0 |
| UNLABELED | 214 |
| conflicts excluded | 0 |
| findings / records | 229 |

By family (POSITIVE / UNLABELED): `fam:ethernaut:telephone` 2 / 4, `fam:sbe:delegatecall-forward` 2 / 4,
`fam:smartbugs:multiowned` 1 / 5, `fam:smartbugs:simple-dao` 3 / 3, `fam:smartbugs:unprotected0` 3 / 3,
`fam:swc:simple-ether-drain` 3 / 3, `unassigned` 1 / 192 (the P1 fixture and scanner findings without a recipe family).

By split: **test 8 POSITIVE / 76 UNLABELED; unassigned 7 / 138; train 0; validation 0.**

POSITIVE targets (15 of 20 faulty targets): `access-faulty` (P1 fixture), `eth-telephone` base + v2,
`sb-multiowned` base, `sb-simple-dao` base + v1 + v2, `sb-unprotected0` base + v1 + v2, `sbe-delegatecall-1`
base + v1, `swc-simple-ether-drain` base + v1 + v2. No CONFIRMED on the 5 other faulty targets in this batch
(`reentrancy-faulty` fixture, `eth-telephone` v1, `sb-multiowned` v1 and v2, `sbe-delegatecall-1` v2): unconfirmed
in this run, not negative (the reference trigger confirms all of them). No patched target was CONFIRMED.
6 of the positives carry a scanner finding id (`fd-…`): on those sources the Slither finding outranked the case's
seed finding and took the job; the label joins by finding id and source sha256, never by name.

**No verifier label is in a train-split family** (owner decision: case contracts stay test-only, no leakage), so
the retrain gets 0 training rows from verifier labels. Next upgrade (recorded in `docs/status.md`): generated
recipes for scanned train-split corpus contracts (reentrancy and access-control property families).

## Fixes made while running

- Variant target names carried `~` into the pipeline run id and the job / attempt ids, which the verifier
  restricts to `[A-Za-z0-9._-]`: every variant job failed with a stage error (recorded as INFRA_ERROR, no label).
  `pipeline.batch.target_name` and the job ids in `pipeline/run.py` and `agent/pipeline.py` now map `~` to `--`.
- The real-artifact label test now reads an export made under the current lock (`batch-20261211b`); the old
  `e2e14-*` manifests fail validation since PR #40 changed the trusted set (by design).

## Tests (container mode, `.venv` Python 3.11)

| suite | main (`74fbf01`) | this branch |
|---|---|---|
| `tests/blockchain` | Ran 178 tests, OK | **Ran 193 tests in 389.5s, OK (skipped=1)** |
| `tests/agents` | Ran 62 tests, OK (skipped=1) | **Ran 62 tests in 178.5s, OK (skipped=1)** |
| `tests/pipeline` | | **Ran 16 tests in 1.6s, OK** |

New: `tests/blockchain/test_verifier_labels.py` (15 tests: rule table, conflicts, snapshots never overwritten,
schema validity, batch dry-run / resume / accepted-only filter, target names are valid run ids). The blockchain
skip is the real-artifact label test: the suite ran with a plain `artifacts/` directory (the worktree's link to
the main checkout's `artifacts/` resolves outside the repo root); run alone with the link it passes.

## Limitations

- 15 positives, all on test-split or unassigned sources: they measure the verifier and generator, they do not
  train the rankers.
- One batch seed; the 5 unconfirmed faulty targets may confirm under another seed.
- Fixture targets have no family id and no split (not in the P4 scan set): `unassigned`.
