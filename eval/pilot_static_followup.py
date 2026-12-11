"""Run the frozen, origin-grouped SmartBugs subset through the existing static scanner once."""
import argparse
import json
from pathlib import Path

from auditor.build_preflight import compatible, parse_constraints
from auditor.scanner_pilot import scan_one
from eval.pilot_reconciliation import SELECTION, digest, prospective, read, require, unique


def run(root, plan, output):
    rows = [json.loads(line) for line in plan.read_text().splitlines()]
    unique(rows, "origin")
    require(rows == prospective(read(root / SELECTION / "sources.json")), "Plan/inventory mismatch")
    profiles = read(root / "artifacts/m2-compiler-profiles-02/build_preflight/profiles.json")
    python = root / "artifacts/toolchains/slither-0.11.6-py310/venv/Scripts/python.exe"
    output.mkdir(parents=True, exist_ok=False)
    for i, row in enumerate(rows, 1):
        source = root / SELECTION / row["source"]
        require(digest(source) == row["sha256"], "Plan/source mismatch")
        try:
            constraints = parse_constraints(row["pragma"])
            versions = [v for v in profiles if compatible(v, constraints)]
        except ValueError:
            versions = []
        result = dict(origin=row["origin"], unit_id=row["unit_id"], source_sha256=row["sha256"],
                      status="unsupported_compiler", findings=None, label=None, plan_sha256=digest(plan))
        if versions:
            hint = row["compiler_hint"]
            version = hint if hint in versions else max(versions, key=lambda v: tuple(map(int, v.split("."))))
            profile = profiles[version]
            compiler = root / profile["path"]
            require(digest(compiler) == profile["binary_sha256"], "Compiler mismatch")
            directory = output / f"{i:03d}"
            scan, _ = scan_one(directory, source, python, compiler, 90,
                               profile_args=profile["args"][2:], expected_hash=row["sha256"])
            (directory / "attempt.json").write_text(json.dumps(scan, indent=2))
            result.update(status=scan["status"], compiler=version, compiler_sha256=profile["binary_sha256"],
                          duration_seconds=scan["duration_seconds"], evidence=directory.relative_to(output).as_posix(),
                          findings=scan["finding_rows"] if scan["status"].startswith("success") else None,
                          attempt_sha256=digest(directory / "attempt.json"))
        with (output / "results.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(result, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "plan", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    run(args.root.resolve(), args.plan.resolve(), args.output.resolve())
