# Offline evaluation and dashboard

Open dashboard/index.html directly. It includes the retained SolidiFI and SmartBugs
observations, both baseline rankings, the Curated test table from the P4.3
handoff, and historical demo-p3b totals. The cohorts are independent. Use the
Data & downloads page for the Markdown report, metric CSV and full JSON.
The JSON contains the observations and input SHA-256 values. The dashboard
works without a server. Source and package paths are local inputs only.

## Reproduction

From the repository root with Python 3.10+, set $a to the retained artifacts
directory. To reproduce the included page in PowerShell:

~~~powershell
$a = 'D:/AMASCA/Autonomous-Multi-Agent-Smart-Contract-Auditor/artifacts'
python -B -m eval.report --findings "$a/m2-ids-20261204/finding_records/findings.jsonl" --findings "$a/m2-curated-ids-final/finding_records/findings.jsonl" --pilot "$a/member2-slither-pilot-20261203/scanner/manifest.json" --pilot "$a/m2-curated-slither-01/scanner/manifest.json" --rank "$a/m2-combined-rank-01/ranking/scanner-severity/ranked_candidates.jsonl" --rank "$a/m2-combined-rank-01/ranking/seeded-random/ranked_candidates.jsonl"
python -B dashboard/build.py --report artifacts/evaluation/report.json --output artifacts/evaluation/index.html
Start-Process artifacts/evaluation/index.html
~~~

On a fresh checkout, python -B -m eval.report uses data/findings.csv alone
for the scanner panel. Its row numbers are display IDs only. Supply --out DIR
to change the report directory. The default is artifacts/evaluation. Use a
fresh directory for each experiment. Keep raw and private outputs local.
Run python -B -m unittest discover -s tests/evaluation and
python -B docs/member2/run_checks.py for regression checks.

## Inputs for Member 1

All JSON uses UTF-8. JSONL has one object per line. Only supply compatible
exports from the same run within each section. Fingerprints record the bytes
read. They do not authenticate the producer.

* --scan results.jsonl accepts data/p4_scan.py rows (unique source_id,
  status, timings.total_s, findings_count and findings). Alternatively repeat
  --findings for normalized Finding files. Optional --pilot manifests in
  matching order reconcile Slither JSON digests with scanner references.
  Durations use nearest-rank percentiles. Source units are the denominator.
* Repeat --rank for full RankedCandidate files with finding_id, model_id,
  rank and score. Each method must cover every ID once. Rank overlap counts
  common top-K IDs. Scanner baseline v1 has integer severity scores.
* --models accepts triage.p43_train's manifest.json, specifically
  settings.unmatched_as_0.metrics.test_curated. Otherwise the published
  test_curated table in docs/member1/p43-first-training-handoff.md supplies
  the means and paired 95% family intervals. This is a historical proxy
  experiment with unmatched benchmark annotations coded as zero. Its 104
  families are separate from the scanner view. SolidiFI test results are
  excluded due to possible shared base contracts. Scores are uncalibrated.
* --pool pool.json is a separate reviewed evaluation input. Supply frozen=true,
  threshold_split="validation", thresholds keyed by method, train_families,
  validation_families, reviewed_negatives (true only with a reviewed negative
  universe) and rows covering the exact loaded Finding IDs. Each row has
  finding_id, family_id, split="test", fixture=false, scores keyed by method
  (null means abstain), label (1/0/null), review_status="APPROVED",
  independent=true, scope_id and review_ref. Supply only equivalent scoped
  adjudications. Upstream owns label generation and split freeze. Missing
  approval/reference leaves truth unknown. The consumer checks declared
  family overlap, not undeclared lineage. Include all arms on the same pool.
  Use separate frozen runs per seed. Use at least three stochastic seeds for
  final comparisons. No seed pooling across repeated finding IDs.
* --export DIR takes evidence.export's attempts.jsonl and index.json, one
  final outcome per finding. Resource totals cover the exported jobs only.
  Missing attempts, tokens, wall_time_ms or cost_usd suppress that total.
  Supply --audit audit.json for independent execution metrics. Include
  run_id, independent=true, frozen budget (attempts, token and time limits,
  preprocessing and binding constraints), known_exploitable and benchmark_ids
  arrays of independently established root IDs including scanner misses,
  and jobs with attempt_id, fixture boolean, replay_passed (boolean/null),
  confirmed (independent adjudication), review_ref and root_id. One export
  and audit per arm and budget. Root IDs must be globally scoped in that run.
  The dashboard displays registry snapshots. It makes no live chain claim.
* --registry accepts JSONL records from Registry.get for one chain and contract,
  with id, issuer, target_id, manifest_hash, report_hash, runtime_code_hash,
  block, verdict, revoked and supersession fields. --robustness takes JSONL
  pair_id, original and variant (boolean outcomes or null when unresolved).
  --replay takes JSONL incident_id and status. Include evidence references
  where available. Keep historical replay separate from held-out scoring.

## Reading the measures

PR-AUC uses average precision with equal scores grouped. Reviewed performance
uses the known subset. Abstaining on a known positive misses it for recall.
Unknown top-K rows stay in the denominator for lower/upper precision bounds.
Recall@K includes known positives outside K and abstentions. Recall intervals
use the same 1,000 family draws per method (seed 42), dropping draws without
positives. Execution confirmation precision requires adjudication of all
nonfixture claims. Deduplicated confirmed roots are reported per supplied
budget. No missing or failed attempt supplies a security label.
