"""Reconcile retained static-analysis evidence. All paths are relative to the evidence checkout."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

SELECTION = Path("artifacts/m2-smartbugs-recovery-20261209/data")
SMART = Path("artifacts/m2-curated-slither-01/scanner")
DEV = Path("artifacts/member2-slither-pilot-20261203/scanner")
AUDIT = Path("artifacts/m2-smartbugs-id-check/build_preflight/identity-validation.json")
BUILD = Path("artifacts/member2-p2-solc0517-20261203/build_preflight")
IDS = Path("artifacts/m2-ids-20261204/finding_records/builds.json")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(rows, key):
    indexed = {}
    for row in rows:
        identity = row[key]
        require(identity and identity not in indexed, f"Missing or duplicate {key}: {identity}")
        indexed[identity] = row
    return indexed


def verify_files(directory, hashes):
    for name, expected in hashes.items():
        path = (directory / name).resolve()
        require(path.is_relative_to(directory.resolve()), f"Evidence path escapes {directory}")
        require(digest(path) == expected, f"Evidence mismatch: {path}")


def reconcile(root):
    selection = root / SELECTION
    plan = read(selection / "pilot-manifest.json")
    for name in ("selected-build-units.json", "development-cohort.json"):
        verify_files(selection, {name: plan["files"][name]})
    smart = read(selection / "selected-build-units.json")
    dev = read(selection / "development-cohort.json")
    require([u["unit_id"] for u in smart] == plan["selection"]["selected_build_unit_ids"],
            "SmartBugs plan membership/order mismatch")
    audits = unique(read(root / AUDIT)["records"], "unit_id")
    builds = unique(read(root / BUILD / "report.json")["records"], "sha256")
    dev_ids = unique([dict(source_id=v["source_id"], build_id=k) for k, v in read(root / IDS).items()], "source_id")
    groups = defaultdict(list)
    for units, directory, key in ((smart, SMART, "entry_sha256"), (dev, DEV, "source_sha256")):
        records = unique(read(root / directory / "manifest.json")["records"], "source_sha256")
        for unit in units:
            sha = unit[key]
            row = records.pop(sha, None)
            origin = unit.get("project_origin_key")
            record = dict(unit_id=unit["unit_id"], source_sha256=sha, revision=unit.get("revision") or unit["dataset_revision"],
                          cohort=unit["dataset"], source=unit.get("entrypoint") or unit["source_path"],
                          stratum=unit.get("original_taxonomy") or ["SolidiFI development"], label=None,
                          selection=(SELECTION / ("selected-build-units.json" if directory == SMART else "development-cohort.json")).as_posix(),
                          scan_status="missing_record", findings=None)
            groups[origin or unit["unit_id"]].append(record)
            if row is None:
                continue
            evidence = directory / row["artifact_directory"]
            verify_files(root / evidence, row["artifact_hashes"])
            require(row["source_path"] == record["source"], "Scan source path mismatch")
            source_file = "source.sol" if directory == SMART else Path(record["source"]).name
            require(row["artifact_hashes"][source_file] == sha, "Scan snapshot mismatch")
            count = len(read(root / evidence / "findings.json"))
            require(count == row["finding_rows"], "Finding count mismatch")
            if directory == SMART:
                require(row["unit_id"] == unit["unit_id"], "Scanner unit mismatch")
                attempts = audits[unit["unit_id"]]["attempts"]
                last = attempts[-1]
                require(row["build_id"] == last["build_id"] and row["build_evidence"] == last["evidence"],
                        "Scanner build mismatch")
                for attempt in attempts:
                    verify_files(root / attempt["evidence"], attempt["hashes"])
                require(last["hashes"]["source.sol"] == sha, "Compiler snapshot mismatch")
                build_id = last["build_id"]
                build_path = Path(last["evidence"])
                build_sha = last["hashes"]["stdout.json"]
            else:
                build = builds[sha]
                attempts = build["attempts"]
                for attempt in attempts:
                    verify_files(root / BUILD / attempt["artifact_directory"], attempt["artifact_hashes"])
                last = attempts[-1]
                build_path = BUILD / last["artifact_directory"]
                build_sha = last["artifact_hashes"]["stdout.json"]
                build_id = dev_ids[unit["source_id"]]["build_id"]
            record.update(build_id=build_id, build_output_sha256=build_sha, build_evidence=build_path.as_posix(),
                          build_attempts=[a["status"] for a in attempts], scan_status=row["status"],
                          findings=count if row["status"].startswith("success") else None, duration_seconds=row["duration_seconds"], evidence=evidence.as_posix(),
                          findings_sha256=row["artifact_hashes"]["findings.json"])
        require(not records, "Scan records outside selection")
    return [dict(origin_key=None if k.startswith("sha256:") else k, qualifies=False,
                 reason=("unresolved project lineage" if k.startswith("sha256:") else
                         "shared origin only; selection froze units"), units=groups[k]) for k in sorted(groups)]


def prospective(inventory):
    by_origin = defaultdict(list)
    for u in inventory:
        if u["project_origin_key"] and not u["import_dependencies"]:
            by_origin[u["project_origin_key"]].append(u)
    result = []
    for origin, candidates in sorted(by_origin.items()):
        u = min(candidates, key=lambda row: row["unit_id"])
        result.append(dict(origin=origin, unit_id=u["unit_id"], revision=u["revision"],
                           source=u["source_ref"], sha256=u["entry_sha256"], strata=u["original_taxonomy"],
                           compiler_hint=(u["versions_csv"] or {}).get("compiled version"),
                           pragma=u["compiler_constraints_raw"]))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("history", "plan"))
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    if args.mode == "plan":
        rows = prospective(read(args.root / SELECTION / "sources.json"))
    else:
        rows = reconcile(args.root)
    for item in rows:
        print(json.dumps(item, sort_keys=True, ensure_ascii=True))
