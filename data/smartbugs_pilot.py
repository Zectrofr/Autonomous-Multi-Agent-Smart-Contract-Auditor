"""Acquire, inventory and select a pinned SmartBugs Curated development pilot."""
import argparse
import csv
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import urllib.request

from auditor.build_preflight import declarations, parse_constraints, compatible
from auditor.finding_records import canonical, checked, digest, identity, relative
from auditor.scanner_pilot import verified_compiler

REPOSITORY = "smartbugs/smartbugs-curated"
REVISION = "230e649123477eff332742a59a1c7cc6dc286cab"
API_TREE = f"https://api.github.com/repos/{REPOSITORY}/git/trees/{REVISION}?recursive=1"
RAW_BASE = f"https://raw.githubusercontent.com/smartbugs/smartbugs-curated/{REVISION}/"
MAX_FILES, MAX_FILE_BYTES, MAX_TOTAL_BYTES = 300, 2_000_000, 8_000_000


def git_blob_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def acquire(root, run_id):
    root = Path(root).resolve()
    target = root / "artifacts" / run_id / "data"
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id)
            or not target.resolve().is_relative_to(root) or target.parent.exists()):
        raise ValueError("A fresh repository artifact run is required")
    request = urllib.request.Request(API_TREE, headers={"User-Agent": "AMASCA-bounded-pilot"})
    tree_doc = json.loads(urllib.request.urlopen(request, timeout=30).read(MAX_TOTAL_BYTES + 1))
    if tree_doc.get("truncated") or tree_doc.get("sha") != REVISION:
        raise ValueError("Pinned SmartBugs tree is truncated or revision mismatch")
    blobs = sorted((x for x in tree_doc["tree"] if x["type"] == "blob"), key=lambda x: x["path"])
    if len(blobs) > MAX_FILES or sum(x.get("size", MAX_FILE_BYTES + 1) for x in blobs) > MAX_TOTAL_BYTES:
        raise ValueError("Pinned dataset exceeds acquisition bounds")
    target.mkdir(parents=True, exist_ok=False)
    files, total = [], 0
    for node in blobs:
        path = relative(node["path"])
        if node.get("size", MAX_FILE_BYTES + 1) > MAX_FILE_BYTES:
            raise ValueError(f"Source file exceeds per-file bound: {path}")
        url = RAW_BASE + path
        req = urllib.request.Request(url, headers={"User-Agent": "AMASCA-bounded-pilot"})
        raw = urllib.request.urlopen(req, timeout=30).read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES or len(raw) != node["size"] or git_blob_sha(raw) != node["sha"]:
            raise ValueError(f"Upstream size or Git blob mismatch: {path}")
        total += len(raw)
        if total > MAX_TOTAL_BYTES:
            raise ValueError("Acquisition exceeded total byte bound")
        local = target / "repository" / path
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(raw)
        files.append({"path": path, "url": url, "revision": REVISION, "git_blob_sha1": node["sha"],
                      "size": len(raw), "sha256": digest(raw)})
    manifest = {"format_version": 1, "repository": REPOSITORY, "revision": REVISION,
                "tree_url": API_TREE, "source_base_url": RAW_BASE, "file_count": len(files),
                "total_bytes": total, "files": files}
    (target / "provenance.json").write_bytes(canonical(manifest))
    return target, manifest


