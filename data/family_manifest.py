"""Evidence-backed lineage components and fail-closed family split validation."""
import argparse
import csv
import io
import json
from pathlib import Path
import re

from auditor.finding_records import canonical, checked, digest, identity, relative
from data.corpus_inventory import inventory


def normalized(raw):
    return raw.replace(b"\r\n", b"\n")


def components(records, links):
    """Exact duplicates and cited original/patch/variant edges form transitive components."""
    by_id = {r["source_id"]: r for r in records}
    if len(by_id) != len(records):
        raise ValueError("Duplicate source records")
    parent = {key: key for key in by_id}

    def find(key):
        if key not in parent:
            raise ValueError("Unknown source ID in lineage link")
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def union(a, b):
        a, b = find(a), find(b)
        parent[max(a,b)] = min(a,b)

    hashes = {}
    for r in records:
        h = r["normalized_sha256"]
        if h in hashes:
            union(r["source_id"], hashes[h])
        hashes[h] = r["source_id"]
        if r["lineage_status"] not in ("resolved", "unresolved"):
            raise ValueError("Unknown lineage status")
        if r["lineage_status"] == "resolved" and (not r.get("project_lineage") or not r.get("resolution_evidence")):
            raise ValueError("Resolved lineage requires project identity and evidence")
    uncertainty = {}
    for r in records:
        policy = r.get("split_policy", "exclude_unresolved")
        if policy not in ("exclude_unresolved", "keep_uncertainty_group_together"):
            raise ValueError("Unsupported uncertainty policy")
        if policy == "keep_uncertainty_group_together":
            group = r.get("uncertainty_group")
            if not isinstance(group,str) or not group.strip() or not r.get("grouping_evidence") or not r.get("grouping_reason"):
                raise ValueError("Conservative grouping requires group, evidence and reason")
            if group in uncertainty:
                union(r["source_id"],uncertainty[group])
            uncertainty[group] = r["source_id"]
    for link in links:
        if link["kind"] not in ("original", "patch", "variant", "potential_relative") or not link.get("evidence"):
            raise ValueError("Lineage link requires supported relation and evidence")
        union(link["left"], link["right"])
    projects = {}
    for r in records:
        project = r.get("project_lineage")
        if project:
            if project in projects:
                union(r["source_id"], projects[project])
            projects[project] = r["source_id"]
    groups = {}
    for sid in by_id:
        groups.setdefault(find(sid), []).append(sid)
    result = {}
    for members in groups.values():
        assertions = {by_id[s].get("project_lineage") for s in members} - {None}
        if len(assertions) > 1:
            raise ValueError("Contradictory project lineage assignments in linked component")
        cid = "sha256:lineage-component:v1:" + digest(canonical(sorted(members)))
        for sid in members:
            result[sid] = cid
    return result


def validate_assignments(manifest, assignments):
    records = {r["source_id"]: r for r in manifest["records"]}
    groups = components(manifest["records"], manifest["links"])
    if any(r["component_id"] != groups[sid] for sid,r in records.items()):
        raise ValueError("Recorded components disagree with lineage evidence")
    seen, splits = set(), {}
    for row in assignments:
        sid, split = row["source_id"], row["split"]
        if sid not in records:
            raise ValueError("Unknown source ID in assignments")
        if sid in seen:
            raise ValueError("Duplicate source assignment")
        seen.add(sid)
        if split not in ("train", "validation", "test", "excluded"):
            raise ValueError("Unsupported split")
        if split != "excluded":
            if records[sid]["lineage_status"] != "resolved" and records[sid].get("split_policy") != "keep_uncertainty_group_together":
                raise ValueError("Unresolved lineage cannot enter eligible ML split")
            group = groups[sid]
            if group in splits and splits[group] != split:
                raise ValueError("Cross-split family or duplicate leakage")
            splits[group] = split
    if seen != records.keys():
        raise ValueError("Missing source assignments")
    return {"source_count": len(records), "eligible_count": sum(r["split"] != "excluded" for r in assignments),
            "excluded_count": sum(r["split"] == "excluded" for r in assignments)}


