"""Read frozen rows from a review checkout and evidence from a separate checkout."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path("artifacts/m2-smartbugs-recovery-20261209/data")
ACQUISITION = Path("artifacts/m2-smartbugs-acquisition-20261209/data/provenance.json")


def read_evidence(root, relative):
    path = root / relative
    try:
        raw = path.read_bytes()
    except PermissionError:
        return None, {"path": relative.as_posix(), "status": "access_denied"}
    except FileNotFoundError:
        return None, {"path": relative.as_posix(), "status": "file_missing"}
    return raw, {"path": relative.as_posix(), "status": "read",
                 "sha256": hashlib.sha256(raw).hexdigest()}


def indexed(rows):
    result = {}
    for row in rows:
        identity = row["unit_id"]
        if not identity or identity in result:
            raise ValueError("Missing or duplicate unit_id")
        result[identity] = row
    return result


def trace(plan_root, evidence_root):
    docs = plan_root / "docs/member2"
    plan = indexed([json.loads(s) for s in (docs / "pilot-plan.jsonl").read_text().splitlines()])
    outcomes = indexed([json.loads(s) for s in (docs / "pilot-outcomes.jsonl").read_text().splitlines()])
    if plan.keys() != outcomes.keys():
        raise ValueError("Outcome IDs do not match frozen plan")
    raw, inventory_evidence = read_evidence(evidence_root, BASE / "sources.json")
    inventory = indexed(json.loads(raw)) if raw is not None else {}
    _, acquisition_evidence = read_evidence(evidence_root, ACQUISITION)
    result = []
    for identity, row in plan.items():
        outcome = outcomes[identity]
        if outcome["origin"] != row["origin"] or outcome["source_sha256"] != row["sha256"]:
            raise ValueError("Outcome identity differs from frozen plan")
        source = inventory.get(identity, {})
        relative = Path(row["source"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Source path escapes evidence root")
        _, source_evidence = read_evidence(evidence_root, BASE / relative)
        actual = source_evidence.get("sha256")
        if actual is not None:
            source_evidence["status"] = "verified" if actual == row["sha256"] else "hash_mismatch"
        missing = ["immutable upstream project revision or archive digest",
                   "build-unit membership and path within that upstream project"]
        if not source:
            missing.append("inventory row")
        if source_evidence["status"] != "verified":
            missing.append("matching source bytes")
        result.append(dict(
            unit_id=identity, stated_origin=row["origin"], strata=row["strata"],
            recorded_source_sha256=row["sha256"], source_evidence=source_evidence,
            inventory_evidence=inventory_evidence, acquisition_evidence=acquisition_evidence,
            benchmark_revision=row["revision"], benchmark_source_path=row["source"],
            upstream_evidence_location=source.get("source_origin") or "unknown",
            inventory_origin_key=source.get("project_origin_key"),
            inventory_revision=source.get("revision"),
            inventory_source_sha256=source.get("entry_sha256"),
            project_revision_or_archive_digest=None, project_build_unit_path=None,
            eligibility="unresolved", missing_fields=missing, scan_outcome=outcome))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan_root", type=Path)
    parser.add_argument("evidence_root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    records = trace(args.plan_root, args.evidence_root)
    args.output.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in records), encoding="utf-8")


if __name__ == "__main__":
    main()