def verify_snapshot(directory):
    directory = Path(directory).resolve()
    manifest = json.loads((directory / "provenance.json").read_bytes())
    if (manifest.get("format_version", 1) != 1 or manifest.get("repository") != REPOSITORY
            or manifest.get("revision") != REVISION or not re.fullmatch(r"[0-9a-f]{40}", REVISION)):
        raise ValueError("Unsupported or unpinned SmartBugs snapshot")
    if len(manifest["files"]) > MAX_FILES or sum(r.get("size",MAX_FILE_BYTES+1) for r in manifest["files"]) > MAX_TOTAL_BYTES:
        raise ValueError("Snapshot exceeds acquisition bounds")
    entries, total = {}, 0
    for row in manifest["files"]:
        path = relative(row["path"])
        if path in entries or row["revision"] != REVISION or row["url"] != RAW_BASE + path:
            raise ValueError("Duplicate or unpinned snapshot entry")
        raw = checked(directory / "repository", path, row["sha256"])
        if len(raw) != row["size"] or git_blob_sha(raw) != row.get("git_blob_sha1",row.get("git_blob_sha")):
            raise ValueError(f"Snapshot Git object mismatch: {path}")
        entries[path] = raw
        total += len(raw)
    if len(entries) != manifest.get("file_count",len(entries)) or total != manifest.get("total_bytes",total):
        raise ValueError("Snapshot counts do not reconcile")
    manifest.setdefault("format_version",1)
    manifest.setdefault("file_count",len(entries))
    manifest.setdefault("total_bytes",total)
    manifest.setdefault("tree_url",API_TREE)
    return manifest, entries


def origin_key(value, path):
    """Use GitHub repository evidence only; source filenames never define a project."""
    if isinstance(value, str):
        m = re.match(r"https?://(?:www\.)?github\.com/([^/]+/[^/#]+)", value, re.I)
        if m:
            return "github:" + m.group(1).lower()
        m = re.match(r"https?://(?:www\.)?etherscan\.io/(?:address|token)/(0x[0-9a-f]{40})", value, re.I)
        if m:
            return "etherscan-contract:" + m.group(1).lower()
    return None


def annotation_index(entries):
    doc = json.loads(entries["vulnerabilities.json"])
    if not isinstance(doc, list):
        raise ValueError("vulnerabilities.json must be a list")
    result = {}
    for index, row in enumerate(doc):
        path = relative(row["path"])
        if path in result:
            raise ValueError("Duplicate annotation path")
        if not isinstance(row.get("vulnerabilities"), list):
            raise ValueError(f"Invalid annotation list: {path}")
        result[path] = {"index": index, "record": row}
    return result


def resolve_dependencies(entry, sources):
    """Return transitive local import paths and unresolved references."""
    seen, missing, visiting = set(), set(), set()

    def walk(path):
        if path in visiting:
            return
        if path in seen:
            return
        visiting.add(path)
        try:
            _, imports = declarations(sources[path])
        except (UnicodeDecodeError, ValueError):
            missing.add("unsupported-encoding:" + path)
            visiting.remove(path)
            return
        for imported in imports:
            if not isinstance(imported, str):
                missing.add("unparsed-import:" + path)
                continue
            candidates = [(PurePosixPath(path).parent / imported).as_posix(), imported]
            resolved = next((x for x in candidates if x in sources), None)
            if resolved is None:
                missing.add(imported)
            else:
                walk(resolved)
        visiting.remove(path)
        seen.add(path)
    walk(entry)
    return sorted(seen), sorted(missing)


