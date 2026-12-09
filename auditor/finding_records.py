"""Export stable, evidence-bound Finding proposals from a retained scanner pilot."""
import argparse
import csv
import hashlib
import io
import json
import re
import tempfile
import uuid
from pathlib import Path, PurePosixPath

from auditor.build_preflight import declarations
from auditor.scanner_pilot import verified_compiler
from auditor.schema import FIELDNAMES, parse_slither_json, _pick_anchor, _element_lines
from schemas.proposal_validation import validate_proposal

POLICY = "amasca-observation-identity-v1"
OUTPUTS = "abi,ast,bin,bin-runtime,srcmap,srcmap-runtime,userdoc,devdoc,hashes,compact-format"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(kind, value):
    return f"sha256:{kind}:v1:" + digest(canonical({"policy": POLICY, "kind": kind, "value": value}))


def relative(value):
    if (not isinstance(value, str) or not value or "\\" in value or ":" in value
            or value.startswith("/") or any(p in ("", ".", "..") for p in value.split("/"))):
        raise ValueError(f"Unsafe relative path: {value!r}")
    return value


def checked(base, name, expected):
    path = (base / relative(name)).resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError("Evidence path escapes bundle")
    raw = path.read_bytes()
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected) or digest(raw) != expected:
        raise ValueError(f"Evidence hash mismatch: {name}")
    return raw


def check_csv(raw, rows):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    if reader.fieldnames != FIELDNAMES or list(reader) != [{k: str(v) for k, v in row.items()} for row in rows]:
        raise ValueError("CSV reconciliation failed")


def build_inputs(env, record, trace, provenance):
    """Only the pilot's evidenced native-solc profile is supported, not inferred defaults."""
    if env["compiler_provenance"] != provenance:
        raise ValueError("Verified compiler provenance differs from scanner evidence")
    version = provenance["long_version"]
    if "Version: " + version + ".Windows.msvc" not in env["compiler_version"]:
        raise ValueError("Compiler version evidence mismatch")
    settings = env["compiler_settings"]
    required = {"optimizer_enabled", "optimizer_runs", "evm_version", "remappings", "compilation_interface"}
    if (set(settings) != required or type(settings["optimizer_enabled"]) is not bool
            or type(settings["optimizer_runs"]) is not int or settings["optimizer_runs"] < 0
            or not re.fullmatch(r"[a-zA-Z0-9]+", settings["evm_version"])
            or settings["remappings"] != []
            or settings["compilation_interface"] != "crytic-compile native solc combined-json"):
        raise ValueError("Unsupported or incomplete compiler settings evidence")
    args = f'--evm-version {settings["evm_version"]} --optimize-runs {settings["optimizer_runs"]}'
    if settings["optimizer_enabled"]:
        args += " --optimize"
    cmd = record["command"]
    expected = [env["executable"], "-B", "-m", "slither", cmd[4], "--solc", env["compiler_path"],
                "--solc-args", args, "--json", cmd[10], "--disable-color", "--fail-none"]
    if cmd != expected:
        raise ValueError("Scanner invocation does not establish supported compiler settings")
    norm = lambda s: s.replace("\\", "/")
    basename = PurePosixPath(record["source_path"]).name
    if norm(cmd[4]) != norm(record["cwd"]) + "/" + basename:
        raise ValueError("Scanner target differs from recorded source snapshot")
    invocation = f"'{env['compiler_path']} {cmd[4]} --combined-json {OUTPUTS} {args} --allow-paths .,{record['cwd']}' running"
    if invocation not in trace.splitlines():
        raise ValueError("Missing actual compiler invocation evidence for recorded settings")
    packages = {p["name"].lower(): p["version"] for p in env["packages"]}
    if packages["slither-analyzer"] != env["slither"] or env["slither"] != "0.11.6":
        raise ValueError("Scanner version evidence mismatch")
    return {"compiler_version": version, "compiler_files_sha256": provenance["extracted_sha256"],
            "settings": settings, "combined_json": OUTPUTS.split(","), "libraries": [],
            "imports": [], "crytic_compile_version": packages["crytic-compile"]}


