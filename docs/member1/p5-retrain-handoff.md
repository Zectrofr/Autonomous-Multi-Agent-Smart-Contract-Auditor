# P5 retrain with verifier labels, model registry, promotion rule: handoff (branch `blockchain/p5-retrain`)

Owner: Member 1. From `main` at `9c74246`. Code only: the real retrain waits for verifier label snapshot v1
(`artifacts/labels/v1`, written by `evidence/labels.py` on `blockchain/verifier-labels`).

## What was built
- `triage/p5_retrain.py` (new): `--verifier-labels <snapshot dir>`. Runs the P4.3c training (`triage.p43_train.run`:
  same splits, `check_no_test_leak`, seeds, settings, features, selection on validation, family-bootstrap metrics,
  manifest layout) with verifier labels merged into the benchmark labels:
  - read only verifier records (`label_source` "verifier" or kind EXECUTION_REVIEW / PATCH_REVIEW); superseded
    records ignored; APPROVED POSITIVE = 1, APPROVED NEGATIVE_SCOPE = 0; UNLABELED and other statuses ignored;
  - a verifier label overrides the benchmark label of the same finding_id (counted: same value / changed value, with
    direction); two disagreeing verifier labels exclude the finding (its benchmark label is dropped, it stays unknown);
  - join by finding_id only; labels whose finding_id is not in the benchmark findings table (case / fixture findings)
    are counted as not joined, with that reason; joined labels are counted per split; "training rows contributed" =
    joined labels in the train split. With 0 joined the run still trains (benchmark-only) and the report says
    "verifier labels contributed 0 training rows (the trained content is benchmark-only)";
  - the snapshot's labels.jsonl sha256 must match its manifest.json (refused otherwise); `label_snapshot`
    (dir, version, labels sha256, manifest sha256, parent, source run ids, counts) and `selection`
    (`test_used_for_selection: false`) are written into the models manifest;
  - manifest schema `amasca.p5-models/v1`, so the old latest-manifest rule never picks a candidate; `report.md` next to
    the manifest repeats the P4.3c tables (settings, per-pool metrics with seed std and family-bootstrap 95% intervals,
    max mean unknown in top-k).
- `triage/model_registry.py` (new): `artifacts/models/registry.json`, append-only with a sha256 chain (seq,
  prev_entry_sha256, entry_sha256; an edited, reordered or removed entry makes the registry unreadable). Entry:
  model_id, kind C1/C2, created, trained_utc, manifest + sha256, data hashes, label_snapshot, validation and test
  metrics as reported, selection record, model files + sha256, promoted, decision record, parent.
  Rule `promotion-v1` (constant `PROMOTION_RULE`): promoted only if candidate validation PR-AUC (seed mean, setting
  unmatched_as_0) >= current promoted validation PR-AUC - 0.01, same splits sha256, and the manifest records no test
  data in selection. Test numbers are stored and shown, never read by the decision. Rejected candidates stay with
  promoted false and the reason; parent = the promoted model at decision time (rollback reference).
- `triage/ml_data.py`: `load_inputs(..., label_merge=None)` hook before the split assembly.
  `triage/p43_train.py`: `run(..., label_merge, manifest_extra, schema)` (defaults unchanged).
- `pipeline/stages.py`, `pipeline/run.py`: without `--xgb-dir`, the promoted C1 registry entry is used (manifest and
  model sha256 checked against the entry); the report names the source, registry path, entry seq, model id, entry
  sha256 and decision. No registry: the P4.3c latest-manifest rule, and the report says "no model registry at ...".
  Verifier logic untouched.

## Baseline registered (real, no retraining)
    python -m triage.model_registry register-baseline
Registry `C:/MajorProject/AMASCA/artifacts/models/registry.json`, 2 entries, from
`artifacts/models/p43c-first-20261210/manifest.json` (setting unmatched_as_0, seed mean of 3):
| seq | model_id | val PR-AUC | test PR-AUC |
|---|---|---|---|
| 0 | C1:p43c-first-20261210/unmatched_as_0 | 0.8930 | 0.8913 |
| 1 | C2:p43c-first-20261210/unmatched_as_0 | 1.0000 | 0.9688 |

## Commands
    python -m triage.model_registry show
    python -m triage.p5_retrain --run-id p5-retrain-v1 --verifier-labels artifacts/labels/v1 --epochs 30 --boot 1000 --threads 4
    python -m triage.model_registry decide --candidate artifacts/models/p5-retrain-v1
    python -m pipeline.run --contract verification/cases/sb-multiowned/faulty.sol --run-id e2e-registry-c1 \
        --artifacts-root C:/MajorProject/AMASCA/artifacts

## Tests (real output, `.venv` Python 3.11, below-normal priority, OMP_NUM_THREADS=2)
- `python -m unittest discover -s tests/ml -v` -> `Ran 78 tests` / `OK` (new: `test_p5_retrain.py` 10,
  `test_model_registry.py` 9).
- `python -m unittest discover -s tests/pipeline` -> `Ran 19 tests` / `OK` (new: registry model used and named,
  changed manifest refused, no registry keeps the old rule and says so).
- `python -m unittest discover -s tests/data` -> `OK (skipped=1)`.
- Dry run on a synthetic corpus (120 findings) and a synthetic snapshot (5 records: 2 POSITIVE, 2 NEGATIVE_SCOPE,
  1 PENDING; one finding_id not in the table), in a temp dir: baseline trained with `triage.p43_train`, candidate
  with `triage.p5_retrain`, both registered / decided in a temp registry. Report: 4 usable labels, 3 joined (train),
  1 not joined (not in the findings table), overrides same 2 / changed 1 (0->1), 3 training rows contributed;
  promotion-v1 promoted C1 and C2 (delta +0.0000). Synthetic numbers only, not results.

## Limitations

- **C2 promotion margin (owner decision: rule kept as written).** The C2 baseline validation PR-AUC is 1.000, so a C2 candidate is promoted only at 0.990 or higher. `promotion-v1` leaves C2 almost no margin; this is accepted, not a defect.
- **Verifier labels are test-only (owner decision).** Verifier labels come from case and fixture contracts, which are not rows of the benchmark findings table, and the positives so far sit in test-split families. They contribute 0 training rows by design (no leakage). Next upgrade: generated recipes for scanned train-split corpus contracts (reentrancy and access-control property families), so the verifier can produce train-split labels.
- C2 baseline validation PR-AUC is 1.000 (optimistic, selection on validation), so a C2 candidate needs >= 0.990.
- Verifier labels change the validation label set; the decision compares seed-mean validation PR-AUC on each run's
  own validation labels (same family split). Label counts of both are stored in the decision record.
- Verifier labels from case / fixture runs have finding_ids outside the benchmark findings table, so they cannot join;
  until verifier labels exist for P4 corpus findings, the retrain is expected to be benchmark-only.
- The snapshot format is read defensively (several manifest key layouts for the sha256 / version); it should be
  checked against `evidence/labels.py` once that lands.
- Only C1 is used by the pipeline; C2 entries are registered and decided but not wired.

## Next
After snapshot v1 exists: the retrain, `decide`, and a pipeline demo with the promoted model (GPU free).
