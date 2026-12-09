# Semantic capture sidecar v1

`auditor.semantic_capture.capture` is an opt-in producer boundary for retaining
semantic snapshots while a scanner semantic model is available. `write_sidecar`
writes a fresh artifacts/run_id directory. Neither function launches a scanner
or compiler. Existing scanner invocation and detector formats are unchanged.

This milestone supplies validation and storage support. It does not yet supply
a live Slither semantic producer or wire that producer into scan_one. A later
bounded integration must implement and validate that adapter before real capture
is claimed. Passing detector JSON as a semantic snapshot is not supported.

## Producer contract

The snapshot has format_version=1, source_id, build_id, producer, nodes, edges,
anchors and limitations. Producer includes name, version and implementation_sha256.
Nodes carry producer-assigned stable IDs, scanner kind, function identity, relative
source path and byte start/length. Edges carry source/target node IDs, kind and an
explicit producer evidence string. Supported kinds are control_flow,
data_dependency, internal_call and return. Preserve the scanner's actual exposed
relationships; do not manufacture relationships from text order. A CFG edge is
not a control-dependence edge and must not be relabeled for the comparison model.
Anchors map existing Finding IDs to node IDs; all findings require anchors.

All limitation flags must be explicit booleans: unresolved_calls, delegatecalls,
storage_aliasing and truncated. Any true flag currently makes the sidecar
unavailable for downstream consumption, while the raw snapshot remains retained.
Missing semantic fields, unknown formats, unsupported edge kinds and missing
anchors also produce explicit unavailable reasons. Malformed graph structure,
dangling edges, invalid byte spans and identity mismatches raise validation errors.

The caller supplies the full source/build identities, exact source bytes,
compiler executable bytes, Finding records and their canonical identity inputs.
The API recomputes source/build/Finding IDs and verifies source/executable hashes.
Full build metadata retains distribution/runtime distinctions and unknown default
EVM settings. It does not execute the compiler to re-probe its version: recorded
runtime identity must already have been validated by the scanner pipeline.

Detector JSON is copied semantically unchanged. Output hashes bind the detector
record, raw semantic snapshot and Finding records; finding-bindings.json retains
identity inputs. Hashes provide integrity, not authenticity or proof that the
producer's semantic claims are correct. Source/build joins must be independently
checked when integrating a real producer with detector generation.

## Status and validation

CAPTURED means structurally accepted producer evidence only. Every result is
UNREVIEWED with null reviewer and training_eligible=false. No static feature
vectors or finding-centered slices are derived. The existing slice preparer and
comparison gate remain unchanged. No labels, families or splits are created.

Run `python -B -m unittest discover -s tests/data -p test_semantic_capture.py -v`
and `python -B docs/member2/run_checks.py`. Tests use controlled synthetic semantic
snapshots, temporary directories and no compiler/scanner subprocesses. They test
mechanics, not semantic correctness of any live scanner. A later bounded capture
must verify producer API/version, deterministic stable IDs, true dependency
semantics, all omitted constructs and provenance before claiming real slices.
