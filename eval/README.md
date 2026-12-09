# Evaluation

Run `python -B -m eval.harness` for a read-only legacy-input inventory.
This command reports unavailable metrics explicitly and does not overwrite
`gap_report.md`, train on the evaluation set or join execution by contract name.

The historical gap report is invalid for research claims. Failed attacks and
unmatched annotations cannot establish negatives; predictions cannot supply
their own evaluation truth. See `docs/member2/evaluation-protocol.md`.

Pure helpers `prediction_metrics` and `top_k_summary` support unknown labels
and abstentions. They require independent scoped truth supplied by the caller.
They do not authenticate evidence or implement the future execution pipeline.

The versioned interface proposal is in `docs/member2/interfaces-proposal.md`.
Member 1/Member 2 approval is required before dependent integration.

Run all local checks: `python -B docs/member2/run_checks.py`.