def source_inventory(snapshot, entries, solc_directory):
    ann = annotation_index(entries)
    versions = list(csv.DictReader(entries["versions.csv"].decode("utf-8").splitlines()))
    version_rows = {}
    for row in versions:
        path = relative(row["file"])
        if path in version_rows:
            raise ValueError("Duplicate versions.csv entry")
        version_rows[path] = row
    sources = {p: b for p, b in entries.items() if p.startswith("dataset/") and p.endswith(".sol")}
    if set(ann) != set(sources) or set(version_rows) != set(sources):
        raise ValueError("Annotation, compiler metadata and Solidity source inventory differ")
    compiler, compiler_provenance = verified_compiler(solc_directory)
    installed = compiler_provenance["long_version"]
    records, bundles = [], {}
    for path, raw in sorted(sources.items()):
        meta = ann[path]
        annotation = meta["record"]
        pragmas, imports = declarations(raw)
        try:
            constraints = parse_constraints(pragmas)
            constraints_status = "parsed"
            compatible_now = compatible(installed.split("+",1)[0], constraints)
        except ValueError as exc:
            constraints, constraints_status, compatible_now = [], str(exc), False
        deps, missing = resolve_dependencies(path, sources)
        ids = {"files": [{"path": f"smartbugs-curated@{REVISION}/{dep}", "sha256": digest(sources[dep]),
                           "size": len(sources[dep])} for dep in deps]}
        source_id = identity("source", {"files": [{"path": f"smartbugs-curated@{REVISION}/{path}",
                                                     "sha256": digest(raw), "size": len(raw)}]})
        unit_id = "sha256:pilot-build-unit:v1:" + digest(canonical({"entry": source_id,
                                                                     "dependencies": sorted(ids["files"])}))
        annotations = [{"source": "SmartBugs Curated vulnerabilities.json", "path": "vulnerabilities.json",
                       "json_pointer": f"/{meta['index']}/vulnerabilities/{i}", "sha256": digest(entries["vulnerabilities.json"]),
                       "category": v.get("category"), "lines": v.get("lines", [])}
                      for i,v in enumerate(annotation["vulnerabilities"])]
        source_text=raw.decode("utf-8",errors="strict")
        inline_lines=re.search(r"@vulnerable_at_lines:\s*([^\r\n*]+)",source_text)
        inline_tags=re.findall(r"<yes>\s*<report>\s*([A-Z0-9_]+)",source_text)
        original_origin = annotation.get("source")
        license_match = re.search(rb"SPDX-License-Identifier:\s*([^\s*]+)", raw[:4000])
        licenses = [{"path": f"repository/{path}", "spdx": license_match.group(1).decode() if license_match else None,
                     "status": "identified_in_source" if license_match else "original_license_unresolved",
                     "dataset_license_scope": "README states contract sources retain original licenses; root Apache-2.0 applies to other repository files"}]
        if "@source:" in raw.decode("utf-8", errors="replace"):
            comment_origins = re.findall(r"@source:\s*(\S+)", raw.decode("utf-8", errors="replace"))
            if comment_origins:
                original_origin = comment_origins[0]
        project = origin_key(original_origin, path)
        unit = {"unit_id": unit_id, "source_id": source_id, "dataset": "SmartBugs Curated", "revision": REVISION,
                "entrypoint": path, "entry_sha256": digest(raw), "entry_size": len(raw),
                "source_ref": "upstream/"+path,"annotation_metadata_ref":"upstream/vulnerabilities.json",
                "source_paths": deps, "source_hashes": {dep: digest(sources[dep]) for dep in deps},
                "annotation_references": annotations, "original_taxonomy": sorted({x["category"] for x in annotations if x["category"]}),
                "inline_annotation_metadata":{"vulnerable_at_lines":inline_lines.group(1).strip() if inline_lines else None,
                                               "report_tags":sorted(set(inline_tags))},
                "source_origin": original_origin, "project_origin_key": project,
                "project_lineage_status": "origin_url_grouped" if project else "unresolved",
                "lineage_reason":"Grouped only by an explicit shared GitHub repository or Etherscan source URL; broader clone lineage is unknown" if project else "No explicit upstream project identity in metadata; filename and taxonomy are not used as project evidence",
                "compiler_constraints_raw": pragmas, "compiler_constraints_parsed": constraints,
                "versions_csv": version_rows[path], "pragma_metadata_agreement":version_rows[path].get("original pragma version")==" ".join(pragmas),
                "import_dependencies": imports,
                "resolved_dependencies": deps, "missing_dependencies": missing,
                "license_status": licenses[0]["status"], "license_evidence": "repository/LICENSE and repository/README.md",
                "license_records": licenses,
                "current_compiler": installed,
                "readiness": "missing_dependencies" if missing else
                             "unsupported_constraints" if constraints_status != "parsed" else
                             "inspected_compatible_not_compiled" if compatible_now else "incompatible_with_verified_compiler",
                "actual_compilation": "not_attempted"}
        bundles[unit_id] = ids
        records.append(unit)
    return records, bundles, compiler_provenance


