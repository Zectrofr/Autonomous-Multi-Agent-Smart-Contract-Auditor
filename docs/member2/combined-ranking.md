# Combined package ranking

Member 1 owns dataset acquisition, curation, family decisions and frozen splits. This command consumes the retained combined Finding index with its existing dataset/cohort provenance.

Both baseline policy version 1 implementations are reused. Severity orders by recorded scanner impact and finding ID, with unknown severity last. Seeded random starts from sorted Finding IDs. Each Finding appears once in the full ranking. Decisions retain every observation and package reference, with review_status unknown. Top-K exclusions describe selection only.

The measured run at artifacts/m2-combined-rank-01/ranking/ contains 4,255 findings and 4,255 observations. Each policy selects 10 and records 4,245 exclusions. It uses seed 20261209 and local test per-candidate ceilings of one attempt, 2,000 tokens and 30,000 ms. No total-run execution budget is assigned. Ranking consumes zero execution resources. Scores are baseline ranking values. No reviewed-ground-truth performance metrics are produced.

The manifest records input index and package fingerprints, both policies and versions, seed, ceilings and output SHA-256 hashes. Each policy folder contains ranked_candidates.jsonl, selected.jsonl and decisions.jsonl. RankedCandidate remains schema 0.1.0-proposal. Raw evidence references resolve within each explicitly bound input package.

From the repository root, choose a fresh run ID:

```powershell
$python = 'C:\Users\DHRUTHI\AppData\Local\Programs\Python\Python310\python.exe'
& $python -B -m triage.combined_baselines --index artifacts/m2-curated-ids-final/combined-index.json --run-id m2-combined-rank-reproduction --k 10 --seed 20261209 --attempts 1 --tokens 2000 --wall-time-ms 30000
& $python -B -m unittest discover -s tests/ml -p test_combined_baselines.py
& $python -B docs/member2/run_checks.py
```