def observation(raw, source_path, target, basename=None):
    """Canonical semantic observation; raw Slither IDs/presentation are provenance only."""
    for key in ("check", "impact", "confidence", "description", "id"):
        if not isinstance(raw.get(key), str) or not raw[key]:
            raise ValueError(f"Missing scanner observation evidence: {key}")
    if not isinstance(raw.get("elements"), list):
        raise ValueError("Missing scanner elements")
    basename = basename or PurePosixPath(source_path).name

    def visit(value):
        if isinstance(value, dict):
            if "filename_absolute" in value:
                if (value.get("filename_relative") != basename
                        or value["filename_absolute"].replace("\\", "/") != target.replace("\\", "/")
                        or value.get("is_dependency") is not False):
                    raise ValueError("Unsupported source mapping outside standalone bundle")
                value = {k: v for k, v in value.items()
                         if k not in ("filename_absolute", "filename_relative", "filename_short")}
                value = dict(value, path=source_path)
            return {k: visit(v) for k, v in value.items()}
        if isinstance(value, list):
            return [visit(v) for v in value]
        if isinstance(value, str):
            value = value.replace(target, source_path).replace(target.replace("\\", "/"), source_path)
            if re.search(r"(?<![A-Za-z])[A-Za-z]:[\\/]", value):
                raise ValueError("Unrecognized machine path in observation")
        return value
    return visit({k: v for k, v in raw.items() if k not in ("id", "markdown", "first_markdown_element")})


def append_observations(detectors, rows, path, basename, target, sid, bid, version, raw_hash, findings, mappings):
    for index, (raw, row) in enumerate(zip(detectors, rows)):
        semantic = observation(raw, path, target, basename)
        value = {"source_id": sid, "build_id": bid, "scanner": "slither",
                 "scanner_version": version, "observation": semantic}
        fid = identity("finding", value)
        ref = f"evidence/{raw_hash}.json#/results/detectors/{index}"
        scanner = {"name": "slither", "version": version, "rule_id": raw["check"], "raw_record_ref": ref}
        anchor = _pick_anchor(raw["elements"], basename)
        lines = _element_lines(anchor) if anchor else []
        finding = {"schema_version": "0.1.0-proposal", "finding_id": fid, "source_id": sid,
                   "build_id": bid, "category": row["swc_id"] or "slither:" + raw["check"],
                   "location": {"path": path, "function": row["function"] or None,
                                "start_line": min(lines) if lines else None,
                                "end_line": max(lines) if lines else None}, "scanner": [scanner]}
        if fid in findings:
            findings[fid]["scanner"].append(scanner)
        else:
            findings[fid] = finding
        mappings.append({"csv_record": len(mappings) + 1, "finding_id": fid, "raw_slither_id": raw["id"],
                         "raw_record_ref": ref, "normalized": row, "identity_input": value,
                         "location_status": "available" if lines else "unavailable"})


