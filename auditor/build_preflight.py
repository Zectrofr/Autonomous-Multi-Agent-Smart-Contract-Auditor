"""Offline corpus build preparation; never runs scanners or contract code."""
import argparse
import json
import posixpath
import re
import shutil
import subprocess
import sys
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from auditor.scan import _constraint_satisfied, _parse_version, rank_solc_versions
from data.corpus_inventory import fingerprint, inventory

TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*.*?\*/', re.S)
BOUND = re.compile(r'(>=|<=|>|<|\^|~|=)?\s*(\d+)\.(\d+)\.(\d+)')
SETTINGS = {"optimizer": {"enabled": False, "runs": 200}, "evmVersion": "petersburg",
            "remappings": [], "libraries": {}, "outputSelection": {
                "*": {"": ["ast"], "*": ["abi", "evm.bytecode.object", "evm.bytecode.sourceMap",
                                            "evm.deployedBytecode.object", "evm.deployedBytecode.sourceMap"]}}}


def declarations(raw):
    text = raw.decode("utf-8")  # No replacement or newline normalization.
    clean = TOKEN.sub(lambda m: " " * len(m[0]) if m[0].startswith(("//", "/*")) else m[0], text)
    masked = TOKEN.sub(lambda m: " " * len(m[0]), clean)
    pragmas = re.findall(r'\bpragma\s+solidity\s+([^;]+);', masked)
    imports = []
    for match in re.finditer(r'\bimport\b([^;]*);', masked):
        statement = clean[match.start():match.end()]
        paths = re.findall(r'["\']([^"\']+)["\']', statement)
        imports.append(paths[0] if len(paths) == 1 else None)
    return [p.strip() for p in pragmas], imports


def parse_constraints(pragmas):
    if not pragmas:
        raise ValueError("No supported Solidity pragma; no default compiler is assumed")
    result = []
    for pragma in pragmas:
        branches = []
        for branch in pragma.split("||"):
            if BOUND.sub("", branch).strip() or not BOUND.search(branch):
                raise ValueError(f"Unsupported compiler constraint: {pragma}")
            branches.append([(m[1] or "=", tuple(map(int, m.groups()[1:]))) for m in BOUND.finditer(branch)])
        result.append(branches)
    return result


def compatible(version, constraints):
    version = _parse_version(version)
    def matches(op, bound):
        # The scanner helper handles ordinary ranges; tighten its ^0.0.x case.
        if op == "^" and bound[:2] == (0, 0):
            return version == bound
        return _constraint_satisfied(version, op, bound)
    return version is not None and all(any(all(matches(op, bound) for op, bound in branch)
                                          for branch in pragma) for pragma in constraints)


def probe(name, path):
    record = {"name": name, "path": str(path) if path else None, "status": "missing",
              "version_output": None, "exit_code": None}
    if path is None:
        record["reason"] = "Not found in PATH or supported local tool directories"
        return record
    try:
        proc = subprocess.run([str(path), "--version"], capture_output=True, timeout=10)
        record.update(exit_code=proc.returncode, version_output=(proc.stdout + proc.stderr).decode("utf-8", "replace").strip(),
                      status="available" if proc.returncode == 0 else "probe_failed")
    except subprocess.TimeoutExpired:
        record.update(status="timeout", reason="Version probe exceeded 10 seconds")
    except OSError as exc:
        record.update(status="unavailable", reason=str(exc))
    return record


