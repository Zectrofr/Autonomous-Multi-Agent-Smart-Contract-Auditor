"""Partial Slither 0.11.6 object adapter; no scanner or compiler invocation."""
from pathlib import Path
from auditor.finding_records import canonical, digest, identity
from auditor.semantic_capture import require, write_sidecar


def snapshot_from_slither(model, *, source, build, source_bytes, filenames,
                          finding_spans, scanner_version):
    """Copy exposed CFG/call relationships, leaving dependency analysis blocked.

    filenames explicitly maps Slither absolute filenames to bundle paths.
    finding_spans contains evidenced (path, byte-start, byte-length) anchors;
    a unique exact node match is required. Line overlap is never an anchor.
    """
    require(scanner_version == '0.11.6', 'Unsupported Slither version')
    require(build['source_id'] == identity('source', source), 'Build/source mismatch')
    require(set(filenames.values()) == set(source_bytes), 'Filename coverage mismatch')
    for filename, path in filenames.items():
        require(filename in model.source_code and model.source_code[filename].encode('utf-8') == source_bytes[path],
                'Slither source bytes mismatch')
    reasons = {'DATA_DEPENDENCY_EXPORT_UNAVAILABLE', 'LIMITATION_ANALYSIS_UNAVAILABLE'}
    nodes, objects, ids = [], {}, set()
    functions = [f for c in model.contracts for f in c.functions_and_modifiers_declared]
    for function in functions:
        for node in function.nodes:
            span = node.source_mapping
            path = filenames.get(span.filename.absolute)
            if path is None or span.length <= 0:
                reasons.add('NODE_SOURCE_MAPPING_UNAVAILABLE')
                continue
            key = digest(canonical([path, function.canonical_name, node.node_id]))
            require(key not in ids, 'Ambiguous node identity')
            ids.add(key)
            nodes.append(dict(id=key,kind=node.type.name,function=function.canonical_name,
                              path=path,start=span.start,length=span.length))
            objects[id(node)] = (key,node)
    edges=[]
    for key,node in objects.values():
        for child in node.sons:
            if id(child) not in objects:
                reasons.add('CFG_TARGET_UNAVAILABLE');continue
            edges.append(dict(source=key,target=objects[id(child)][0],kind='control_flow',evidence='Node.sons'))
        for call in node.internal_calls:
            entry=getattr(getattr(call,'function',None),'entry_point',None)
            if id(entry) not in objects:
                reasons.add('INTERNAL_CALL_TARGET_UNAVAILABLE');continue
            edges.append(dict(source=key,target=objects[id(entry)][0],kind='internal_call',
                              evidence='Node.internal_calls.function.entry_point'))
    anchors={}
    for fid,span in finding_spans.items():
        matches=[n['id'] for n in nodes if (n['path'],n['start'],n['length']) == tuple(span)]
        anchors[fid]=matches if len(matches)==1 else []
    return dict(format_version=1,source_id=identity('source',source),build_id=identity('build',build),
                producer=dict(name='slither-partial-object-adapter',version='0.11.6-adapter-v1',
                              implementation_sha256=digest(Path(__file__).read_bytes())),
                nodes=sorted(nodes,key=lambda n:n['id']),edges=sorted(edges,key=canonical),
                anchors={k:v for k,v in sorted(anchors.items())},
                limitations=dict(unresolved_calls=True,delegatecalls=True,storage_aliasing=True,truncated=False),
                unavailable_reasons=sorted(reasons))


def capture_from_slither(model, root, run_id, *, filenames, finding_spans, scanner_version, **inputs):
    require(set(finding_spans) <= {f['finding_id'] for f in inputs['findings']}, 'Unknown finding span')
    snapshot=snapshot_from_slither(model,source=inputs['source'],build=inputs['build'],
        source_bytes=inputs['source_bytes'],filenames=filenames,finding_spans=finding_spans,
        scanner_version=scanner_version)
    return write_sidecar(root,run_id,snapshot=snapshot,**inputs)