def source_groups(records):
    parent = {r["unit_id"]: r["unit_id"] for r in records}
    bypath = {r["entrypoint"]: r for r in records}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]];x=parent[x]
        return x
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b: parent[max(a,b)]=min(a,b)
    exact, normed, origins = {}, {}, {}
    links=[]
    for r in records:
        raw_sha=r["entry_sha256"]
        if raw_sha in exact:
            other=exact[raw_sha];union(r["unit_id"],other["unit_id"])
            links.append({"left":other["unit_id"],"right":r["unit_id"],"kind":"exact_duplicate","evidence":[r["entrypoint"],other["entrypoint"]]})
        exact[raw_sha]=r
        nsha=r["normalized_sha256"]
        if nsha in normed and normed[nsha]["entry_sha256"]!=raw_sha:
            other=normed[nsha];union(r["unit_id"],other["unit_id"])
            links.append({"left":other["unit_id"],"right":r["unit_id"],"kind":"newline_normalized_duplicate","evidence":[r["entrypoint"],other["entrypoint"]]})
        normed[nsha]=r
        key=r.get("project_origin_key")
        if key:
            if key in origins:
                union(r["unit_id"],origins[key]["unit_id"])
                links.append({"left":origins[key]["unit_id"],"right":r["unit_id"],"kind":"shared_upstream_project_origin","project_origin_key":key,
                              "evidence":[r["entrypoint"],origins[key]["entrypoint"]]})
            origins[key]=r
    groups={}
    for uid in parent:groups.setdefault(find(uid),[]).append(uid)
    ids={uid:("sha256:curated-family-candidate:v1:"+digest(canonical(sorted(members)))
              if len(members)>1 or next(r for r in records if r["unit_id"]==uid).get("project_origin_key") else None)
         for members in groups.values() for uid in members}
    return ids,links


def select_pilot(records, count, seed):
    if type(count) is not int or count < 0 or type(seed) is not int:
        raise ValueError("Selection count must be nonnegative and seed an integer")
    remaining={r["unit_id"]:r for r in records}
    selected=[];categories=set();pragmas=set();category_counts=Counter()
    while remaining and len(selected)<count:
        def score(r):
            cats=set(r["original_taxonomy"]); ps=set(r["compiler_constraints_raw"])
            new=len(cats-categories)+len(ps-pragmas)
            # Deterministic hash tie-break; seed affects only equal-coverage candidates.
            tie=digest(f"{seed}\0{r['unit_id']}".encode("utf-8"))
            balance=sum(1/(1+category_counts[c]) for c in cats)
            return (-new,-balance,tie,r["entrypoint"])
        chosen=min(remaining.values(),key=score)
        selected.append(chosen);remaining.pop(chosen["unit_id"])
        categories.update(chosen["original_taxonomy"]);pragmas.update(chosen["compiler_constraints_raw"])
        category_counts.update(chosen["original_taxonomy"])
    return selected,{"covered_categories":sorted(categories),"covered_pragmas":sorted(pragmas),
                     "category_counts":dict(sorted(category_counts.items()))}


def cross_dataset_duplicates(records):
    """Group exact and newline-normalized source copies without erasing records."""
    by_normalized = {}
    for row in records:
        by_normalized.setdefault(row["normalized_sha256"], []).append(row)
    groups = []
    for members in by_normalized.values():
        if len(members) < 2:
            continue
        groups.append({"unit_ids": sorted(x["unit_id"] for x in members),
                       "datasets": sorted({x["dataset"] for x in members}),
                       "kind": "exact_duplicate" if len({x["entry_sha256"] for x in members}) == 1
                               else "newline_normalized_duplicate"})
    return sorted(groups, key=lambda x: (x["unit_ids"], x["kind"]))


