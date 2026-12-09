# Retained semantic evidence investigation

Guide requirements: pages 6 and 14 require finding-centered backward/forward
control/data-flow slices with interprocedural context and explicit unresolved
calls, delegatecalls, storage aliasing and truncation flags.

## Audited evidence

A read-only inventory of the retained SmartBugs compiler-profile run, SmartBugs
scanner run and SolidiFI scanner pilot inspected 204 parseable stdout.json or
slither.json files. There were 90 compiler outputs with top-level contracts,
sourceList and version keys, and 114 scanner outputs whose results contained
only detectors. No source AST section was present in those compiler outputs.
The inventory stores each path and SHA-256 under the fresh local run
artifacts/m2-semantic-evidence-audit-20261209/inventory.json. It includes smoke
and attempt records; these counts are not unique sources or findings. This is
an audit of those output files, not a claim about every file on disk.

The compiler profile requests ABI, bytecode and source maps. The scanner adapter
retains detector JSON, normalized findings and diagnostics. Detector elements
provide anchors and parent descriptions, not complete statement-level dependency
edges. Source maps do not establish reaching definitions, control dependence,
resolved call targets or storage aliasing. No extraction adapter is justified by
these outputs. No scans or compiler builds were run for this investigation.

## Required extraction contract

Keep the existing comparison vocabulary: static features visibility_public,
has_guard, external_call, delegatecall, unresolved_call; node features statement,
call, branch, storage_read, storage_write, unresolved; edge types control=0,
data=1, interprocedural=2. Syntax containment or textual order must not be
substituted for these semantic edges. Each feature requires a defined semantic
predicate and evidence. The current comparison contract caps graphs at 512 nodes
and requires extractor/evidence references and all limitation flags.

Bind semantic exports to the unchanged source bundle, build ID, executable hash,
actual compiler version, full settings and Finding IDs. Preserve distribution
identity separately from runtime identity for Solidity 0.4.24; compiler-default
EVM selection remains explicit with unknown effective fork where unresolved.
Record extractor version, environment and input/output hashes, source byte spans,
function identities, stable node IDs, typed edges and call-resolution evidence.
Sort nodes/edges deterministically before assigning indices. Missing or ambiguous
anchors, dependencies or build joins produce unavailable records with reasons.
Generated records remain unreviewed; labels, families and splits stay with Member 1.

## Bounded capture proposal

1. First locate any independently retained, provenance-bound compiler AST or
   crytic-compile archive outside the audited output contract. Validate its source
   hashes, build settings, compiler identity and imports before using it.
2. If such an archive exists, try an offline, extraction-only pilot on at most
   three representative sources. Instrument subprocess creation to reject any
   compiler invocation. Stop if the pinned parser cannot load the archive without
   compilation. Do not expand to a corpus run.
3. If no suitable archive exists, a future separately authorized scanner run must
   retain its compiler AST/compilation unit and export semantic IR, CFG, read/write
   sets and call targets while the scanner model is alive. Capturing this data
   requires changing retention at the producer; rerunning a detector-only export
   will not repair the gap. This investigation does not authorize that run.
4. Derive control dependence from the CFG and data dependence from definitions,
   uses and storage effects; bind interprocedural edges to resolved calls. Retain
   unresolved edges explicitly. Review semantic correctness before claiming the
   comparison vocabulary is populated. Test determinism, relocation, corrupted
   identities, unresolved calls and truncation with manually checked small cases.

The existing export reports 4,255 unavailable findings and zero usable graphs or
feature vectors. This investigation did not regenerate that export or establish
new usable-input counts. Training remains blocked, and no model was trained or
evaluated. Member 1 deliverables and the comparison gate are unchanged.
