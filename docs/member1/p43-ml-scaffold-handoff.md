# P4.3 ML scaffold handoff (C1 XGBoost, C2 slice GNN)

Owner: Member 1 (P4 dataset and ML work moved from Member 2 on 2026-12-09; branch names below are historical).

Branch `member2/p4-ml-scaffold`. Code and synthetic tests only; no model was trained on
real data and no result is claimed.

## Files
- `triage/ml_data.py` (new): inputs, label policy, split join, sufficiency guard, metrics, baselines.
- `triage/features.py` (extended; legacy `extract_features` unchanged): `FindingEncoder`, `base_features`,
  `load_meta` (refuses verdict / attempt / trace / label fields), `family_stats` (unlabeled sizes).
- `triage/train_xgb.py` (new): XGBoost ranker, grid selected on validation PR-AUC, seeds 0 1 2 by default.
- `triage/gnn/slice_graph.py`, `triage/gnn/model.py`, `triage/gnn/train_gnn.py` (new).
- `triage/requirements-ml.txt` (new), `triage/README.md` (section added).
- `tests/ml/p43_synthetic.py`, `tests/ml/test_p43_{data,xgb,gnn}.py` (new).

## Inputs
- Findings JSONL (shared Finding records), ReviewedLabel JSONL, `data/splits/p4-splits.json`
  (`amasca.p4-splits/v1`, from PR #22), a source_id -> family_id map (`{"source_families": {...}}`
  or the scan-set fields/rows doc), optional metadata JSONL, and for C2 a graphs JSONL.
- The source map must use the same source identity as the Finding records (sha256-based IDs);
  never a filename or contract name.

## Commands
    python -m triage.train_xgb --findings F --labels L --splits data/splits/p4-splits.json \
        --source-families MAP --meta META --run-id RUN
    python -m triage.gnn.train_gnn ... --graphs GRAPHS --run-id RUN
Both exit 2 and print the verified-label counts per split when fewer than `--min-labels`
(default 50) verified labels exist, train lacks either class, or validation has no positive.

## Tests
    OMP_NUM_THREADS=1 python -m unittest discover -s tests/ml -v
    Ran 36 tests ... OK   (14 existing + 22 new)

## Limitations / unresolved
- Not trained on real data: there are no verified labels on the P4 corpus yet (guard will refuse).
- `program_from_slither` is tested only against duck-typed stand-ins, not a real Slither run
  (running scans was out of scope for this task). A graph-extraction CLI over pilot builds is not wired.
- `data/splits/p4-splits.json` is not on main until PR #22 merges.
- Slice data edges are def-use over CFG reachability, not full SSA data dependence.
- Multi-seed uncertainty is mean/std only; paired family-level resampling is not implemented yet.