def discover_tools(root, explicit=()):
    home = Path.home()
    directories = [root / ".venv/Scripts", root / ".venv/bin", Path(sys.executable).parent / "Scripts",
                   home / ".local/bin", home / ".foundry/bin"]
    def locate(name):
        found = shutil.which(name)
        if found:
            return Path(found).resolve()
        for directory in directories:
            for suffix in (".exe", ""):
                path = directory / (name + suffix)
                if path.is_file():
                    return path.resolve()
        return None
    tools = [probe("python", Path(sys.executable))]
    for name in ("solc", "solc-select", "slither", "myth", "forge"):
        # Do not invoke a generic solc/solc-select shim: it can consult mutable
        # global selection or download a compiler. Only pinned binaries compile.
        path = locate(name)
        if name in ("solc", "solc-select") and path:
            tools.append({"name": name, "path": str(path), "status": "unprobed_shim",
                          "reason": "Supply a native compiler via --solc; global selection is not used"})
        else:
            tools.append(probe(name, path))
    candidates = list(map(Path, explicit))
    path_solc = locate("solc")
    if path_solc:
        binary = path_solc.read_bytes()
        # Python console launchers embed their module name. A native solc on
        # PATH is eligible, but solc-select launchers must use cached binaries.
        if binary.startswith((b"MZ", b"\x7fELF")) and b"solc_select" not in binary:
            candidates.append(path_solc)
    searched = []
    for directory, pattern in ((home / ".solc-select/artifacts", "solc-*/solc-*"),
                               (home / ".solcx", "solc-v*"), (home / ".svm", "*/solc-*")):
        searched.append(str(directory))
        candidates.extend(sorted(directory.glob(pattern)))
    compilers = []
    for path in sorted({p.resolve() for p in candidates}, key=str):
        record = probe("solc-native", path)
        match = re.search(r'Version:\s*(\d+\.\d+\.\d+)(?:\+[^\s]+)?', record.get("version_output") or "")
        if record["status"] == "available" and match:
            record.update(version=match[1], sha256=fingerprint(path.read_bytes()))
            compilers.append(record)
        elif record["status"] == "available":
            record.update(status="unsupported", reason="Not a recognized native solc version response")
        tools.append(record)
    return {"tools": tools, "compilers": compilers,
            "searched_directories": [str(p) for p in directories] + searched}


def source_metadata(name, raw, names, libraries=None, add_library=None):
    """libraries / add_library (optional): pinned library resolution, see run_preflight."""
    record = {"path": name, "sha256": fingerprint(raw), "declared_constraints": [],
              "imports": [], "reasons": [], "attempts": []}
    imports = []
    try:
        pragmas, imports = declarations(raw)
        record["declared_constraints"] = pragmas
        parse_constraints(pragmas)
    except (ValueError, UnicodeError) as exc:
        record["reasons"].append(str(exc))
    release = None
    if libraries and any(i and not i.startswith(("./", "../")) for i in imports):
        release = libraries["choose"](record["declared_constraints"][0] if record["declared_constraints"] else None,
                                      [i for i in imports if i])
        record["library_release"] = release
        if release:
            record["remappings"] = libraries["remappings"](release)
    for imported in imports:
        dependency = {"declared_path": imported, "resolved_path": None, "status": "unsupported"}
        if imported and imported.startswith(("./", "../")) and "\\" not in imported and ":" not in imported:
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), imported))
            if resolved != ".." and not resolved.startswith("../"):
                dependency.update(resolved_path=resolved, status="available" if resolved in names else "missing")
        elif imported and release and add_library:
            key = add_library(release, imported)
            if key:
                dependency.update(resolved_path=key, status="available")
        if dependency["status"] != "available":
            record["reasons"].append(f"Import {imported!r}: {dependency['status']} (only in-corpus relative .sol imports supported)")
        record["imports"].append(dependency)
    return record


