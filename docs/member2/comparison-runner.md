# Gated model comparison (P4.2/P4.3, P7 preparation)

The current real corpus has no supplied, verified reviewed-label/frozen-split
handoff for its 4,255 findings. Member 1 owns those deliverables. No labels,
family assignments, splits, or model performance were created by this task.

Run the prerequisite gate from the repository in PowerShell (choose a fresh ID):

```powershell
$python = 'C:\Users\DHRUTHI\AppData\Local\Programs\Python\Python310\python.exe'
& $python -B -m eval.comparison --index artifacts/m2-curated-ids-final/combined-index.json --run-id m2-comparison-gate-20261209-02
& $python -B -m unittest discover -s tests/evaluation -v
& $python -B docs/member2/run_checks.py
```

Missing prerequisites yield `BLOCKED`, `model_evaluation_ran: false`, null
metrics, and CLI exit 2. Existing artifact directories are rejected. The
manifest binds the combined index, package fingerprints, implementation bytes,
Python version, and output hashes. With no reviewed handoff, all findings stay
unknown. Failed attempts and benchmark matches are never label substitutes.

## Proposed handoff contract

`--handoff path/to/manifest.json` is a provisional integration contract, not a
Member 1 dataset or a claim of approval. Version 1 requires `owner: member1`,
`frozen: true`, `synthetic: false`, `input_index_sha256`, `provenance_refs`, and
`files_sha256`. Every referenced file is a safe relative path with a verified
SHA-256. Required files:

- `labels.json`: current ReviewedLabel 0.1.0-proposal records. Approved positive
  or scoped negative labels need reviewer/time/evidence and matching source,
  build, property, environment and attacker scope. Missing and UNLABELED records
  stay unknown. Resolve duplicate/superseded labels before freezing.
- `splits.json`: frozen reviewer/provenance and one assignment per finding,
  with finding ID, family ID, split, reviewed lineage and evidence references.
  Exclusions need reasons. Families and source IDs cannot cross splits.
  SolidiFI `development_only` observations cannot enter validation/test.
- `features.json`: reviewed pre-execution provenance, fixed feature vocabularies
  from `eval.comparison`, identity-bound records, and typed slices or explicit
  unavailable reasons. Slices retain extractor/evidence, truncation, unresolved
  call, delegatecall and storage-aliasing flags; edges are control (0), data (1),
  or interprocedural (2). No automatic graph extraction is provided here.
- `protocol.json`: frozen reviewer, scope, four arms in `ARMS` order, exact
  `CONFIG` and model version, at least three distinct seeds, positive K,
  per-candidate ceilings and 100–10,000 family bootstrap replicates.

Training requires both reviewed classes in train/validation/test, at least two
families per partition, and both training classes with slices. These minimum
checks do not establish statistical adequacy. Hashes verify bytes, not reviewer
authority, honest feature extraction or completeness of family provenance;
Member 1 review and protocol acceptance remain necessary.

## Implemented plumbing and limits

Optional XGBoost and CPU PyTorch backends use fixed configurations, training-only
known labels, and deterministic seeds. The two-layer typed message-passing GNN
mean-pools finding slices; unavailable test slices use the XGBoost metadata
fallback with coverage counts. No dependency installation or model fitting was
performed in this milestone. Actual backend execution still needs validation
with an accepted handoff and pinned dependency environment; mocked synthetic
tests establish orchestration only.

The same held-out finding pool and K feed severity, seeded random, XGBoost and
GNN rankings. Outputs retain observations, unknown truth, full ordering and
selection flags. Scores are ranking values, not calibrated exploitability.
The current metric implementation covers unknown-aware top-K precision bounds,
known-candidate recall and paired family-bootstrap differences versus severity.
Validation data are reserved; there is no hyperparameter or threshold tuning.
PR-AUC, thresholded prediction tables, calibration, scanner-miss denominators,
execution arms, actual resource budgets and root-cause yield remain future P7
work. Per-candidate ceilings are not total experiment budgets. No execution
resources are consumed by this runner. This is not a completed P4/P7 gate.

The real-data blocked report is retained under
`artifacts/m2-comparison-gate-20261209-02/comparison/` (the earlier `-01` report
is also preserved). It reconciles 3,212 SolidiFI plus 1,043 SmartBugs observations
and 4,255 unique findings. Missing: reviewed labels/frozen families, reviewed
features/program slices, and a frozen comparison protocol. Next: agree this
handoff contract with Member 1, then validate optional model backends and finish
the preregistered metric contract before any real comparison claim.
