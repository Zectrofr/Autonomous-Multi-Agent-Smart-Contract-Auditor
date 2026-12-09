"""Scan the validated SmartBugs selection with each unit's successful build profile."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess

from auditor.scanner_pilot import scan_one
from auditor.smartbugs_build import PILOT, OUTPUT, build_binding, save, sha
from auditor.verify_smartbugs_build import read, require, verify

AUDIT = Path("artifacts/m2-smartbugs-id-check/build_preflight/identity-validation.json")
PYTHON = Path("artifacts/toolchains/slither-0.11.6-py310/venv/Scripts/python.exe")


def select_profile(unit, profiles, raw):
    attempt = unit["attempts"][-1]
    require(attempt["status"] == "compiled", "No successful terminal build")
    profile = profiles[attempt["profile"]]
    binding = build_binding(profile, raw)
    require(all(attempt[k] == val for k, val in binding.items()), "Build identity mismatch")
    args = profile["args"]
    require(args[:2] == ["--combined-json", OUTPUT] and args[2:] in ([], ["--evm-version", "byzantium"]),
            "Unsupported build settings")
    exe = Path(profile["path"]).resolve()
    require(sha(exe.read_bytes()) == profile["binary_sha256"], "Compiler checksum mismatch")
    return attempt, profile, exe, args[2:]


def classify(status, diagnostic):
    if status in ("scanner_error", "compilation_failure") and any(s in diagnostic.lower() for s in (
            "invalid option to --combined-json", "unrecognised option", "unsupported solc version",
            "unsupported compiler version")):
        return "unsupported_compiler_output"
    return status


def run(run_id, timeout):
    require(re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", run_id) and 1 <= timeout <= 600, "Invalid run arguments")
    audited = read(AUDIT)
    require(verify() == audited, "Retained build audit differs from current evidence")
    python = PYTHON.resolve()
    env = json.loads(subprocess.check_output([python, "-B", "-c",
        "import importlib.metadata as m,json,sys;print(json.dumps([sys.version,m.version('slither-analyzer'),m.version('crytic-compile')]))"],
        timeout=15))
    require(env[1] == "0.11.6", "Unexpected Slither version")
    root = Path("artifacts", run_id).resolve()
    root.mkdir(exist_ok=False)
    dest = root / "scanner"
    dest.mkdir()
    profiles = audited["profiles"]
    units = audited["records"]

    def batch(group, selected):
        def scan(pair):
            i, unit = pair
            source = PILOT/"selected-corpus"/unit["path"]
            attempt, profile, exe, flags = select_profile(unit, profiles, source.read_bytes())
            directory = dest/group/f"{i:03}"
            record, _ = scan_one(directory, source, python, exe, timeout, profile_args=flags,
                                 expected_hash=attempt["inputs"]["source_sha256"])
            diag = (directory/"stderr.txt").read_text(errors="replace") if (directory/"stderr.txt").exists() else ""
            record["status"] = classify(record["status"], diag + record["reason"])
            try:
                detectors = read(directory/"slither.json").get("results", {}).get("detectors", [])
                count = len(detectors) if isinstance(detectors, list) else None
            except (OSError, ValueError, AttributeError):
                count = None
            record.update(unit_id=unit["unit_id"], build_id=attempt["build_id"], build_evidence=attempt["evidence"],
                          source_path=unit["path"], profile=attempt["profile"], raw_detectors=count,
                          artifact_directory=directory.relative_to(dest).as_posix(), settings=attempt["inputs"])
            require(sha(exe.read_bytes()) == profile["binary_sha256"], "Compiler changed during scan")
            save(directory/"record.json", record)
            return record
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(scan, enumerate(selected, 1)))

    representatives = {}
    for u in units:
        representatives.setdefault(u["attempts"][-1]["profile"], u)
    smoke = batch("smoke", list(representatives.values()))
    save(dest/"smoke.json", smoke)
    full = batch("sources", units)
    require([r["unit_id"] for r in full] == [u["unit_id"] for u in units], "Selection mismatch")
    counts = dict(Counter(r["status"] for r in full))
    manifest = dict(python=env[0], slither=env[1], crytic_compile=env[2], audit_sha256=sha(AUDIT.read_bytes()),
                    profiles=profiles, counts=counts, records=full, smoke_file="smoke.json",
                    raw_detectors=sum(r["raw_detectors"] or 0 for r in full),
                    normalized=sum(r["finding_rows"] for r in full))
    save(dest/"manifest.json", manifest)
    print(counts, manifest["raw_detectors"], manifest["normalized"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--timeout", type=int, default=90)
    opts = parser.parse_args()
    run(opts.run_id, opts.timeout)