def compile_attempt(compiler, source_names, snapshots, directory, settings, timeout):
    directory.mkdir(parents=True)
    # library files are keyed "<release>::<import path>"; the compiler sees the import path as the unit name
    payload = {"language": "Solidity", "sources": {name.split("::", 1)[-1]: {"content": snapshots[name].decode("utf-8")}
                                                  for name in sorted(source_names)}, "settings": settings}
    input_bytes = canonical(payload)
    (directory / "input.json").write_bytes(input_bytes)
    result = {"compiler": compiler, "settings": settings, "input_sha256": fingerprint(input_bytes),
              "status": "compiler_failed", "exit_code": None, "diagnostics": [], "timeout_seconds": timeout}
    started = time.monotonic()
    try:
        if fingerprint(Path(compiler["path"]).read_bytes()) != compiler["sha256"]:
            raise ValueError("Compiler binary changed since discovery")
        # Direct binary + fresh cwd: no solc-select use, network imports, or shared outputs.
        with (directory / "stdout.json").open("wb") as stdout, (directory / "stderr.txt").open("wb") as stderr:
            proc = subprocess.run([compiler["path"], "--standard-json"], input=input_bytes,
                                  stdout=stdout, stderr=stderr, cwd=directory, timeout=timeout)
        result["exit_code"] = proc.returncode
        if fingerprint(Path(compiler["path"]).read_bytes()) != compiler["sha256"]:
            raise ValueError("Compiler binary changed during compilation")
        if (directory / "stdout.json").stat().st_size > 32 * 1024 * 1024:
            raise ValueError("Compiler JSON exceeds 32 MiB parsing limit")
        output = json.loads((directory / "stdout.json").read_bytes())
        result["diagnostics"] = output.get("errors", [])
        errors = any(d.get("severity") == "error" for d in result["diagnostics"])
        contracts = output.get("contracts", {})
        artifacts = [contract for unit in contracts.values() for contract in unit.values()]
        complete = artifacts and all(isinstance(c.get("abi"), list) and all(
            isinstance(c.get("evm", {}).get(key, {}).get(field), str)
            for key in ("bytecode", "deployedBytecode") for field in ("object", "sourceMap")) for c in artifacts)
        if proc.returncode == 0 and not errors and complete:
            result["status"] = "compiled"
        else:
            result["reason"] = "Compiler exited unsuccessfully, reported errors, or emitted no contract artifacts"
    except subprocess.TimeoutExpired:
        result.update(status="timeout", reason=f"Compilation exceeded {timeout} seconds")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        result["reason"] = str(exc)
    result["duration_seconds"] = round(time.monotonic() - started, 6)
    result["artifact_hashes"] = {p.name: fingerprint(p.read_bytes()) for p in sorted(directory.iterdir()) if p.is_file()}
    return result


