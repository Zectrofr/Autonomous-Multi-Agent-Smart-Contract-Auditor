# Negative universe (P2.2)

Fixed before any false-positive figure is computed. Applies to the benchmark label sources (SolidiFI, SmartBugs
Curated) matched by `data/p4_bench_labels.py`, to the review sheet `docs/member1/p2-adjudication-sheet.md`
(`data/p2_adjudication.py`), and to any scanner-analysis table built from them.

## Unit

A unit is **(source, category, location)**:
- **source**: one indexed source (`source_id`, joined by normalised sha256; never by file or contract name) whose
  scan status is `scanned`;
- **category**: a benchmark bug type that the benchmark annotates **on that source** (SolidiFI: the injected type of
  the file; Curated: the categories listed for the file in `vulnerabilities.json`), compared through the mapping
  table in `docs/member1/p4-benchmark-labels-handoff.md`;
- **location**: the inclusive line span of one scanner Finding on the text the scanner read.

## What can become a negative

A unit enters the negative universe only when **all** of these hold:
1. the source was scanned (status `scanned`);
2. the Finding has a line span;
3. the Finding's detector maps to a category annotated on that source (a benchmark is complete only for the types
   it annotates);
4. the row was sampled into the adjudication sheet with negative-eligible = yes (strata `F_UNMATCHED_SAME_TYPE`
   and `F_POS_MULTI_ANNOTATION`);
5. a human reviewer recorded `NOT_A_VIOLATION_IN_SCOPE` for it, and the row's `review_status` is no longer
   UNREVIEWED.

Such a unit is a **benchmark false positive for that category**. It is not a `NEGATIVE_SCOPE` ReviewedLabel: the
verifier stays the only source of `NEGATIVE_SCOPE` (reason `SCOPED_NEGATIVE_REVIEWED`), and nothing in P2 writes one.

## What never counts as a negative

- **Unmatched findings** (`BENCHMARK_UNMATCHED`) that have not been reviewed: they stay unlabeled.
- **Findings of a category the benchmark does not annotate on that source** (`...:unmatched:outside-annotated-types`,
  stratum `F_UNMATCHED_OVERLAP_OTHER` and the unsampled rest): the benchmark says nothing about them.
- **Timeouts and failures**: `compile_timeout`, `scan_timeout`, `compile_failed`, `compile_blocked`, `scan_failed`,
  `source_mismatch`, `error`, `worker_crash`, `not_scanned`, a scanned-text hash mismatch (stratum `S_NOT_SCANNED`).
  These are unknowns.
- **Findings without a line span** (one per scanned source, e.g. `solc-version`).
- **Annotated locations no finding matched** (`A_NO_MATCH`) and annotation types with no Slither detector (TOD,
  integer overflow, front running, short addresses, other): these are the recall side, never negatives.
- **Annotated lines dropped by the line map** (`A_LINES_DROPPED`).
- **Unlabeled code**: every source of the P4 corpus scan outside the two benchmarks (the 100,000-source scan has no
  annotations), and every non-annotated part of a benchmark source.
- **Unreviewed rows**, and rows marked `UNCLEAR` or `VIOLATION_NOT_ANNOTATED`.
- **Repeated annotation rows** from identical annotated files (counted once as a location).

## Metric rule

- **FPR is not reported** until the adjudication sheet is reviewed. All rows are UNREVIEWED today, so the negative
  universe is currently **empty** and no FPR, specificity or precision figure is computed from the benchmark matches.
- After review, the only figure the reviewed sample supports is a per-(benchmark, category) **reviewed-subset
  precision** (confirmed matches / reviewed eligible findings), reported with its sample size and stratum
  weights. A true FPR needs true-negative units (annotated-category locations with no finding); those are not
  enumerated by the matcher, so FPR stays unreported unless such a universe is built and reviewed separately.
- Automatic `POSITIVE` matches are benchmark agreement, not verifier `CONFIRMED` results.