def adapt(pilot, compiler_directory):
    """Read once and validate saved evidence. Does not invoke a compiler or scanner."""
    pilot = Path(pilot).resolve()
    _, provenance = verified_compiler(compiler_directory)
    manifest_bytes = (pilot / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest["format_version"] != 1:
        raise ValueError("Unsupported pilot format")
    env_bytes = checked(pilot, "environment.json", manifest["environment_sha256"])
    env = json.loads(env_bytes)
    csv_bytes = checked(pilot, "findings.csv", manifest["findings_csv_sha256"])
    sources, builds, findings, mappings, evidence, all_rows = {}, {}, {}, [], {}, []
    seen = set()
    for record in manifest["records"]:
        path = relative(record["source_path"])
        if path in seen:
            raise ValueError("Duplicate selected source")
        seen.add(path)
        if record["status"] not in ("success_findings", "success_zero_findings") or record["exit_code"] != 0:
            raise ValueError(f"Source lacks successful scan evidence: {path}")
        if record["environment_sha256"] != digest(env_bytes):
            raise ValueError("Source environment mismatch")
        folder = pilot / relative(record["artifact_directory"])
        files = {name: checked(folder, name, sha) for name, sha in record["artifact_hashes"].items()}
        source_bytes = files[PurePosixPath(path).name]
        if digest(source_bytes) != record["source_sha256"] or declarations(source_bytes)[1]:
            raise ValueError("Source hash mismatch or unsupported imports")
        source_value = {"files": [{"path": path, "sha256": digest(source_bytes), "size": len(source_bytes)}]}
        sid = identity("source", source_value)
        sources[sid] = source_value
        build_value = dict(build_inputs(env, record, files["stdout.txt"].decode("utf-8"), provenance), source_id=sid)
        bid = identity("build", build_value)
        builds[bid] = build_value
        doc = json.loads(files["slither.json"])
        if doc["success"] is not True:
            raise ValueError("Raw scanner envelope is not successful")
        detectors = doc["results"]["detectors"]
        rows = parse_slither_json(doc, PurePosixPath(path).stem, PurePosixPath(path).name)
        if (rows != json.loads(files["findings.json"]) or len(rows) != len(detectors)
                or len(rows) != record["finding_rows"]
                or record["first_csv_record"] != (len(all_rows) + 1 if rows else None)):
            raise ValueError("Per-source observation reconciliation failed")
        check_csv(files["findings.csv"], rows)
        raw_hash = digest(files["slither.json"])
        evidence[f"evidence/{raw_hash}.json"] = files["slither.json"]
        for name in ("stdout.txt", "stderr.txt"):
            if name in files:
                evidence[f"evidence/{digest(files[name])}.txt"] = files[name]
        evidence[f"sources/{digest(source_bytes)}.sol"] = source_bytes
        append_observations(detectors, rows, path, PurePosixPath(path).name, record["command"][4],
                            sid, bid, env["slither"], raw_hash, findings, mappings)
        all_rows.extend(rows)
    check_csv(csv_bytes, all_rows)
    if len(seen) != manifest["selected_sources"] or len(mappings) != manifest["finding_rows"]:
        raise ValueError("Pilot counts do not reconcile")
    for finding in findings.values():
        validate_proposal("Finding", finding)
    evidence["pilot-manifest.json"] = manifest_bytes
    evidence["environment.json"] = env_bytes
    evidence["findings.csv"] = csv_bytes
    return sources, builds, findings, mappings, evidence


def export(root, pilot, compiler_directory, run_id, *, adapter=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id):
        raise ValueError("Invalid run ID")
    root = Path(root).resolve()
    destination = root / "artifacts" / run_id / "finding_records"
    if not destination.resolve().is_relative_to(root) or destination.parent.exists():
        raise ValueError("Destination must be a fresh repository artifacts run")
    try:
        sources, builds, findings, mappings, evidence = (adapter or adapt)(pilot, compiler_directory)
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError(f"Missing or malformed identity evidence: {exc}") from exc
    destination.parent.mkdir(parents=True, exist_ok=False)
    # Keep staging short enough for native Windows MAX_PATH. Same volume permits
    # atomic directory publication; the final path is checked by actual writes.
    with tempfile.TemporaryDirectory(prefix=".id-", dir=root / "artifacts") as temporary:
        stage = Path(temporary) / "out"
        stage.mkdir()
        evidence.update({"sources.json": canonical(sources), "builds.json": canonical(builds),
                         "findings.jsonl": b"".join(canonical(findings[k]) + b"\n" for k in sorted(findings)),
                         "observations.jsonl": b"".join(canonical(row) + b"\n" for row in mappings)})
        report = {"format_version": 1, "identity_policy": POLICY, "hash_algorithm": "SHA-256",
                  "finding_schema_version": "0.1.0-proposal", "source_count": len(sources),
                  "build_count": len(builds), "observation_count": len(mappings), "unique_finding_count": len(findings),
                  "files_sha256": {k: digest(v) for k, v in sorted(evidence.items())},
                  "limitations": ["Scanner observations, not root-cause vulnerabilities, execution verdicts or training labels.",
                                  "Current standalone source snapshots only; not historical build identities.",
                                  "Recorded hashes bind evidence but are not signed attestations."]}
        for name, raw in evidence.items():
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            if digest(target.read_bytes()) != report["files_sha256"][name]:
                raise ValueError("Export integrity failure")
        (stage / "manifest.json").write_bytes(canonical(report))
        stage.rename(destination)
    return destination, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--compiler-directory", type=Path, required=True)
    parser.add_argument("--run-id", default="finding-records-" + uuid.uuid4().hex[:12])
    args = parser.parse_args()
    try:
        path, report = export(Path(__file__).resolve().parents[1], args.pilot, args.compiler_directory, args.run_id)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")
    print(json.dumps({"artifact_path": str(path), **{k: v for k, v in report.items() if k.endswith("count")}}, indent=2))


if __name__ == "__main__":
    main()
