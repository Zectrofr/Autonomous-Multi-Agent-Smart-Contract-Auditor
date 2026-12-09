"""Capture a producer-supplied semantic snapshot; never compile or infer edges."""
import json
import re
from pathlib import Path

from auditor.finding_records import canonical, digest, identity, relative
from schemas.proposal_validation import validate_proposal

VERSION = "semantic-capture-v1"
EDGE_KINDS = {"control_flow", "data_dependency", "internal_call", "return"}
FLAGS = {"unresolved_calls", "delegatecalls", "storage_aliasing", "truncated"}


def require(value, reason):
    if not value:
        raise ValueError(reason)


def capture(*, source, build, source_bytes, compiler_bytes, findings,
            finding_identity_inputs, detector_record, snapshot):
    """Validate an explicit producer contract and retain incomplete evidence.

    A snapshot is supplied by an in-process semantic producer, not Slither's
    detector JSON. CAPTURED means structurally valid, never reviewed or trainable.
    """
    sid, bid = identity("source", source), identity("build", build)
    require(build.get("source_id") == sid, "Build/source mismatch")
    compiler_hash = build.get("compiler_sha256") or build.get("compiler_files_sha256", {}).get("bin/solc.exe")
    require(compiler_hash == digest(compiler_bytes), "Compiler executable mismatch")
    require(isinstance(build.get("compiler_version"), str) and build["compiler_version"], "Missing runtime version")
    require(isinstance(build.get("settings"), dict) and build["settings"], "Missing settings")
    paths = [relative(f["path"]) for f in source["files"]]
    require(len(paths) == len(set(paths)) and paths, "Invalid source bundle")
    require(set(paths) == set(source_bytes), "Missing or extra source bytes")
    for item in source["files"]:
        raw = source_bytes[item["path"]]
        require(digest(raw) == item["sha256"] and len(raw) == item["size"], "Source bytes mismatch")
    fids = set()
    for finding in findings:
        validate_proposal("Finding", finding)
        fid = finding["finding_id"]
        require(fid not in fids and finding["source_id"] == sid and finding["build_id"] == bid,
                "Finding provenance mismatch")
        value = finding_identity_inputs.get(fid)
        require(isinstance(value, dict) and identity("finding", value) == fid
                and value.get("source_id") == sid and value.get("build_id") == bid,
                "Finding identity input mismatch")
        fids.add(fid)
    require(fids and set(finding_identity_inputs) == fids, "Finding identity coverage mismatch")
    reasons = []
    graph = None
    if snapshot is None:
        reasons.append("SEMANTIC_PRODUCER_UNAVAILABLE")
    else:
        require(isinstance(snapshot, dict), "Malformed semantic snapshot")
        require(snapshot.get("source_id") == sid and snapshot.get("build_id") == bid,
                "Semantic provenance mismatch")
        producer_reasons = snapshot.get("unavailable_reasons", [])
        require(isinstance(producer_reasons, list) and all(isinstance(r, str) and
                re.fullmatch(r"[A-Z][A-Z0-9_]+", r) for r in producer_reasons),
                "Invalid producer unavailability reasons")
        reasons.extend(producer_reasons)
        if snapshot.get("format_version") != 1:
            reasons.append("UNSUPPORTED_SEMANTIC_FORMAT")
        elif not all(k in snapshot for k in ("producer", "nodes", "edges", "anchors", "limitations")):
            reasons.append("SEMANTIC_FIELDS_MISSING")
        else:
            producer = snapshot["producer"]
            require(isinstance(producer, dict) and all(isinstance(producer.get(k), str) and producer[k]
                    for k in ("name", "version", "implementation_sha256")), "Missing producer identity")
            require(re.fullmatch(r"[0-9a-f]{64}", producer["implementation_sha256"]), "Invalid producer fingerprint")
            nodes, edges, anchors, flags = (snapshot[k] for k in ("nodes", "edges", "anchors", "limitations"))
            require(isinstance(nodes, list) and isinstance(edges, list) and isinstance(anchors, dict), "Invalid semantic collections")
            require(isinstance(flags, dict) and set(flags) == FLAGS and all(type(v) is bool for v in flags.values()), "Missing limitation flags")
            ids = set()
            for node in nodes:
                require(isinstance(node, dict) and all(k in node for k in ("id", "kind", "function", "path", "start", "length")), "Missing node fields")
                require(all(isinstance(node[k], str) and node[k] for k in ("id", "kind", "function")), "Invalid node identity")
                require(node["id"] not in ids, "Duplicate node")
                ids.add(node["id"])
                require(node["path"] in source_bytes and type(node["start"]) is int and type(node["length"]) is int
                        and 0 <= node["start"] < node["start"] + node["length"] <= len(source_bytes[node["path"]]), "Invalid node source span")
            for edge in edges:
                require(isinstance(edge, dict) and set(edge) == {"source", "target", "kind", "evidence"}, "Invalid edge fields")
                require(edge["source"] in ids and edge["target"] in ids, "Dangling edge")
                require(isinstance(edge["evidence"], str) and edge["evidence"], "Missing edge evidence")
                if edge["kind"] not in EDGE_KINDS:
                    reasons.append("UNSUPPORTED_EDGE_KIND")
            require(set(anchors) <= fids, "Unknown finding anchor")
            for fid, node_ids in anchors.items():
                require(isinstance(node_ids, list) and all(n in ids for n in node_ids), "Invalid finding anchor")
            if not ids:
                reasons.append("NODES_UNAVAILABLE")
            if any(not anchors.get(fid) for fid in fids):
                reasons.append("FINDING_ANCHOR_UNAVAILABLE")
            if any(flags.values()):
                reasons.append("INCOMPLETE_SEMANTICS")
            if not reasons:
                graph = dict(nodes=sorted(nodes, key=lambda n: n["id"]),
                             edges=sorted(edges, key=canonical),
                             anchors={k: sorted(set(v)) for k, v in sorted(anchors.items())},
                             limitations=flags, producer=producer)
    result = dict(format_version=1, capture_version=VERSION, source_id=sid, build_id=bid,
                  source_bundle=source, build_identity=build, compiler_executable_sha256=compiler_hash,
                  compiler_runtime_version=build["compiler_version"], finding_ids=sorted(fids),
                  findings_sha256=digest(canonical(sorted(findings, key=lambda f: f["finding_id"]))),
                  detector_record_sha256=digest(canonical(detector_record)),
                  semantic_snapshot_sha256=digest(canonical(snapshot)),
                  status="UNAVAILABLE" if reasons else "CAPTURED", reasons=sorted(set(reasons)),
                  review_status="UNREVIEWED", reviewer_id=None, training_eligible=False,
                  semantic_graph=graph)
    return json.loads(canonical(result))


def write_sidecar(root, run_id, **inputs):
    """Publish only into a fresh artifacts run; never alter detector records."""
    require(isinstance(run_id, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id), "Invalid run ID")
    result = capture(**inputs)
    root = Path(root).resolve()
    parent = root / "artifacts" / run_id
    require(parent.resolve().is_relative_to(root), "Artifact path escape")
    parent.mkdir(parents=True, exist_ok=False)
    payloads = {"capture.json": canonical(result), "semantic-snapshot.json": canonical(inputs["snapshot"]),
                "detectors.json": canonical(inputs["detector_record"]),
                "finding-bindings.json": canonical(dict(findings=inputs["findings"],
                    identity_inputs=inputs["finding_identity_inputs"]))}
    for name, raw in payloads.items():
        (parent/name).write_bytes(raw)
    (parent/"manifest.json").write_bytes(canonical(dict(format_version=1,
        files_sha256={k: digest(v) for k,v in payloads.items()}, status=result["status"],
        review_status="UNREVIEWED", training_eligible=False)))
    return parent, result