def canonical(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")


def run_preflight(root, run_id, explicit=(), timeout=30, evm_version="petersburg", corpus_path=None,
                  libraries=None):
    """libraries (optional, e.g. data.p4_libs.make_resolver()): {"choose": (pragma, imports) -> release or None,
    "read": (release, import path) -> bytes or None, "remappings": release -> [str]}. A non-relative import of a
    source is resolved from the one pinned release chosen for that source; library files enter the standard-JSON
    input under their import path (equivalent to the recorded remappings), so the compiler reads no files."""
    root = Path(root).resolve()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', run_id):
        raise ValueError("run_id must be 1-80 letters, digits, underscores or hyphens")
    run = root / "artifacts" / run_id
    if not run.resolve().is_relative_to(root):
        raise ValueError("Artifact directory escapes repository")
    run.mkdir(parents=True, exist_ok=False)
    destination = run / "build_preflight"
    destination.mkdir()
    corpus = Path(corpus_path).resolve() if corpus_path else root / "auditor/corpus"
    if not corpus.is_relative_to(root) or not corpus.is_dir():
        raise ValueError("--corpus must name an existing directory inside the repository")
    captured = {}
    def read_once(path):
        if path not in captured:
            captured[path] = path.read_bytes()
        return captured[path]
    source_inventory = inventory(corpus, read_bytes=read_once)
    snapshots = {r["path"]: captured[corpus / r["path"]] for r in source_inventory["records"]}
    for name, raw in snapshots.items():
        path = destination / "sources" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    discovery = discover_tools(root, explicit)
    settings = dict(SETTINGS, evmVersion=evm_version)
    library_records = {}

    def add_library(release, unit):
        key = f"{release}::{unit}"
        if key in library_records:
            return key
        raw = libraries["read"](release, unit)
        if raw is None:
            return None
        snapshots[key] = raw
        library_records[key] = None                      # placeholder: breaks import cycles
        rec = source_metadata(unit, raw, set())
        for dep in rec["imports"]:
            target = dep["resolved_path"] if dep["declared_path"] and dep["declared_path"].startswith(("./", "../")) \
                else dep["declared_path"]
            k = add_library(release, target) if target else None
            if k:
                dep.update(resolved_path=k, status="available")
        rec["reasons"] = [r for r in rec["reasons"] if not r.startswith("Import ")] + [
            f"Import {d['declared_path']!r}: not in library release {release}" for d in rec["imports"]
            if d["status"] != "available"]
        library_records[key] = rec
        return key

    records = {name: source_metadata(name, raw, snapshots, libraries, add_library if libraries else None)
               for name, raw in list(snapshots.items())}
    all_records = {**records, **library_records}
    input_issues = {name: list(record["reasons"]) for name, record in records.items()}
    input_issues.update({name: list(record["reasons"]) for name, record in library_records.items()})
    for number, (name, record) in enumerate(records.items(), 1):
        closure, pending = set(), [name]
        while pending:
            current = pending.pop()
            if current in closure:
                continue
            closure.add(current)
            pending.extend(i["resolved_path"] for i in all_records[current]["imports"] if i["status"] == "available")
        record["build_sources"] = [{"path": n, "sha256": all_records[n]["sha256"]} for n in sorted(closure)]
        reasons = [f"{n}: {reason}" for n in sorted(closure) for reason in input_issues[n]]
        if reasons:
            record.update(outcome="blocked_dependencies_or_constraints", reasons=reasons)
            continue
        compilers = discovery["compilers"]
        constraints = [parse_constraints(all_records[n]["declared_constraints"]) for n in sorted(closure)]
        candidates = [c for c in compilers if all(compatible(c["version"], constraint) for constraint in constraints)]
        pragma_text = "\n".join("pragma solidity " + p + ";" for p in record["declared_constraints"])
        preference = [v for v, _ in rank_solc_versions(pragma_text, [c["version"] for c in candidates])]
        candidates.sort(key=lambda c: (preference.index(c["version"]), c["path"]))
        if not candidates:
            record.update(outcome="blocked_compiler_unavailable" if not compilers else "blocked_incompatible_compiler",
                          reasons=["No executable compatible installed compiler; no download or default fallback attempted"])
            continue
        for attempt_number, compiler in enumerate(candidates[:3], 1):
            relative = f"attempts/{number:03d}/{attempt_number}"
            attempt = compile_attempt(compiler, closure, snapshots, destination / relative, settings, timeout)
            attempt["artifact_directory"] = relative
            record["attempts"].append(attempt)
            if attempt["status"] == "compiled":
                break
        record["outcome"] = record["attempts"][-1]["status"]
        record["reasons"] = ["Compilation emitted contract artifacts without compiler errors"] if record["outcome"] == "compiled" else [a.get("reason", a["status"]) for a in record["attempts"]]
    counts = dict(sorted(Counter(r["outcome"] for r in records.values()).items()))
    report = {"format_version": 1, "policy_version": 1, "run_id": run_id,
              "corpus": corpus.relative_to(root).as_posix(),
              "python_version": sys.version, "discovery": discovery, "settings": settings,
              "timeout_seconds_per_attempt": timeout, "max_attempts_per_source": 3,
              "source_count": len(records), "outcome_counts": counts, "records": list(records.values()),
              "limitations": ["Current source snapshot only; not the historical build behind findings.csv.",
                              "Compilation is not execution, scanner success, a security verdict or a training label.",
                              "Only explicit three-part compiler constraints and relative in-corpus imports are supported.",
                              "Private cwd and direct compiler pinning isolate selection; no OS security sandbox or memory/disk quota is provided.",
                              "Tool discovery checks PATH, local Python/venv directories and standard compiler caches, not the entire disk."]}
    (destination / "report.json").write_bytes(canonical(report))
    return destination, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8])
    parser.add_argument("--solc", action="append", default=[], help="absolute native solc binary; repeat for multiple versions")
    parser.add_argument("--corpus", type=Path, help="source directory inside this repository (default: auditor/corpus)")
    parser.add_argument("--timeout", type=int, default=30, help="seconds per compile attempt (1-300)")
    parser.add_argument("--evm-version", default="petersburg", choices=("byzantium", "constantinople", "petersburg", "istanbul", "berlin", "london", "paris", "shanghai"))
    args = parser.parse_args()
    if not 1 <= args.timeout <= 300:
        parser.error("--timeout must be between 1 and 300")
    try:
        path, report = run_preflight(Path(__file__).resolve().parents[1], args.run_id, args.solc, args.timeout,
                                     args.evm_version, args.corpus)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")
    print(json.dumps({"artifact_path": str(path), "source_count": report["source_count"],
                      "outcome_counts": report["outcome_counts"]}, indent=2))


if __name__ == "__main__":
    main()
