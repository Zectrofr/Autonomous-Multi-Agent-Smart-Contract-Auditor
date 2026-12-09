"""Run a bounded Slither pilot with pinned local tools and hashed artifacts."""
import argparse
import json
import os
import re
import subprocess
import time
import uuid
from collections import Counter
from pathlib import Path

from auditor.build_preflight import canonical, declarations
from auditor.scan import discover_corpus, write_findings_csv
from auditor.schema import parse_slither_json
from data.corpus_inventory import fingerprint


def verified_compiler(directory):
    directory = Path(directory).resolve()
    provenance = json.loads((directory / "provenance.json").read_bytes())
    for name, expected in provenance["extracted_sha256"].items():
        path = (directory / name).resolve()
        if not path.is_relative_to(directory) or fingerprint(path.read_bytes()) != expected:
            raise ValueError(f"Compiler toolchain hash mismatch: {name}")
    executable = (directory / provenance["executable"]).resolve()
    if not executable.is_relative_to(directory) or provenance["executable"] not in provenance["extracted_sha256"]:
        raise ValueError("Compiler executable is not covered by provenance")
    return executable, provenance


def failure_status(error):
    if any(marker in error for marker in ("FileNotFoundError", "PermissionError", "WinError")):
        return "infrastructure_error"
    if any(marker in error for marker in ("InvalidCompilation", "Invalid compilation:", "Solidity compilation failed")):
        return "compilation_failure"
    return "scanner_error"


def interpret_result(doc, exit_code, diagnostics, contract, basename):
    """Do not turn malformed output or process failures into zero findings."""
    if not isinstance(doc, dict) or type(doc.get("success")) is not bool:
        return "scanner_error", "Missing or malformed Slither success envelope", []
    if doc["success"] is False:
        error = str(doc.get("error") or diagnostics)
        return failure_status(error), error, []
    if exit_code != 0:
        return "scanner_error", f"Unexpected exit {exit_code} with --fail-none", []
    results = doc.get("results")
    if not isinstance(results, dict):
        return "scanner_error", "Malformed Slither results", []
    detectors = results.get("detectors", [])
    if not isinstance(detectors, list) or any(not isinstance(d, dict) or not isinstance(d.get("check"), str)
                                               for d in detectors):
        return "scanner_error", "Malformed detector records", []
    try:
        rows = parse_slither_json(doc, contract=contract, target_basename=basename)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError) as exc:
        return "scanner_error", f"Normalization failed: {exc}", []
    if len(rows) != len(detectors):
        return "scanner_error", "Normalization lost detector records", []
    return ("success_findings" if rows else "success_zero_findings"), "Slither reported successful analysis", rows


def scan_one(directory, source, python, compiler, timeout, *, profile_args=None, expected_hash=None):
    directory.mkdir(parents=True)
    target = directory / (source.name if profile_args is None else "source.sol")
    raw = source.read_bytes()
    if expected_hash is not None and fingerprint(raw) != expected_hash:
        raise ValueError("Source differs from successful build")
    target.write_bytes(raw)
    output = directory / "slither.json"
    flags = "--evm-version petersburg --optimize-runs 200" if profile_args is None else " ".join(profile_args)
    command = [str(python), "-B", "-m", "slither", str(target) if profile_args is None else target.name,
               "--solc", str(compiler)]
    if flags:
        command.extend(["--solc-args", flags])
    command.extend(["--json", str(output), "--disable-color", "--fail-none"])
    record = {"source_path": source.name, "source_sha256": fingerprint(raw), "command": command,
              "cwd": str(directory), "timeout_seconds": timeout, "exit_code": None,
              "status": "infrastructure_error", "reason": "Not executed"}
    rows = []
    started = time.monotonic()
    try:
        if declarations(raw)[1]:
            raise ValueError("Pilot supports standalone corpus sources only; imports require a project bundle")
        # Only child-local environment overrides; never activate a venv or select
        # a global compiler. Absolute python/solc paths determine the tools.
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        with (directory / "stdout.txt").open("wb") as stdout, (directory / "stderr.txt").open("wb") as stderr:
            proc = subprocess.run(command, cwd=directory, env=env, stdout=stdout, stderr=stderr, timeout=timeout)
        record["exit_code"] = proc.returncode
        diagnostics = (directory / "stderr.txt").read_text(encoding="utf-8", errors="replace")
        try:
            doc = json.loads(output.read_bytes())
        except (OSError, ValueError) as exc:
            # crytic-compile can raise before Slither writes its JSON envelope.
            # Preserve its traceback and distinguish an actual compiler failure.
            status = failure_status(diagnostics) if proc.returncode != 0 else "scanner_error"
            record.update(status=status, reason=f"Missing/malformed scanner JSON: {exc}; see stderr.txt")
        else:
            status, reason, rows = interpret_result(doc, proc.returncode, diagnostics, source.stem, target.name)
            record.update(status=status, reason=reason)
        if target.read_bytes() != raw:
            record.update(status="infrastructure_error", reason="Source snapshot changed during scan")
            rows = []
    except subprocess.TimeoutExpired:
        record.update(status="timeout", reason=f"Scanner exceeded {timeout} seconds")
    except (OSError, ValueError) as exc:
        record.update(status="infrastructure_error", reason=str(exc))
    write_findings_csv(rows, directory / "findings.csv")
    (directory / "findings.json").write_bytes(canonical(rows))
    record.update(duration_seconds=round(time.monotonic() - started, 6), finding_rows=len(rows))
    record["artifact_hashes"] = {p.relative_to(directory).as_posix(): fingerprint(p.read_bytes())
                                  for p in sorted(directory.rglob("*")) if p.is_file()}
    return record, rows