def build(root, package, provenance, run_id):
    root, package, provenance = Path(root).resolve(), Path(package).resolve(), Path(provenance).resolve()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id):
        raise ValueError("Invalid run ID")
    target = root / "artifacts" / run_id / "data"
    if not target.resolve().is_relative_to(root) or target.parent.exists():
        raise ValueError("A fresh repository run directory is required")
    pm_raw = (package / "manifest.json").read_bytes()
    pm = json.loads(pm_raw)
    source_bytes = checked(package, "sources.json", pm["files_sha256"]["sources.json"])
    sources = json.loads(source_bytes)
    source_map = {}
    for sid, value in sources.items():
        if identity("source", value) != sid or len(value["files"]) != 1:
            raise ValueError("Invalid or unsupported retained source identity")
        item = value["files"][0]
        if item["path"] in source_map:
            raise ValueError("Duplicate retained source path")
        source_map[item["path"]] = (sid,item)
    prov_raw = (provenance / "provenance.json").read_bytes()
    prov = json.loads(prov_raw)
    evidence = {"provenance.json": prov_raw, "input-manifest.json": pm_raw, "sources.json": source_bytes}
    upstream = {}
    for row in prov["files"]:
        repo, revision = prov["repositories"][row["repository"]]
        expected_url = f"https://raw.githubusercontent.com/DependableSystemsLab/{repo}/{revision}/{row['upstream_path']}"
        if not re.fullmatch(r"[0-9a-f]{40}", revision) or row["revision"] != revision or row["url"] != expected_url:
            raise ValueError("Unpinned or contradictory upstream provenance")
        raw = checked(provenance, row["file"], row["sha256"])
        ref = "evidence/" + relative(row["file"])
        evidence[ref] = raw
        key = (row["repository"],row["upstream_path"])
        if key in upstream:
            raise ValueError("Duplicate upstream evidence entry")
        upstream[key] = (raw,ref,row)
    corpus = root / "auditor/corpus"
    snapshots = {}
    def read(path):
        if path not in snapshots:
            snapshots[path] = path.read_bytes()
        return snapshots[path]
    inv = inventory(corpus, read_bytes=read)
    records = []
    for row in inv["records"]:
        path = "auditor/corpus/" + row["path"]
        sid,item = source_map[path]
        raw = read(corpus / row["path"])
        if item["sha256"] != digest(raw) or item["size"] != len(raw):
            raise ValueError("Current corpus differs from retained source ID")
        ann_raw = read((corpus / row["path"]).with_suffix(".labels.json"))
        ann = json.loads(ann_raw)
        origin = row["dataset_origin"]
        if not origin or not origin.startswith("SolidiFI-benchmark "):
            raise ValueError("Missing dataset provenance")
        upstream_path = origin.split(" ",1)[1]
        up,ref,up_meta = upstream["benchmark",upstream_path]
        match = "exact_bytes" if raw == up else "normalized_newlines" if normalized(raw) == normalized(up) else "mismatch"
        # Replace only the basename: directory is buggy_contracts.
        log_path = upstream_path.rsplit("/",1)[0] + "/" + Path(upstream_path).name.replace("buggy_","BugLog_").replace(".sol",".csv")
        log,log_ref,_ = upstream["benchmark",log_path]
        spans = [{"loc": int(x["loc"]), "length": int(x["length"])} for x in csv.DictReader(io.StringIO(log.decode("utf-8"))) if x.get("loc","").strip().isdigit()]
        spans_match = spans == ann["injections"]
        original_matches = []
        if match != "mismatch" and spans_match:
            removed = set(ann["bug_lines"])
            stripped = b"".join(line for n,line in enumerate(normalized(raw).splitlines(keepends=True),1) if n not in removed)
            for (repo,name),(candidate,original_ref,metadata) in upstream.items():
                if repo == "tool" and name.startswith("contracts/") and name.endswith(".sol") and normalized(candidate) == stripped:
                    original_matches.append({"path": name, "revision": metadata["revision"], "sha256": digest(candidate),
                                             "evidence": [ref,log_ref,original_ref], "method": "exact_after_logged_line_removal_and_newline_normalization"})
        source_ref = "local/" + Path(row["path"]).name
        annotation_ref = source_ref + ".annotations.json"
        evidence[source_ref], evidence[annotation_ref] = raw,ann_raw
        records.append({"source_id": sid, "path": path, "raw_sha256": digest(raw),
                        "normalized_sha256": digest(normalized(raw)), "source_ref": source_ref,
                        "annotation_ref": annotation_ref, "dataset_origin": origin,
                        "upstream_revision": up_meta["revision"], "upstream_match": match,
                        "upstream_evidence": ref, "injection_log_evidence": log_ref, "injection_spans_match": spans_match,
                        "license_evidence": upstream["benchmark","LICENSE"][1], "original_matches": original_matches,
                        "lineage_status": "unresolved", "project_lineage": None,
                        "reason": "Original content link found, but broader project/clone independence unestablished" if original_matches else "No exact original reconstruction; project/clone lineage unestablished"})
    if len(records) != len(source_map):
        raise ValueError("Retained source IDs do not exactly cover current corpus")
    links = []
    for i,left in enumerate(records):
        for right in records[i+1:]:
            common = {m["sha256"] for m in left["original_matches"]} & {m["sha256"] for m in right["original_matches"]}
            if common:
                links.append({"left": left["source_id"], "right": right["source_id"], "kind": "original",
                              "evidence": sorted({ref for r in (left,right) for m in r["original_matches"] for ref in m["evidence"]})})
    groups = components(records,links)
    for r in records:
        r["component_id"] = groups[r["source_id"]]
    result = {"format_version": 1, "normalization": "CRLF-to-LF only; all other bytes retained", "records": records,
              "links": links, "source_count": len(records), "component_count": len(set(groups.values())),
              "resolved_family_count": 0, "unresolved_source_count": len(records), "split_status": "blocked_unresolved_lineage",
              "input_package_manifest_sha256": digest(pm_raw), "repositories": prov["repositories"],
              "historical_ingestion_revision": None, "files_sha256": {n:digest(b) for n,b in evidence.items()}}
    assignments = [{"source_id": r["source_id"], "split": "excluded"} for r in records]
    validate_assignments(result, assignments)
    target.mkdir(parents=True,exist_ok=False)
    for name,raw in evidence.items():
        p = target/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    (target/"families.json").write_bytes(canonical(result))
    (target/"excluded-assignments.json").write_bytes(canonical(assignments))
    return target,result


