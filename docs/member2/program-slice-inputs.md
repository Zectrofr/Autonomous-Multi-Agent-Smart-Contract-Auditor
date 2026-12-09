# Program-slice input preparation v1

This is an unavailable-input audit and provenance preparation path, not a slice
extractor or a trained GNN. No scanner, compiler, label adjudication or split
creation is performed. Member 1 retains ownership of reviewed labels and splits.

The guide's C2 requirement calls for backward/forward slices using control/data
dependencies and interprocedural context, with explicit unresolved-call,
delegatecall, storage-aliasing and truncation flags. The current comparison
contract requires numeric static features in this order:
`visibility_public, has_guard, external_call, delegatecall, unresolved_call`.
Node vectors are `statement, call, branch, storage_read, storage_write, unresolved`;
edge kinds are control 0, data 1 and interprocedural 2. A graph requires extractor
and evidence references, bounded nodes, valid edges and all limitation flags.

The retained Finding packages contain source snapshots, build identity/settings,
scanner detector elements, spans, and parent descriptions. These are not a
complete program-dependence graph. The compiler invocation requested AST output,
but that request does not establish that Slither's semantic dependency graph was
retained. This adapter supports the existing detector-only packages and does not
infer edges, guards or visibility from text or detector names. Future graph
extraction needs its own versioned evidence producer and review.

```powershell
$python = 'C:\Users\DHRUTHI\AppData\Local\Programs\Python\Python310\python.exe'
& $python -B -m triage.slice_inputs --index artifacts/m2-curated-ids-final/combined-index.json --run-id m2-slice-inputs-20261209-01
& $python -B -m unittest discover -s tests/ml -p test_slice_inputs.py -v
& $python -B docs/member2/run_checks.py
```

Choose a new run ID on repetition. Outputs are under
`artifacts/m2-slice-inputs-20261209-01/slice_inputs/`. The versioned preparation
record contract is validated by `validate_record`; the existing Finding schema
is unchanged. `features-unreviewed.json` uses the comparison vocabulary but has
null feature vectors and graphs, null reviewer, explicit reasons and
`UNREVIEWED` status. It intentionally cannot pass the reviewed-feature gate.
No comparison gate changes were made. Zero vectors would incorrectly assert
absent features, so unavailable vectors remain null.

Every record includes the unchanged source bundle and build identity, compiler
executable SHA-256, recorded runtime version, source location and every observation
reference. The complete build identity preserves the 0.4.24 distribution/runtime
distinction and compiler-default EVM selection with null effective fork. Evidence
references resolve through the bound input package and its manifest fingerprint;
this is not a self-contained copy of all input evidence. SHA-256 and the existing
canonical JSON serializer bind outputs; run IDs and absolute directories do not
enter record content. Source/package corruption fails validation, while a valid
Finding with an unresolved location is explicitly unavailable.

Measured retained-input results: 4,255 findings and observations preserved,
3,212 SolidiFI and 1,043 SmartBugs; 0 available graphs or feature vectors;
4,255 unavailable and unreviewed. Reasons overlap:

| Reason | Findings |
| --- | ---: |
| Dependency graph not retained in the supported input contract | 4,255 |
| Function dependency context unresolved | 4,155 |
| Function unavailable | 100 |
| Location unavailable | 100 |
| Recorded location exceeds snapshot line range | 3 |
| Source unavailable | 0 |

The three out-of-range spans are preserved, not corrected or used to fabricate
anchors. Missing imported dependencies would also be flagged; current exported
bundles are standalone. A future scope must establish a provenance-bound semantic
graph/feature extraction method and investigate those locations. No rescan was
authorized or performed to fill the gap. Review evidence, frozen labels/families
and the comparison protocol remain required before training. No model-quality
result follows from these preparation counts.
