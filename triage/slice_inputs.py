"""Prepare unreviewed slice-input evidence without scanning, compiling or labeling.

Detector source anchors are not program-dependence edges. This version audits
the retained detector-only packages and explicitly reports unavailable slices.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import tempfile

from auditor.finding_records import canonical, checked, digest, identity, relative
from eval.comparison import FEATURES, NODE_FEATURES
from triage.combined_baselines import load_combined

VERSION = "slice-input-preparation-v1"


def prepare_record(finding, source, build, source_bytes, observations):
    """Pure preparation; missing semantic context never becomes a zero vector."""
    if identity("source", source) != finding["source_id"] or identity("build", build) != finding["build_id"]:
        raise ValueError("Source/build identity mismatch")
    if build["source_id"] != finding["source_id"]:
        raise ValueError("Build/source join mismatch")
    compiler_hash = build.get("compiler_sha256") or build.get("compiler_files_sha256", {}).get("bin/solc.exe")
    if not isinstance(compiler_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", compiler_hash):
        raise ValueError("Missing compiler executable fingerprint")
    if not build.get("compiler_version") or not isinstance(build.get("settings"), dict):
        raise ValueError("Missing actual compiler identity/settings")
    reasons = ["DEPENDENCE_GRAPH_NOT_RETAINED"]
    location = finding["location"]
    files = {item["path"]: item for item in source["files"]}
    target = files.get(location["path"])
    raw = source_bytes.get(location["path"])
    if target is None or raw is None:
        reasons.append("SOURCE_UNAVAILABLE")
    else:
        if digest(raw) != target["sha256"] or len(raw) != target["size"]:
            raise ValueError("Source bytes do not match identity")
        start, end = location["start_line"], location["end_line"]
        if start is None or end is None:
            reasons.append("LOCATION_UNAVAILABLE")
        elif not (1 <= start <= end <= len(raw.splitlines())):
            reasons.append("LOCATION_OUT_OF_RANGE")
    if not location.get("function"):
        reasons.append("FUNCTION_UNAVAILABLE")
    else:
        reasons.append("FUNCTION_DEPENDENCIES_UNRESOLVED")
    if build.get("imports") or build.get("libraries"):
        reasons.append("DEPENDENCY_RESOLUTION_UNSUPPORTED")
    record = dict(format_version=1, finding_id=finding["finding_id"], source_id=finding["source_id"],
                  build_id=finding["build_id"], source_bundle=source, build_identity=build,
                  compiler_executable_sha256=compiler_hash, compiler_runtime_version=build["compiler_version"],
                  location=location, observations=observations, review_status="UNREVIEWED",
                  reviewer_id=None, features=None, graph=None, status="UNAVAILABLE",
                  reasons=sorted(set(reasons)), feature_unavailable_reason="STATIC_SEMANTIC_FEATURES_NOT_RETAINED",
                  graph_unavailable_reason="DEPENDENCE_GRAPH_NOT_RETAINED")
    validate_record(record)
    return record


def validate_record(record):
    """Versioned preparation contract; deliberately not a reviewed feature record."""
    if record["format_version"] != 1 or record["review_status"] != "UNREVIEWED" or record["reviewer_id"] is not None:
        raise ValueError("Preparation cannot establish review approval")
    if record["features"] is not None or record["graph"] is not None or record["status"] != "UNAVAILABLE":
        raise ValueError("Detector-only preparation cannot invent semantic features or slices")
    if not record["reasons"] or not record["observations"]:
        raise ValueError("Missing unavailability/provenance evidence")
    for kind, key in (("source", "source_bundle"), ("build", "build_identity")):
        if identity(kind, record[key]) != record[kind + "_id"]:
            raise ValueError("Preparation identity mismatch")


def run(root, index_path, run_id):
    root = Path(root).resolve()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id):
        raise ValueError("Invalid run ID")
    destination = root / "artifacts" / run_id / "slice_inputs"
    if destination.parent.exists():
        raise ValueError("Fresh run required")
    pool, index_raw = load_combined(root, index_path)
    index = json.loads(index_raw)
    records = {}
    packages = {}
    for item in index["packages"]:
        base = root / relative(item["path"])
        raw = checked(root, item["path"] + "/manifest.json", item["manifest_sha256"])
        manifest = json.loads(raw)
        sources = json.loads(checked(base, "sources.json", manifest["files_sha256"]["sources.json"]))
        builds = json.loads(checked(base, "builds.json", manifest["files_sha256"]["builds.json"]))
        packages[item["path"]] = dict(manifest=manifest, sources=sources, builds=builds, base=base)
    for fid in sorted(pool):
        entry = pool[fid]
        finding = entry["finding"]
        package = packages[entry["observations"][0]["input_package"]]
        source, build = package["sources"][finding["source_id"]], package["builds"][finding["build_id"]]
        source_bytes = {}
        for item in source["files"]:
            name = "sources/" + item["sha256"] + ".sol"
            source_bytes[item["path"]] = checked(package["base"], name, package["manifest"]["files_sha256"][name])
        records[fid] = prepare_record(finding, source, build, source_bytes, entry["observations"])
    rows = list(records.values())
    feature_document = dict(format_version=1, stage="pre_execution", review_status="UNREVIEWED", reviewer_id=None,
                            feature_names=FEATURES, node_feature_names=NODE_FEATURES,
                            evidence_refs=["input-index.json"], records=rows)
    files = {"input-index.json": index_raw, "features-unreviewed.json": canonical(feature_document)}
    report = dict(format_version=1, preparation_version=VERSION, hash_algorithm="SHA-256",
                  implementation_sha256=digest(Path(__file__).read_bytes()), input_index_sha256=digest(index_raw),
                  input_packages=index["packages"], finding_count=len(rows),
                  observation_count=sum(len(r["observations"]) for r in rows),
                  graph_available_count=0, feature_available_count=0, unavailable_count=len(rows),
                  review_status="UNREVIEWED", training_eligible=False,
                  reason_counts=dict(sorted(Counter(reason for r in rows for reason in r["reasons"]).items())),
                  files_sha256={name: digest(raw) for name, raw in files.items()})
    if report["observation_count"] != index["observation_count"]:
        raise ValueError("Observation reconciliation failure")
    destination.parent.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".preparation-") as tmp:
        stage = Path(tmp)/"out"
        stage.mkdir()
        for name, raw in files.items():
            (stage/name).write_bytes(raw)
            checked(stage, name, report["files_sha256"][name])
        (stage/"manifest.json").write_bytes(canonical(report))
        stage.rename(destination)
    return destination, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    path, report = run(Path(__file__).resolve().parents[1], args.index, args.run_id)
    print(json.dumps(dict(path=str(path), **report), indent=2))


if __name__ == "__main__":
    main()