def build_pilot(root, snapshot, solc_directory, run_id, smartbugs_count=75, seed=20261209):
    root,snapshot=Path(root).resolve(),Path(snapshot).resolve()
    target=root/"artifacts"/run_id/"data"
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}",run_id)
            or not target.resolve().is_relative_to(root) or target.parent.exists()):
        raise ValueError("A fresh repository artifact run is required")
    if not snapshot.is_relative_to(root):raise ValueError("Snapshot must be within the repository")
    upstream,entries=verify_snapshot(snapshot)
    sb_records,sb_bundles,compiler_provenance=source_inventory(upstream,entries,solc_directory)
    raw_sources={p:b for p,b in entries.items() if p.startswith("dataset/") and p.endswith(".sol")}
    normalized_hashes={}
    for r in sb_records:
        raw=raw_sources[r["entrypoint"]]
        r["normalized_sha256"]=digest(raw.replace(b"\r\n",b"\n"))
    group_ids,links=source_groups(sb_records)
    for r in sb_records:r["family_candidate_id"]=group_ids[r["unit_id"]]

    # Keep the already-inspected SolidiFI development cohort intact and excluded
    # from held-out ML evaluation; no labels are derived from its scanner records.
    old=Path("artifacts/m2-map-final-20261209/data/families.json")
    old_manifest=json.loads((root/old).read_bytes())
    old_evidence=json.loads((root/"artifacts/m2-ids-20261204/finding_records/sources.json").read_bytes())
    dev=[]
    for r in old_manifest["records"]:
        source_id=r["source_id"]
        entry=old_evidence[source_id]["files"][0]
        raw=(root/r["path"]).read_bytes()
        if digest(raw)!=entry["sha256"] or len(raw)!=entry["size"]:raise ValueError("SolidiFI source hash changed")
        dev.append({"unit_id":"sha256:dev-cohort-unit:v1:"+digest(source_id.encode()),"source_id":source_id,
                    "dataset":"SolidiFI-benchmark", "dataset_revision":old_manifest["repositories"]["benchmark"][1],
                    "source_path":r["path"],"source_sha256":digest(raw),"normalized_sha256":digest(raw.replace(b"\r\n",b"\n")),
                    "source_ref":"development/"+Path(r["path"]).name,"annotation_ref":"development/"+Path(r["path"]).name+".annotations.json",
                    "original_candidates":[x["path"] for x in r["original_matches"]],"cohort":"solidiFI-25-development",
                    "split_policy":"development_only_exclude_from_held_out_ml","project_lineage":"unresolved_cohort_grouped",
                    "build_status":"compiled_in_retained_scanner_pilot","actual_compilation":"previously_compiled"})
    # Detect duplicate copies across both datasets before selection. Preserve all
    # records in the inventory, but do not spend a selected slot on a duplicate
    # SmartBugs copy (including one matching the development cohort).
    cross_dup = cross_dataset_duplicates(dev + sb_records)
    dup_unit_ids={u for g in cross_dup for u in g["unit_ids"]}
    selection_pool = [r for r in sb_records if r["unit_id"] not in dup_unit_ids]
    selected,coverage=select_pilot(selection_pool,smartbugs_count,seed)
    selected_records=[]
    selected_paths=set()
    for r in selected:
        selected_paths.add(r["entrypoint"])
        selected_records.append({**r,"selection_reason":"deterministic taxonomy/compiler-pragma coverage, then seeded hash tie-break"})
    project_origins=Counter(r["project_origin_key"] for r in sb_records if r["project_origin_key"])
    license_counts=Counter(r["license_status"] for r in sb_records)
    readiness=Counter(r["readiness"] for r in sb_records)
    all_pilot=dev+selected_records
    report={"format_version":1,"pilot_id":run_id,"unit_definition":"one annotated Solidity entry file plus its transitive in-snapshot import closure; this is a build-input unit, not a distinct project or vulnerability",
            "datasets":{"SmartBugs Curated":{"repository":REPOSITORY,"revision":REVISION,"acquisition_manifest":snapshot.relative_to(root).as_posix(),
                                                   "downloaded_files":upstream["file_count"],"downloaded_bytes":upstream["total_bytes"],
                                                   "solidity_source_files":len(sb_records),"source_build_units":len(sb_records),
                                                   "distinct_explicit_origin_keys":len(project_origins),
                                                   "sources_without_explicit_origin":len(sb_records)-sum(project_origins.values()),
                                                   "distinct_project_count":None,
                                                   "selected_build_units":len(selected_records),"taxonomy_counts":dict(sorted(Counter(c for r in selected_records for c in r["original_taxonomy"]).items())),
                                                   "all_taxonomy_counts":dict(sorted(Counter(c for r in sb_records for c in r["original_taxonomy"]).items())),
                                                   "license_status_counts":dict(sorted(license_counts.items())),"readiness_counts":dict(sorted(readiness.items()))},
                       "SolidiFI development cohort":{"source_files":len(dev),"build_units":len(dev),"held_out_ml_eligible":0,
                                                        "group_policy":"keep all 25 together as development/integration cohort"}},
            "total_inventory_build_units":len(dev)+len(sb_records),"selected_total_build_units":len(dev)+len(selected_records),
            "project_count_claimed":None,"reason_project_count":"Per-file source origins do not establish independent upstream projects for all records.",
            "selection":{"algorithm":"greedy new taxonomy and raw pragma coverage; category-balance preference; SHA-256(seed\0unit_id) tie-break",
                         "seed":seed,"requested_smartbugs_units":smartbugs_count,"selected_smartbugs_units":len(selected_records),
                          "eligible_smartbugs_units_after_duplicate_exclusion":len(selection_pool),
                          "duplicate_unit_ids_excluded_from_smartbugs_selection":sorted(dup_unit_ids.intersection(r["unit_id"] for r in sb_records)),
                         "selected_build_unit_ids":[r["unit_id"] for r in selected_records],**coverage},
            "currently_verified_compiler":{"long_version":compiler_provenance["long_version"],"executable_sha256":compiler_provenance["extracted_sha256"][compiler_provenance["executable"]],
                                            "coverage":"pragma/import inspection only; no new compilation was run"},
            "duplicate_groups":cross_dup,"duplicate_group_count":len(cross_dup),"duplicate_membership_count":len(dup_unit_ids),
            "annotation_semantics":"Upstream benchmark tags only; not execution verdicts or reviewed labels. No positive/negative labels are emitted.",
            "license_limitation":"SmartBugs Curated README says contract source files retain their original licenses. No SPDX identifiers were found in the 143 files; source-level license status is unresolved. Root Apache-2.0 license applies to other repository materials only.",
            "files":{}}
    target.mkdir(parents=True,exist_ok=False)
    for path,raw in entries.items():
        dest=target/"upstream"/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
        report["files"][f"upstream/{path}"]=digest(raw)
    report["files"]["upstream/provenance.json"]=digest((snapshot/"provenance.json").read_bytes())
    (target/"upstream/provenance.json").write_bytes((snapshot/"provenance.json").read_bytes())
    for r in all_pilot:
        if r["dataset"]=="SolidiFI-benchmark":
            p=root/r["source_path"];raw=p.read_bytes();ann=p.with_suffix(".labels.json").read_bytes()
            rel=f"development/{p.name}"; (target/"development").mkdir(parents=True,exist_ok=True)
            (target/rel).write_bytes(raw);(target/f"{rel}.annotations.json").write_bytes(ann)
            report["files"][rel]=digest(raw);report["files"][f"{rel}.annotations.json"]=digest(ann)
    # Materialize the selected SmartBugs entry files as a preflight-ready corpus.
    # This is only a source snapshot; build_preflight decides compatibility and
    # compilation outcomes when explicitly invoked later.
    for r in selected_records:
        source_path = r["entrypoint"]
        raw = raw_sources[source_path]
        relative_path = f"selected-corpus/{source_path}"
        selected_file = target / relative_path
        selected_file.parent.mkdir(parents=True, exist_ok=True)
        selected_file.write_bytes(raw)
        report["files"][relative_path] = digest(raw)
    (target/"sources.json").write_bytes(canonical(sb_records))
    (target/"development-cohort.json").write_bytes(canonical(dev))
    (target/"selected-build-units.json").write_bytes(canonical(selected_records))
    (target/"duplicate-links.json").write_bytes(canonical(links+cross_dup))
    report["files"].update({name:digest((target/name).read_bytes()) for name in
                            ("sources.json","development-cohort.json","selected-build-units.json","duplicate-links.json")})
    report["pilot_manifest_sha256"]=digest(canonical(report))
    (target/"pilot-manifest.json").write_bytes(canonical(report))
    return target,report


