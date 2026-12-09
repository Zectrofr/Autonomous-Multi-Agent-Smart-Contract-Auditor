"""Export the audited SmartBugs scanner observations and index both retained datasets."""
import argparse
import csv
import io
import json
from pathlib import Path, PureWindowsPath
import re

from auditor.finding_records import (OUTPUTS, append_observations, canonical, checked, check_csv,
                                    digest, export, identity, relative)
from auditor.schema import FIELDNAMES, parse_slither_json
from auditor.smartbugs_scanner import AUDIT, select_profile
from auditor.verify_smartbugs_build import require, verify
from data.smartbugs_pilot import REVISION
from schemas.proposal_validation import validate_proposal
from triage.baselines import load_package

PILOT = Path("artifacts/m2-curated-slither-01/scanner")
SOLIDIFI = Path("artifacts/m2-ids-20261204/finding_records")


def scanner_build(sid, record, attempt, profile, trace, crytic):
    cmd = record["command"]
    compiler = cmd[6]
    cwd = record["cwd"]
    flags = profile["args"][2:]
    expected = [cmd[0], "-B", "-m", "slither", "source.sol", "--solc", compiler]
    if flags:
        expected += ["--solc-args", " ".join(flags)]
    expected += ["--json", str(PureWindowsPath(cwd)/"slither.json"), "--disable-color", "--fail-none"]
    require(cmd == expected and PureWindowsPath(compiler).parts[-len(Path(profile["path"]).parts):] ==
            Path(profile["path"]).parts, "Unexpected scanner invocation")
    prefix = f"'{compiler} source.sol --combined-json "
    lines = [s[len(prefix):] for s in trace.splitlines() if s.startswith(prefix)]
    require(len(lines) == 1, "Missing or ambiguous compiler invocation")
    outputs = lines[0].split(" ", 1)[0].removesuffix("'")
    require(outputs in (OUTPUTS, OUTPUTS.split(",hashes")[0]), "Unsupported scanner extraction fields")
    tail = (" ".join(flags) + " ") if flags else ""
    require(lines[0] in [outputs+" "+tail+f"--allow-paths .,{cwd}' running",
                          (outputs+" "+tail).rstrip()+"' running"], "Compiler trace settings mismatch")
    return dict(source_id=sid, compiler_version=profile["runtime_version"],
                compiler_sha256=profile["binary_sha256"], distribution_version=profile["index_long_version"],
                distribution_archive_sha256=profile["published_sha256"], successful_build_id=attempt["build_id"],
                settings=attempt["inputs"], combined_json=outputs.split(","), crytic_compile_version=crytic,
                libraries=[], imports=[])


def adapt(pilot, audit_path):
    pilot = Path(pilot)
    manifest_bytes = (pilot/"manifest.json").read_bytes()
    m = json.loads(manifest_bytes)
    audit_raw = Path(audit_path).read_bytes()
    audit = json.loads(audit_raw)
    require(digest(audit_raw) == m["audit_sha256"] and audit == verify(probe_runtime=False),
            "Build audit differs from retained inputs")
    require(m["profiles"] == audit["profiles"] and m["slither"] == "0.11.6" and m["crytic_compile"] == "0.4.2",
            "Scanner environment differs")
    units = audit["records"]
    require([r["unit_id"] for r in m["records"]] == [u["unit_id"] for u in units], "Selection differs")
    sources, builds, findings, mappings = {}, {}, {}, []
    evidence = {"pilot-manifest.json": manifest_bytes, "identity-validation.json": audit_raw,
                "dataset.json": canonical(dict(dataset="SmartBugs Curated", revision=REVISION))}
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDNAMES)
    writer.writeheader()
    for r,u in zip(m["records"], units):
        folder = pilot/relative(r["artifact_directory"])
        files = {k:checked(folder,k,h) for k,h in r["artifact_hashes"].items()}
        raw = files["source.sol"]
        path = relative(u["path"])
        a,p,_,_ = select_profile(u, audit["profiles"], raw)
        require(r["source_path"] == path and r["source_sha256"] == digest(raw) and
                (r["profile"],r["build_id"],r["settings"],r["build_evidence"]) ==
                (a["profile"],a["build_id"],a["inputs"],a["evidence"]), "Source/build join mismatch")
        sv = {"files":[dict(path=path,sha256=digest(raw),size=len(raw))]}
        sid = identity("source",sv)
        sources[sid] = sv
        bv = scanner_build(sid,r,a,p,files["stdout.txt"].decode(),m["crytic_compile"])
        bid = identity("build",bv)
        builds[bid] = bv
        doc = json.loads(files["slither.json"])
        require(doc["success"] is True and r["exit_code"] == 0, "Unsuccessful scan")
        detectors = doc["results"].get("detectors",[])
        rows = parse_slither_json(doc,Path(path).stem,"source.sol")
        require(rows == json.loads(files["findings.json"]) and
                len(rows) == len(detectors) == r["raw_detectors"] == r["finding_rows"] and
                r["status"] == ("success_findings" if rows else "success_zero_findings"), "Observation mismatch")
        check_csv(files["findings.csv"],rows)
        writer.writerows(rows)
        h = digest(files["slither.json"])
        evidence[f"evidence/{h}.json"] = files["slither.json"]
        for name in ("stdout.txt","stderr.txt"):
            evidence[f"evidence/{digest(files[name])}.txt"] = files[name]
        evidence[f"sources/{digest(raw)}.sol"] = raw
        append_observations(detectors,rows,path,"source.sol",str(PureWindowsPath(r["cwd"])/"source.sol"),
                            sid,bid,m["slither"],h,findings,mappings)
    require(len(mappings) == m["raw_detectors"] == m["normalized"], "Total mismatch")
    for f in findings.values():
        validate_proposal("Finding",f)
    evidence["findings.csv"] = stream.getvalue().encode()
    return sources, builds, findings, mappings, evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--pilot",type=Path,default=PILOT)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    dest,_ = export(root,args.pilot,AUDIT,args.run_id,adapter=adapt)
    packages, ids = [], set()
    for name,path,cohort in [("SolidiFI",SOLIDIFI,"development_only"),("SmartBugs Curated",dest,"selected_pilot")]:
        pool,h,manifest = load_package(path)
        info = json.loads(manifest)
        packages.append(dict(dataset=name,cohort=cohort,path=path.resolve().relative_to(root).as_posix(),
                             provenance=dict(revision=REVISION if name=="SmartBugs Curated" else None,
                                             scanner_manifest_sha256=info["files_sha256"]["pilot-manifest.json"]),
                             manifest_sha256=h,**{k:v for k,v in info.items() if k.endswith("_count")}))
        ids.update(pool)
    index = dict(format_version=1, packages=packages, observation_count=sum(p["observation_count"] for p in packages),
                 unique_finding_count=len(ids))
    (dest.parent/"combined-index.json").write_bytes(canonical(index))
    print(json.dumps(index, indent=2))


if __name__ == "__main__":
    main()
