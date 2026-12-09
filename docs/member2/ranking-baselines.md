# Evidence-bound ranking baselines

`py -B -m triage.baselines` consumes the existing Finding package offline. It
does not train, execute contracts, run scanners, or use labels/verdicts/traces.
Legacy commands and the seven-column CSV are unchanged. Finding and
RankedCandidate schemas remain `0.1.0-proposal`; baseline policy version is `1`.

## Policies and eligibility

Every validated unique finding ID is eligible, including unavailable locations
and missing severity. Invalid packages fail instead of silently shrinking the
pool. IDs identify scanner observations, not distinct root-cause bugs. All
observations associated with each ID remain referenced in the decisions output.

`scanner-severity`: descending raw Slither impact, mapped case-insensitively to
High=4, Medium=3, Low=2, Informational/Info=1, Optimization=0. Missing/blank or
unrecognized impact has fallback score -1, after all recognized values. Separate
missing/unrecognized counts and original values are recorded. If a finding has
multiple observations, use the highest recognized severity; report any missing
values even when another observation supplies severity. Ties use ascending full
finding ID. Normalized CSV severity is not used because normalization can hide
missing values and combines Informational with Optimization.

`seeded-random`: start with ascending full finding IDs, initialize a private
`random.Random(seed)`, assign one `random()` value per ID, then sort descending
by that score with ascending ID ties. Input record ordering cannot affect the
result. No global RNG state is changed. Seed is required for both policies and
ignored for severity ordering. The runtime Python version is recorded.

All scores have `score_semantics=RANKING_SCORE` and model IDs
`baseline:scanner-severity:v1` or `baseline:seeded-random:v1`. Severity ordinals
and random values are baseline ranking values, not calibrated probabilities or
estimates of exploitability. The companion selection probability is distinct:
0/1 for deterministic severity selection; min(K,N)/N for the seeded random
policy over seeds (ignoring negligible finite RNG score ties), not a probability
that a warning is a vulnerability.

## Validation, references and output contract

The reader snapshots and verifies every file listed in the input manifest using
the identity adapter's SHA-256/path helpers. It validates supported package
versions, Finding schemas, source/build preimages and copied source bytes,
finding preimages, contiguous observation positions, counts, scanner metadata
and raw JSON-pointer references. It requires each Finding's scanner references
to match its observation mappings. Severity comes from those exact raw records,
with agreement against their finding identity inputs; no filename-only join is
used. These checks establish integrity/consistency, not signed authenticity or
a fresh audit of compiler execution.

Each fresh `artifacts/<run_id>/ranking/` contains:

- `ranked_candidates.jsonl`: the complete ordered pool, schema-validated, with
  contiguous one-based ranks and proposed per-candidate budgets.
- `selected.jsonl`: the top min(K,N) RankedCandidate records in rank order.
- `decisions.jsonl`: every finding, rank, selected flag, WITHIN_TOP_K/OUTSIDE_TOP_K
  reason, selection probability, severity diagnostics and all observation refs.
- `input-manifest.json`: exact original manifest bytes.
- `manifest.json`: requested K, effective counts, policy/version/seed, runtime,
  budget declarations, output hashes and input package location/fingerprint.

Input fingerprint means SHA-256 of exact input `manifest.json` bytes, whose
file-hash map binds the retained files. References in decisions resolve relative
to `manifest.input_package`, a repository-relative directory. Preserve that
bound input package alongside the ranking output; the ranking output is not a
standalone copy of scanner evidence. Relocating the repository preserves refs.
Existing run directories are refused. Temporary same-volume staging precedes
publication. The input package and previous runs are never rewritten.

## Budget interpretation

Explicit positive integer ceilings are required for attempts, tokens and
wall-time milliseconds. Tokens/wall time are total ceilings per candidate
across its attempts, not per attempt. K must be a nonnegative integer: K=0
selects none; K>N selects N; an empty valid pool emits empty JSONL files and zero
counts. No execution resource is consumed by ranking; CPU/time used to read,
validate and rank is preprocessing, not a claimed zero computation cost.

The manifest's sum of selected ceilings is a planning envelope, **not a total-run
budget or scheduling guarantee**. `total_run_budget` is null. The next scheduler
must enforce per-candidate ceilings and a separately frozen total-run budget
with the same executor across arms. Concurrent wall times do not add up to
elapsed run time. No AttemptResult or security verdict is produced here.

## Reproduction and measured pilot

Exact completed commands (PowerShell, repository root; use new run IDs to repeat):

```powershell
py -B -m triage.baselines --package artifacts/m2-ids-20261204/finding_records --policy scanner-severity --k 10 --seed 42 --attempts 1 --tokens 2000 --wall-time-ms 60000 --run-id m2-sev-v1-20261204
py -B -m triage.baselines --package artifacts/m2-ids-20261204/finding_records --policy seeded-random --k 10 --seed 42 --attempts 1 --tokens 2000 --wall-time-ms 60000 --run-id m2-rnd-v1-20261204
py -B -m unittest discover -s tests/ml -v
py -B docs/member2/run_checks.py
```

Both outputs: **3,212 eligible findings, 10 selected, 3,202 excluded; 3,212
observations retained**. Missing/unrecognized severity counts are zero. Each
candidate's local test ceiling is 1 attempt, 2,000 tokens and 60,000 ms. Selected
ceilings sum to 10 attempts, 20,000 tokens and 600,000 ms; actual execution use
is zero. Packages are at `artifacts/m2-sev-v1-20261204/ranking/` and
`artifacts/m2-rnd-v1-20261204/ranking/`. Earlier successful exports without the
runtime-version field remain at `artifacts/m2-severity-20261204/ranking/` and
`artifacts/m2-random-20261204/ranking/`.

Tests: 11 new baseline tests; 12 ML tests including the existing training guard.
Full Member 2 runner: **93 passing tests** (61 data, 12 ML, 6 evaluation,
14 integration). This is a one-seed plumbing pilot, not a measured ranking
quality comparison. Future stochastic evaluation requires multiple seeds.

Next dependency: Member 1 scheduler ingestion by exact finding ID, preservation
of selection/exclusion provenance, enforcement of per-candidate and total-run
budgets, and independently verified execution outcomes. Required future XGBoost
and finding-centered program-slice GNN comparisons remain open, with equal pools
and budgets, frozen family splits and independently reviewed scoped labels.
Unresolved outcomes and benchmark overlap must never become training negatives
or positives automatically. Legacy model training remains blocked accordingly.
