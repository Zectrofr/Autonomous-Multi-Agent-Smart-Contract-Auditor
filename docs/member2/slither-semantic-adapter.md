# Partial Slither semantic adapter

`auditor.slither_semantic_adapter.capture_from_slither` accepts an already
materialized Slither 0.11.6 object and the existing capture provenance inputs.
It never instantiates Slither, compiles, or invokes a scanner. The implementation
was checked against installed Slither core/cfg/node.py, declarations/contract.py
and source_mapping/source_mapping.py. Its fixtures reproduce those API shapes;
they are synthetic and do not establish live compatibility.

The adapter copies Node.sons as control_flow edges and resolved
Node.internal_calls.function.entry_point relationships as internal_call edges.
It does not reinterpret CFG edges as control dependencies. Stable node IDs bind
bundle path, function canonical name and scanner node_id. Explicit filename
mapping and exact UTF-8 source bytes must agree with model.source_code.
Finding anchors must be supplied from retained detector byte spans and match
exactly one node. Overlap, line proximity and ambiguous spans are not accepted.
Caller-supplied anchor provenance still requires validation during live wiring.

The installed API exposes SSA operations, not a ready-to-copy statement dependency
edge collection. The adapter therefore emits no data_dependency edges. A validated
SSA definition/use and alias-resolution mapping is still needed. There is also no
complete external-call, delegatecall, storage-alias and truncation analysis in this
adapter. Conservative limitation flags keep the snapshot unavailable; they indicate
unknown/possible limitations, not observed vulnerabilities. Missing node spans or
call targets have separate reasons. No return edges or model features are invented.

The sidecar validator now accepts optional unavailable_reasons (uppercase reason
codes). Any producer reason prevents CAPTURED status. The raw partial snapshot
remains retained, while semantic_graph is null, review remains UNREVIEWED and
training_eligible remains false. Existing detector and comparison formats are
unchanged. No Member 1 data, family, label, split or ML-scaffolding deliverable
was changed.

## Measured status and remaining acceptance gate

This task ran no live scan or compiler build. Live sources captured: 0. No new
real-source provenance is claimed. The prior audit counted 114 detector-only
scanner outputs and 90 compiler outputs without source AST sections; these cannot
be passed to this in-memory object adapter. The existing 4,255 findings remain
unavailable, with zero usable graphs/features. Those are prior export counts,
not results of a new corpus run.

Acceptance remains BLOCKED: implement and validate semantic data dependencies,
limitation analysis and anchor provenance; then perform a bounded one-source run
with pinned tools and recorded actual compiler settings, executable/source hashes,
Finding identity inputs and raw detector output. Demonstrate repeatable capture
before claiming real slices. Do not change the reviewed-feature comparison gate.
No GNN training or model evaluation has occurred.

Run focused tests with:
`python -B -m unittest discover -s tests/data -p test_slither_semantic_adapter.py -v`
and `python -B -m unittest discover -s tests/data -p test_semantic_capture.py -v`.
The full runner is `python -B docs/member2/run_checks.py`.
