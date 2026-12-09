# Member 2 status after SmartBugs Finding export

The denominator is the Member 2 capability rows in requirements-matrix.md, derived from the exact guide. Joint gates require separate evidence and approvals. There is no justified overall percentage.

| Phase or gate | Member 2 status | Evidence |
|---|---|---|
| P0 record proposals | Partial | schemas/proposals/0.1.0 and schema tests. Final cross-member approval remains pending. |
| P2 compiler and scanner adapters | Completed for this 100-build-unit cohort | m2-compiler-profiles-02/build_preflight, m2-curated-slither-01/scanner, retained SolidiFI pilot. 75 SmartBugs sources compiled and scanned, 1,043 observations. Earlier SolidiFI 25 sources contributed 3,212. |
| P2 broader pilot gate | Partial | Build units are counted. Independent project coverage, Mythril and full resource/scaling metrics remain pending. |
| P3 Member 2 interfaces | Partial | Finding exports and baseline RankedCandidate records. Durable integrated pipeline evidence pending. |
| P4.1 corpus and families | Partial | Pinned 143-source SmartBugs acquisition and 100-unit selection. SolidiFI development cohort retained together. License review, family review and frozen ML splits pending. |
| P4.2/P4.3 model comparison | Partial | Severity/random baselines tested. Reviewed training dataset, XGBoost and slice-GNN evaluation pending. |
| P5 reviewed feedback | Not complete | ReviewedLabel proposal exists. Measured training/promotion cycle pending. |
| P6 Member 2 pair manifests/analysis | Not complete | Independently validated pairs and frozen analysis pending. |
| P7 evaluation protocol | Partial | Unknown-aware metric tests and protocol documentation. Frozen four-arm results and uncertainty estimates pending. |
| X1/X2 Member 2 reporting/UI | Not complete | Requires later agreed interfaces and evidence. |
| P8 reproduction/handoff | Partial | Reproducible local commands and evidence packages. Full release gate pending. |

Current tests passed 13 legacy identity tests and 5 SmartBugs identity tests. Full runner passed 137 tests (105 data, 12 ML, 6 evaluation, 14 integration), including those focused tests.

The completed export is artifacts/m2-curated-ids-final/finding_records/. The sibling combined-index.json validates both package fingerprints and records 4,255 observations and 4,255 unique Finding IDs. The final package fingerprint matches the earlier export in run m2-curated-ids-02, confirming rerun stability. The relocation test validates a copied exported package.

Source changes in this work are auditor/finding_records.py, auditor/verify_smartbugs_build.py, auditor/smartbugs_findings.py, tests/data/test_smartbugs_findings.py, docs/member2/finding-identities.md and this status note.

Publishing is blocked by earlier source dependencies absent from HEAD and 4,000 pre-existing staged paths, including artifacts. This task preserved that index. The configured branch is member2/corpus-inventory. The requested attribution grep returned no matches. No commit or push was attempted. Review and publish prerequisite source/schema milestones before committing this adapter alone.

The next concrete Member 2 task is to exercise both existing ranking baselines against the new SmartBugs Finding package, then plan combined ranking input consumption with dataset/cohort provenance.