def verify(directory, assignment_file):
    directory = Path(directory)
    manifest = json.loads((directory/"families.json").read_bytes())
    if manifest["format_version"] != 1:
        raise ValueError("Unsupported family format")
    files = {n:checked(directory,n,h) for n,h in manifest["files_sha256"].items()}
    retained = json.loads(files["sources.json"])
    for r in manifest["records"]:
        raw = files[r["source_ref"]]
        value = {"files":[{"path":relative(r["path"]),"sha256":digest(raw),"size":len(raw)}]}
        if digest(raw)!=r["raw_sha256"] or digest(normalized(raw))!=r["normalized_sha256"] or identity("source",value)!=r["source_id"]:
            raise ValueError("Source hashes/identity mismatch")
        if retained.get(r["source_id"]) != value:
            raise ValueError("Unknown or changed retained source identity")
        for match in r["original_matches"]:
            if any(ref not in files for ref in match["evidence"]):
                raise ValueError("Missing original-match evidence")
        for ref in r.get("resolution_evidence",[]):
            if ref not in files: raise ValueError("Missing resolution evidence")
        for ref in r.get("grouping_evidence",[]):
            if ref not in files: raise ValueError("Missing conservative grouping evidence")
    for link in manifest["links"]:
        if any(ref not in files for ref in link["evidence"]): raise ValueError("Missing lineage link evidence")
    if set(retained) != {r["source_id"] for r in manifest["records"]}:
        raise ValueError("Missing retained source records")
    return validate_assignments(manifest,json.loads(Path(assignment_file).read_bytes()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    make = sub.add_parser("build")
    make.add_argument("--package",type=Path,required=True)
    make.add_argument("--provenance",type=Path,required=True)
    make.add_argument("--run-id",required=True)
    check = sub.add_parser("validate")
    check.add_argument("--directory",type=Path,required=True)
    check.add_argument("--assignments",type=Path,required=True)
    args = parser.parse_args()
    try:
        if args.action == "build":
            path,m = build(Path(__file__).resolve().parents[1],args.package,args.provenance,args.run_id)
            print(json.dumps({"artifact_path":str(path),**{k:v for k,v in m.items() if k.endswith("count")}},indent=2))
        else:
            print(json.dumps(verify(args.directory,args.assignments),indent=2))
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        parser.exit(1,f"error: invalid lineage evidence or assignments: {exc}\n")


if __name__ == "__main__":
    main()
