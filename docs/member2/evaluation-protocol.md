# Ground truth and evaluation correction

Task: P2.2 correction, with P0.3 approval dependency; P7 protocol preparation only.

Benchmark annotations describe injected locations/categories. A line match is
not exploitability; a non-match is not safety. Keep annotations separate from
execution records and reviewed labels. The current legacy corpus provides no
reviewed binary finding labels, so all 3,212 finding rows remain unlabeled for
security evaluation. This does not claim there are no bugs.

The legacy execution CSV has nine aggregate rows (one reported true, eight
reported false), not nine independent verified results or nine total attempts.
It lacks stable finding/attempt IDs and cannot support joins or status-specific
rates. Preserve all rows, including repeated contract names and failed attempts.
Do not infer timeout/build/runtime classifications from free-text evidence for
measured reports. Do not turn the reference self-test into autonomous yield.

## Prediction metrics

Use independently adjudicated property-level truth from frozen families.
Evaluation predictions cannot also supply truth. Unknown truth stays in total,
unknown and label-coverage counts; binary metrics use only the declared known
scope. Unknown denominators must be visible beside any labeled-subset precision.
No denominator means null/unavailable, not 0% performance.

Abstentions remain visible. A known positive abstention is missed for recall;
a negative abstention is not a true negative. FPR additionally requires an
explicit reviewed negative universe and no known-label abstentions in the
current metric helper. Labels must refer to equivalent property/environment
scope, not globally safe contracts.

Top-K reports requested K, actual selected count, unknown count, coverage,
labeled-subset precision and conservative lower/upper precision bounds.
Candidate-pool recall uses every known positive in the pool, including those
outside K. End-to-end recall needs the independent benchmark vulnerability
inventory including scanner misses; it remains unavailable until supplied.

## Execution metrics after interface approval

Keep a separate execution table. Count distinct independently confirmed root
causes, not attempts or overlapping findings. Report all selected findings,
unscheduled findings, failed attempts, timeouts, unsupported/build/infra errors,
replay success, attempt counts and actual resource use. Preserve ranking
exclusions and scanner misses in their respective denominators.

Freeze four arms (scanner; scanner+ML; scanner+execution; scanner+ML+execution),
thresholds, budgets, seeds, executor/prompts and family splits before outcomes.
Use random/severity baselines, XGBoost and program-slice GNN comparison. Keep
prediction quality separate from confirmed-exploit yield. Use paired
family-level uncertainty and at least three stochastic seeds where applicable.
Do not train on held-out families, their variants, reference exploits or
retrieval examples. Historical replay X1 is a separate post-P7 stratum; X2
registry/AuditGate verifies provenance/policy, not blanket safety.

## Current boundary

The corrected harness inventories legacy data and supplies pure metric helpers.
It does not claim a completed independent evaluator, execution ingestion,
reviewed-label pipeline, family splitting, model training or experiment run.
Legacy training is deliberately blocked until reviewed labels and frozen splits
are available. Optional logistic regression can return then; C1 XGBoost and C2
GNN remain required. The old reports and dashboard are archived, not corrected
research results. Dashboard regeneration is blocked pending approved interfaces.