def validate_pilot(directory):
    directory=Path(directory).resolve();m=json.loads((directory/"pilot-manifest.json").read_bytes())
    if digest(canonical({k:v for k,v in m.items() if k!="pilot_manifest_sha256"}))!=m["pilot_manifest_sha256"]:
        raise ValueError("Pilot manifest fingerprint mismatch")
    for name,sha in m["files"].items():checked(directory,name,sha)
    units=json.loads((directory/"selected-build-units.json").read_bytes())
    sources=json.loads((directory/"sources.json").read_bytes())
    if len(sources)!=m["datasets"]["SmartBugs Curated"]["source_build_units"] or len(units)!=m["selection"]["selected_smartbugs_units"]:
        raise ValueError("Source/build-unit counts do not reconcile")
    selected={r["unit_id"] for r in units}
    if len(selected)!=len(units):raise ValueError("Duplicate selected build unit")
    if len(units)+m["datasets"]["SolidiFI development cohort"]["build_units"]!=m["selected_total_build_units"]:
        raise ValueError("Combined build-unit total mismatch")
    return m


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    a=sub.add_parser("acquire");a.add_argument("--run-id",required=True)
    p=sub.add_parser("plan");p.add_argument("--snapshot",type=Path,required=True);p.add_argument("--solc-directory",type=Path,required=True)
    p.add_argument("--run-id",required=True);p.add_argument("--smartbugs-count",type=int,default=75);p.add_argument("--seed",type=int,default=20261209)
    v=sub.add_parser("validate");v.add_argument("--directory",type=Path,required=True)
    args=parser.parse_args()
    try:
        root=Path(__file__).resolve().parents[1]
        if args.command=="acquire":
            path,m=acquire(root,args.run_id);print(json.dumps({"artifact_path":str(path),"files":m["file_count"],"bytes":m["total_bytes"]}))
        elif args.command=="plan":
            path,m=build_pilot(root,args.snapshot,args.solc_directory,args.run_id,args.smartbugs_count,args.seed)
            print(json.dumps({"artifact_path":str(path),"source_files":m["datasets"]["SmartBugs Curated"]["solidity_source_files"],
                              "selected_smartbugs_build_units":m["selection"]["selected_smartbugs_units"],
                              "selected_total_build_units":m["selected_total_build_units"],"duplicate_groups":m["duplicate_group_count"]},indent=2))
        else:
            m=validate_pilot(args.directory);print(json.dumps({"status":"valid","total_inventory_build_units":m["total_inventory_build_units"],
                                                                 "selected_total_build_units":m["selected_total_build_units"]},indent=2))
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:parser.exit(1,f"error: SmartBugs pilot failed: {exc}\n")


if __name__=="__main__":main()
