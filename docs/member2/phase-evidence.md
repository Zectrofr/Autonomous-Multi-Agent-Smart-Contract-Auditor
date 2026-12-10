# Member 2 evidence review, 10 December 2026

Scope follows pages 11–13 of AMASCA_Final_Implementation_Guide.pdf, SHA-256 `60601a84f45a2d254e622dac580a2aa8de1673ee70c34e2383283d387f684126`. Base revision is `43ef135738cd5152257431592028d0dcd7845ee3`.

## P1 verifier

PR #3 merged at `d3dfe1b` and PR #4 at `1e09ded`. The PR #4 head `2689a2f` retains the named output for all 93 tests on Python 3.10.11 and Foundry 1.8.1 with the toolchain required. The two PR head SHAs returned zero GitHub Actions runs. The repository handoff supplies the log. [Per-test names, results, revisions and lines](p1-checks.csv) · [Criterion-level mapping](../member1/p1-phase-summary.md) · [Full log](../member1/p1.3-handoff.md)

| Guide criterion | Retained checks and result |
|---|---|
| P1.1 legitimate behavior, positive and patched controls | LegitimateBehaviour passed on 4/4 fixtures. ReferenceSequence passed on both faulty and both patched fixtures. Boundary and oracle tests passed. |
| P1.2 replay integrity and independent evidence | Verdicts recorded 2/2 positive classes with two fresh processes, both patched controls resisted. NoPrivilegedCallInWindow, RouteAAlone and ManifestTamper passed. |
| P1.3 resistance to false confirmation | All 23 integrity tests passed, including FakeSuccessLogs, ChangedAssertion, SetupOnlyProfit, RevertedAttempts, Timeouts, MissingEvidence, UnauthorizedAccess, IndependentValidation and ZzzGate. |
| Current offline readback of merged P1 | Python 3.10.11 on the Git archive of 1e09ded returned LOCK OK. test_boundary passed 10/10, test_oracles 14/14 and test_decide 9/9. The independent manifest test result above comes from the retained log. |

The later 101-test run supplied 51 passes, one failure, 11 errors and 38 skips. Its node IDs, traceback and tested revision were unavailable. P1's historical acceptance is supported. Attribution of the later 50 non-passes remains open. Member 1 can resolve it from that run's named output. No specific verifier defect was demonstrated in this review.

## P2 project reconciliation

The frozen SmartBugs selection names 75 build units. The SolidiFI scanner manifest names 25 development sources. Both reconcile to their retained scans and build evidence. The available selection does not establish a frozen roster of 100 distinct projects. **0/100 project slots can be credited against that gate.**

[pilot-history.jsonl](pilot-history.jsonl) groups 41 SmartBugs units under 15 explicit origin keys and preserves 34 SmartBugs and 25 SolidiFI unresolved units separately. Each unit carries its pinned revision, source and compiler-output digests, build identity, cohort, selection reference, build attempts, scan result, evidence path and finding count. An origin can identify a benchmark repository or a deployment. Neither establishes independent project lineage on its own. SolidiFI's development membership and original-candidate links leave project lineage unresolved. The historical ledger includes 82 SmartBugs and 25 SolidiFI build attempts from the referenced build reports.

| Cohort and denominator | Attempted / selected | Successful / terminal | Findings | Findings per successful scan | Scan seconds p50 / p95 |
|---|---:|---:|---:|---:|---:|
| Historical SmartBugs units | 75/75 | 75/75 | 1,043 | 13.91 | 1.906 / 3.000 |
| Historical SolidiFI units | 25/25 | 25/25 | 3,212 | 128.48 | 3.484 / 4.250 |
| Prospective benchmark origin groups | 17/17 | 16/17 | 471 | 29.44 | 1.672 / 5.204 |

