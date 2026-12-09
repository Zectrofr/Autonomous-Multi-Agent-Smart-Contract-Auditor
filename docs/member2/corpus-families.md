# Corpus lineage and split preparation

This preparation step does not assign labels or claim a final ML split. The
25 local sources have 25 distinct normalized contents and **zero established
independent project families**. Source derivation and project-family membership
are recorded separately. A later investigation linked all 25 sources to exact
normalized original-content candidates; this does not establish their upstream
revision history or whether originals are clones. We conservatively place the
whole corpus in one uncertainty component. No final train/validation/test split
is created, and the current assignment file excludes all 25 pending clone
review. A component is a split grouping policy, not a claim that every member is
the same project.

## Evidence and measured limits

The existing `auditor.build_corpus` copies buggy sources and expands BugLog
spans into local annotations. It records a benchmark path and category but no
upstream revision, original-project mapping, original source hash, Etherscan
address or patch history. The historical ingestion revision remains unknown.
The current investigation pins these official repositories independently:

- [SolidiFI-benchmark at 72ab2fc54b3f69f86692bbbd327b42659fb73612](https://github.com/DependableSystemsLab/SolidiFI-benchmark/tree/72ab2fc54b3f69f86692bbbd327b42659fb73612)
- [SolidiFI at ebb02e3c511a3c93975822101cbbbdaa12a33da0](https://github.com/DependableSystemsLab/SolidiFI/tree/ebb02e3c511a3c93975822101cbbbdaa12a33da0)

The initial bounded acquisition retained 106 files / 904,713 bytes: 25 buggy
sources and 25 injection logs, 50 candidate originals from the official tool,
READMEs and LICENSE files for both repositories, and two injection
implementation files. A repeatable complete acquisition includes the 42
official reentrancy snippets as well (148 files total).
No upstream code was executed. Every response has an immutable revision URL
and exact SHA-256 in `provenance.json`. The fetch command uses fixed paths,
six workers, 30-second request timeouts and a 2 MB per-response bound.

All 25 local buggy sources match the benchmark after **CRLF-to-LF only**;
zero match byte-for-byte. All 25 local injection-span lists match the retrieved
BugLogs. The actual local byte hashes are retained, not replaced by normalized
hashes. Retained Finding source IDs are recomputed from those local byte hashes,
sizes and repository paths; all 25 agree with the current corpus.

The first reconstruction removed whole annotated `bug_lines`. It found one
exact candidate (`buggy_25.sol` to `contracts/25.sol`) and failed for 24. That
method was incorrect for this injector: insertion happens at a byte offset two
bytes before the matched source text, often leaving the original line's
indentation after the injected snippet. BugLog line locations are in the
currently modified file, and prior insertion lengths adjust later locations.
The log `length` is the snippet's line count; it is not enough to delete those
entire lines and recover surrounding original bytes. Code transformations and
security weakening are also implemented by the tool, though the pinned corpus
logs report `code snippet injection` here.

The pinned `solidifi.py` processes candidate injection locations in reverse
order. Its `inject_file.update` seeks to `offset-2` and inserts the snippet
bytes plus a newline. After an insertion, `adjust_injected_loc` shifts existing
BugLog locations at or after the insertion by the inserted snippet line count;
the newly appended `loc` is therefore in the currently modified file's line
coordinates, not the untouched original. The block-insertion branch uses a
separate `+1` location and `+2` adjustment. Log `length` is snippet line count.
All 25 local logs have `approach=code snippet injection`; the alternative code
transformation and security weakening functions exist in the tool but are
commented out by its default entry point.

The corrected investigation pins all 42 reentrancy snippets from the official
injection-tool revision and removes only exact snippet bytes plus their adjacent
insertion newline. It records sequential byte offsets, removed bytes and hashes,
snippet references, and before/after files for replay. Newline normalization
changes CRLF to LF only; Solidity tokens, literals, comments and other bytes are
preserved. Comparing the result with all 50 pinned candidate originals produces
**25 exact normalized content matches**. Sources 1-21 and 23-25 each match their
same-numbered candidate; `buggy_22.sol` matches both `contracts/22.sol` and
`contracts/36.sol`, so the candidate path is ambiguous. Thus there are 24
unique candidate paths, one tied source, and one previous whole-line-deletion
match. Exact content reconstruction identifies candidates but cannot prove the
historical copy or generation event. For the official content at this pinned
revision, all 25 reconstructed results are exact; no similarity score is used
as an identity.

These original-content links do not establish family independence. In
particular, exact matching every source to a candidate original does not show
that `contracts/1.sol` through `contracts/50.sol` are mutually unrelated.
Cross-original clone analysis is still open. There are zero exact-normalized
duplicate pairs among the local buggy sources. No local patched pair is claimed.
License files are preserved as evidence; repository licensing alone is not a
new assertion about every original contract's rights.

## Grouping and validation contract

`data.family_manifest` uses SHA-256, deterministic canonical JSON and the existing
source identity/inventory helpers. Normalization replaces CRLF with LF only;
comments, identifiers, whitespace and lone CR bytes remain significant.

Exact normalized-content equality automatically joins sources. Explicit
`original`, `patch` and `variant` links require evidence references, and reviewed
project-lineage assertions require resolution evidence. Union-find applies
transitive closure. Conflicting project identities inside a joined component
are rejected. Component IDs hash the sorted member source IDs. Scanner findings,
severity, predictions and execution outcomes play no part in grouping.

The current builder records derivation matches without claiming project IDs.
Records stay `lineage_status=unresolved`; the investigation uses an explicit
`keep_uncertainty_group_together` policy to place this entire cohort in one
component until clone relationships are reviewed. Such unresolved records may
be assigned together by a future proposed split, but never into different
splits. The current run assigns them `excluded` and creates no split. Future
reviewed original/patch/variant links may refine this conservative component.
The validator checks evidence availability/hashes, not the truth of a human
assertion. A matching unsigned hash is not authentication.

`families.json` records source/annotation snapshots, source IDs, raw/normalized
hashes, dataset origin, immutable upstream revision, upstream matching mode,
log checks, license references, original matching evidence, unresolved reasons,
components, links and evidence file hashes. `historical_ingestion_revision` is
null. The original Finding manifest and its source identity table are retained.

The validation command accepts a JSON array of `{source_id, split}` records.
Allowed split values are `train`, `validation`, `test`, `excluded`. It requires
exactly one assignment for every known source. Unknown IDs, duplicate/missing
assignments, unresolved sources in ML splits, contradictory lineage and
cross-split family/duplicate leakage fail clearly with a nonzero exit status.
It recomputes components rather than trusting supplied component IDs. Excluded
records do not train or evaluate a model. `excluded-assignments.json` is a
quarantine accounting artifact, **not a proposed training/test split**.

Once lineage is sufficient, a later version can produce a seeded, explicitly
proposed family-level split (guide suggestion 70/15/15). No seed or class balance
is claimed now because no eligible family split was generated and no reviewed
class labels exist. Near-duplicate review and cross-dataset deduplication remain
required before freezing families.

## Reproduction

Completed local build and validation (repository root, PowerShell):

```powershell
py -B -m data.family_manifest build --package artifacts/m2-ids-20261204/finding_records --provenance artifacts/m2-lineage-evidence-20261204/data --run-id m2-families-20261204
py -B -m data.family_manifest validate --directory artifacts/m2-families-20261204/data --assignments artifacts/m2-families-20261204/data/excluded-assignments.json
py -B -m unittest discover -s tests/data -p test_family_manifest.py -v
py -B docs/member2/run_checks.py
```

The complete bounded acquisition uses the same URLs and file plan as the final
artifact (requires network; choose a fresh run ID):

```powershell
py -B -m data.family_provenance --run-id m2-lineage-repeat
py -B -m data.family_manifest build --package artifacts/m2-ids-20261204/finding_records --provenance artifacts/m2-lineage-repeat/data --run-id m2-families-repeat
py -B -m data.lineage_investigation --previous artifacts/m2-families-repeat/data --snippets artifacts/m2-lineage-repeat/data --run-id m2-map-repeat
py -B -m data.family_manifest validate --directory artifacts/m2-map-repeat/data --assignments artifacts/m2-map-repeat/data/excluded-assignments.json
```

Pass its directory as `--snippets` to `data.lineage_investigation` to reproduce
the content comparisons offline. Existing destinations are refused; downloads
and generated manifests remain local artifacts. The local corpus and prior
source/build/finding/ranking reports were not modified.

Investigation command:

```powershell
py -B -m data.lineage_investigation --previous artifacts/m2-families-20261204/data --snippets artifacts/m2-lineage-complete-20261209/data --run-id m2-map-repeat
py -B -m data.family_manifest validate --directory artifacts/m2-map-repeat/data --assignments artifacts/m2-map-repeat/data/excluded-assignments.json
py -B -m unittest discover -s tests/data -p test_lineage_investigation.py -v
py -B docs/member2/run_checks.py
```

Artifacts: `artifacts/m2-lineage-evidence-20261204/data/` (initial 106-file evidence),
`artifacts/m2-map-extra-20261204/data/` (separate 42-snippet evidence),
`artifacts/m2-families-20261204/data/` (superseded first analysis), and
`artifacts/m2-map-20261204/data/` (first corrected investigation),
`artifacts/m2-lineage-complete-20261209/data/` (148-file pinned acquisition),
and `artifacts/m2-map-final-20261209/data/` (complete corrected investigation).
The complete acquisition contains 917,296 downloaded bytes.
The
corrected package reports 25/25 exact normalized original-content matches, zero
unresolved content reconstructions, one ambiguous original path match, and
25 unresolved project-family memberships. It groups all 25 in one conservative
uncertainty component; zero are currently selected for a split, and all 25 are
excluded in its assignment artifact. This is a cohort handling policy, not a
count of one proven family. The prior package's match remains intact for
comparison. Tests: 5 new reconstruction/grouping tests; full Member 2 runner
**109 passing tests** (77 data, 12 ML, 6 evaluation, 14 integration).

Source files for review: `data/family_manifest.py`, `data/family_provenance.py`,
`data/lineage_investigation.py`, `tests/data/test_family_manifest.py`,
`tests/data/test_lineage_investigation.py`, and this note. Existing identity/inventory
dependencies must accompany earlier milestone commits; no Git staging changed.

Next data dependency: resolve the `contracts/22.sol` versus `contracts/36.sol`
candidate ambiguity where possible, then investigate clone/project relationships
across all 50 originals and acquire original project/source provenance. Review
whether to keep the current whole-cohort uncertainty block or split evidenced
subfamilies. Only then propose family splits and review label eligibility and
coverage, before adding pinned datasets.
This bounded 25-source preparation does not complete the guide's full P4.1
large-corpus acquisition or the required XGBoost/GNN comparison.