def run_pilot(root, run_id, python, compiler_directory, timeout=120, limit=0):
    root, python = Path(root).resolve(), Path(python).resolve()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id):
        raise ValueError("Invalid run ID")
    compiler, provenance = verified_compiler(compiler_directory)
    run = root / "artifacts" / run_id
    if not run.resolve().is_relative_to(root):
        raise ValueError("Artifact directory escapes repository")
    run.mkdir(parents=True, exist_ok=False)
    destination = run / "scanner"
    destination.mkdir()
    info_code = ("import sys,json,importlib.metadata as m; print(json.dumps({'python':sys.version,"
                 "'executable':sys.executable,'slither':m.version('slither-analyzer'),"
                 "'packages':sorted([{'name':d.metadata['Name'],'version':d.version} for d in m.distributions()],"
                 "key=lambda d:d['name'].lower())}))")
    proc = subprocess.run([str(python), "-B", "-c", info_code], capture_output=True, timeout=30, check=True)
    environment = json.loads(proc.stdout)
    if environment["slither"] != "0.11.6":
        raise ValueError("Pilot requires repository-pinned Slither 0.11.6")
    version = subprocess.run([str(compiler), "--version"], capture_output=True, timeout=10, check=True)
    environment.update(compiler_version=version.stdout.decode("utf-8").strip(), compiler_path=str(compiler),
                       compiler_provenance=provenance, compiler_settings={"optimizer_enabled": False,
                           "optimizer_runs": 200, "evm_version": "petersburg", "remappings": [],
                           "compilation_interface": "crytic-compile native solc combined-json"})
    (destination / "environment.json").write_bytes(canonical(environment))
    environment_hash = fingerprint((destination / "environment.json").read_bytes())
    selected = discover_corpus(root / "auditor/corpus")
    if limit:
        selected = selected[:limit]
    records, all_rows = [], []
    legacy = root / "data/findings.csv"
    legacy_hash = fingerprint(legacy.read_bytes())
    for number, (source, _) in enumerate(selected, 1):
        verified_compiler(compiler_directory)
        relative = f"sources/{number:03d}"
        record, rows = scan_one(destination / relative, source, python, compiler, timeout)
        record.update(source_path=source.relative_to(root).as_posix(), artifact_directory=relative,
                      environment_sha256=environment_hash, first_csv_record=len(all_rows) + 1 if rows else None)
        verified_compiler(compiler_directory)
        records.append(record)
        all_rows.extend(rows)
    write_findings_csv(all_rows, destination / "findings.csv")
    manifest = {"format_version": 1, "run_id": run_id, "selected_sources": len(selected),
                "status_counts": dict(sorted(Counter(r["status"] for r in records).items())),
                "finding_rows": len(all_rows), "records": records,
                "environment_sha256": environment_hash,
                "findings_csv_sha256": fingerprint((destination / "findings.csv").read_bytes()),
                "legacy_findings_sha256": legacy_hash,
                "legacy_findings_unchanged": fingerprint(legacy.read_bytes()) == legacy_hash,
                "limitations": ["Scanner observations only; no security verdicts or training labels.",
                                "Current snapshots and compiler profile, not historical build identity.",
                                "Standalone sources only; no project import resolver or full OS sandbox.",
                                "Timeout bounds scanner process; descendant-process/resource isolation is not guaranteed."]}
    (destination / "manifest.json").write_bytes(canonical(manifest))
    return destination, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", required=True, help="scanner venv Python executable")
    parser.add_argument("--compiler-directory", required=True, help="verified toolchain with provenance.json")
    parser.add_argument("--run-id", default="slither-" + uuid.uuid4().hex[:12])
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--limit", type=int, default=0, help="0 for all; 1 for smoke scan")
    args = parser.parse_args()
    if not 1 <= args.timeout <= 600 or args.limit < 0:
        parser.error("timeout must be 1-600 seconds; limit must be nonnegative")
    try:
        path, report = run_pilot(Path(__file__).resolve().parents[1], args.run_id, args.python,
                                 args.compiler_directory, args.timeout, args.limit)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"error: {exc}\n")
    print(json.dumps({"artifact_path": str(path), "selected_sources": report["selected_sources"],
                      "status_counts": report["status_counts"], "finding_rows": report["finding_rows"]}, indent=2))


if __name__ == "__main__":
    main()