The prospective plan at `706e840` uses the full 143-unit SmartBugs inventory. It includes every explicit origin with a standalone source and picks the smallest immutable unit ID per origin. Selection reads source inventory only. It yields 17 groups (9 repository origins and 8 deployment origins). The other 92 source units lack an explicit origin. All 17 received fresh Slither scans, including 15 whose bytes also occur in historical results. The 471 findings belong to this separate experiment. One compile failed because the pinned 0.4.15 executable reports a nightly version below the source requirement. Its record remains in the roster, with null findings and label. [Frozen roster](pilot-plan.jsonl) · [Terminal records](pilot-outcomes.jsonl)

The new run used Slither's existing adapter and pinned compiler profiles, one worker, one attempt per origin and a 90-second scanner timeout. Its measured scanner time totaled 31.954 seconds (240.231 seconds in the two historical cohorts). The nearest-rank duration quantiles include failures. A linear estimate at the new sample's mean gives 188 scanner-seconds per 100 comparable standalone inputs. Preparation, project imports, symbolic analysis and peak memory fall outside that estimate. P4 capacity remains unvalidated. Member 2 needs eligible pinned project bundles and lineage evidence before freezing the 100-project roster, plus memory measurements, a declared scale budget, separately timed Mythril and adjudication evidence. Unlabeled findings provide no precision or false-positive-rate denominator.

To reproduce the readback, supply the historical checkout containing the two scanner manifests, compiler reports and selection package. The local follow-up evidence lives under `artifacts/m2-origin-followup/` in the review checkout. Reconciliation validates evidence file hashes and recomputes finding counts. To repeat static scanning, choose a fresh output directory.

```text
python -B -m eval.pilot_reconciliation history <historical-checkout>
python -B -m eval.pilot_reconciliation plan <historical-checkout>
python -B -m eval.pilot_static_followup <historical-checkout> docs/member2/pilot-plan.jsonl <fresh-output>
python -B -m eval.verify_pilot_results docs/member2/pilot-plan.jsonl docs/member2/pilot-outcomes.jsonl artifacts/m2-origin-followup
```

## P3 stage evidence

The retained handoff for `demo-p3b` covers all 20 approved targets (4 fixtures and 16 case targets). It identifies the run, provider, budgets and aggregate results. The authoritative run roster, exported index, per-attempt manifests and local registry receipts were unavailable in the inspected worktrees and repository artifacts. GitHub exposed zero workflow artifacts and zero releases. A target-level table requires the original roster. **0/20 reported targets could be independently joined end to end here.** The target count at each intermediate stage is unknown. [Run evidence summary](../member1/p3-real-cases-handoff.md) · [P3 gate and test mapping](../member1/p3-handoff.md)

| Gate or stage | Measured unit and evidence | Review outcome |
|---|---|---|
| P3.1 scan and ranking | 316 findings in the report. The named ordering is heuristic:slither-impact-confidence-v1. StateMachine, RetryAndResume and Planning cover retry deduplication and visibility. | Named heuristic and historical interface tests supported. Per-target scan and ranking digests missing. |
| P3.2 bounded agent | 108 calls/108 tries, 104,500 prompt tokens and 25,866 completion tokens. 34/36 jobs DONE and 2/36 FAILED. | Real bounded run documented. Two failed sb-proxy jobs are distinct from missing records. |
| P3.2 verdicts | 1/316 confirmed, 2 pending review, 24 other unconfirmed, 4 compilation failures, 4 policy rejections, 1 environment failure, 8 not scheduled and 272 unsupported. | Unscheduled and unsupported findings never establish a negative. Individual target-to-finding joins missing. |
| Evidence validation | 56/116 manifests validated, 60/116 failed validation in the retained run. Three incomplete attempts lacked route-B replay. | Historical validation results supported. Per-manifest digest readback unavailable here. |
| P3.3 report and registry | 36 records committed, historical verification reported zero problems. ReportAndRegistry covers altered evidence and supersession. | Matching commitments reported. Receipt, scoped target identity and report digest joins open. |

The guide accepts a named scanner heuristic for P3. GNN features belong to P4. Member 1 or the run custodian can supply the original local bundle and registry export for Member 2 to finish the joins. The historical stage totals use their own denominators and cannot establish 20 individual outcomes.
