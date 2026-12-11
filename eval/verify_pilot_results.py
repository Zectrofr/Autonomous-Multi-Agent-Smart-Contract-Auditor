"""Join frozen origin selections to terminal static-scan records, verifying retained bytes."""
import argparse
import hashlib
import json
from pathlib import Path

from eval.pilot_reconciliation import digest, read, require, unique, verify_files


def load_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def verify(plan, results, directory):
    selected = unique(load_rows(plan), "origin")
    outcomes = unique(load_rows(results), "origin")
    require(outcomes.keys() == selected.keys(), "Missing or unselected origin in results")
    # The original Windows run hashed the CRLF checkout of this Git text file.
    lf = plan.read_bytes().replace(b"\r\n", b"\n")
    plan_hashes = {hashlib.sha256(data).hexdigest() for data in (lf, lf.replace(b"\n", b"\r\n"))}
    for origin, outcome in outcomes.items():
        unit = selected[origin]
        require(outcome["plan_sha256"] in plan_hashes, "Selection digest mismatch")
        require(outcome["unit_id"] == unit["unit_id"] and outcome["source_sha256"] == unit["sha256"],
                "Result identity mismatch")
        require(outcome["label"] is None, "Static attempts must remain unlabeled")
        if outcome["status"] == "unsupported_compiler" and "evidence" not in outcome:
            require(outcome["findings"] is None, "Unattempted stage has a finding count")
            continue
        path = (directory / outcome["evidence"]).resolve()
        require(path.is_relative_to(directory.resolve()), "Attempt path escapes evidence root")
        verify_files(path, {"attempt.json": outcome["attempt_sha256"]})
        attempt = read(path / "attempt.json")
        verify_files(path, attempt["artifact_hashes"])
        require(attempt["source_sha256"] == unit["sha256"] == digest(path / "source.sol"),
                "Attempt source mismatch")
        require(attempt["status"] == outcome["status"], "Terminal status mismatch")
        count = len(read(path / "findings.json"))
        require(count == attempt["finding_rows"], "Attempt count mismatch")
        expected = count if attempt["status"].startswith("success") else None
        require(outcome["findings"] == expected, "Result count mismatch")
    return len(outcomes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("plan", "results", "directory"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    print(verify(args.plan, args.results, args.directory))
