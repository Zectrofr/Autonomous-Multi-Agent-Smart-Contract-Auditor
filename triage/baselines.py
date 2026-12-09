"""Offline severity/random baselines over an evidence-bound Finding package."""
import argparse
import json
from pathlib import Path
import random
import re
import sys
import tempfile
import uuid

from auditor.finding_records import POLICY as ID_POLICY, canonical, checked, digest, identity, relative
from schemas.proposal_validation import validate_proposal

POLICIES = ("scanner-severity", "seeded-random")
VERSION = "1"
SEVERITY = {"high": 4, "medium": 3, "low": 2, "informational": 1, "info": 1, "optimization": 0}


def load_package(directory):
    """Validate byte snapshots and ID/reference joins; never join on a basename."""
    try:
        return _load_package(Path(directory).resolve())
    except (OSError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError(f"Missing or malformed Finding package evidence: {exc}") from exc


def _load_package(directory):
    manifest_bytes = (directory / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    if (manifest["format_version"] != 1 or manifest["identity_policy"] != ID_POLICY
            or manifest["hash_algorithm"] != "SHA-256" or manifest["finding_schema_version"] != "0.1.0-proposal"):
        raise ValueError("Unsupported Finding package version")
    files = {name: checked(directory, name, sha) for name, sha in manifest["files_sha256"].items()}
    findings = [json.loads(line) for line in files["findings.jsonl"].splitlines()]
    observations = [json.loads(line) for line in files["observations.jsonl"].splitlines()]
    sources, builds = (json.loads(files[name]) for name in ("sources.json", "builds.json"))
    for kind, table in (("source", sources), ("build", builds)):
        for key, value in table.items():
            if identity(kind, value) != key:
                raise ValueError(f"Invalid {kind} identity")
    for value in sources.values():
        paths = set()
        for item in value["files"]:
            path = relative(item["path"])
            if path in paths:
                raise ValueError("Duplicate source bundle path")
            paths.add(path)
            raw = files[f"sources/{item['sha256']}.sol"]
            if digest(raw) != item["sha256"] or len(raw) != item["size"]:
                raise ValueError("Source snapshot differs from identity")
    pool = {}
    for finding in findings:
        validate_proposal("Finding", finding)
        fid = finding["finding_id"]
        if fid in pool:
            raise ValueError("Duplicate Finding record")
        if (finding["source_id"] not in sources or finding["build_id"] not in builds
                or builds[finding["build_id"]]["source_id"] != finding["source_id"]):
            raise ValueError("Finding source/build reference mismatch")
        pool[fid] = {"finding": finding, "observations": [], "severities": []}
    documents, used_refs = {}, set()
    for position, obs in enumerate(observations, 1):
        if obs["csv_record"] != position:
            raise ValueError("Observation positions must be contiguous and ordered")
        fid, value = obs["finding_id"], obs["identity_input"]
        entry = pool[fid]
        finding = entry["finding"]
        if (identity("finding", value) != fid or any(value[k] != finding[k] for k in ("source_id", "build_id"))):
            raise ValueError("Observation identity mismatch")
        ref = obs["raw_record_ref"]
        match = re.fullmatch(r"([^#]+)#/results/detectors/(0|[1-9][0-9]*)", ref)
        if not match or ref in used_refs:
            raise ValueError("Invalid or repeated raw observation reference")
        used_refs.add(ref)
        name, index = match.groups()
        relative(name)
        if name not in documents:
            documents[name] = json.loads(files[name])
        doc = documents[name]
        if doc["success"] is not True:
            raise ValueError("Raw scanner evidence is not successful")
        raw = doc["results"]["detectors"][int(index)]
        scanner = {"name": value["scanner"], "version": value["scanner_version"],
                   "rule_id": raw["check"], "raw_record_ref": ref}
        if (scanner not in finding["scanner"] or raw["id"] != obs["raw_slither_id"]
                or raw["check"] != value["observation"]["check"]
                or raw.get("impact") != value["observation"].get("impact")):
            raise ValueError("Scanner observation metadata/reference mismatch")
        severity = raw.get("impact")
        if severity is not None and not isinstance(severity, str):
            raise ValueError("Malformed scanner severity")
        entry["severities"].append(severity)
        entry["observations"].append({"csv_record": position, "raw_record_ref": ref,
                                      "raw_slither_id": obs["raw_slither_id"]})
    for entry in pool.values():
        expected = {s["raw_record_ref"] for s in entry["finding"]["scanner"]}
        actual = {o["raw_record_ref"] for o in entry["observations"]}
        if not actual or expected != actual:
            raise ValueError("Missing observation evidence for Finding")
    counts = {"source_count": len(sources), "build_count": len(builds),
              "observation_count": len(observations), "unique_finding_count": len(pool)}
    if any(type(manifest[k]) is not int or manifest[k] != v for k, v in counts.items()):
        raise ValueError("Finding package counts do not reconcile")
    return pool, digest(manifest_bytes), manifest_bytes


def rank_pool(pool, policy, k, seed, budget):
    if policy not in POLICIES:
        raise ValueError("Unsupported baseline policy")
    if type(k) is not int or k < 0:
        raise ValueError("K must be a nonnegative integer")
    if type(seed) is not int:
        raise ValueError("An explicit integer seed is required")
    if (set(budget) != {"attempts", "tokens", "wall_time_ms"}
            or any(type(v) is not int or v <= 0 for v in budget.values())):
        raise ValueError("Per-candidate attempts, tokens and wall-time ceilings must be positive integers")
    rng = random.Random(seed)
    scores, metadata = {}, {}
    for fid in sorted(pool):
        severities = pool[fid]["severities"]
        known = [SEVERITY[s.strip().lower()] for s in severities if isinstance(s, str) and s.strip().lower() in SEVERITY]
        missing = sum(not isinstance(s, str) or not s.strip() for s in severities)
        unknown = len(severities) - len(known) - missing
        scores[fid] = max(known, default=-1) if policy == "scanner-severity" else rng.random()
        metadata[fid] = {"recorded_severities": severities, "missing_severity_observations": missing,
                         "unrecognized_severity_observations": unknown, "severity_fallback": not known}
    order = sorted(pool, key=lambda fid: (-scores[fid], fid))
    ranked, decisions = [], []
    for rank, fid in enumerate(order, 1):
        candidate = {"schema_version": "0.1.0-proposal", "finding_id": fid,
                     "model_id": f"baseline:{policy}:v{VERSION}", "score": scores[fid],
                     "score_semantics": "RANKING_SCORE", "rank": rank, "budget": dict(budget)}
        validate_proposal("RankedCandidate", candidate)
        ranked.append(candidate)
        decisions.append({"finding_id": fid, "rank": rank, "selected": rank <= k,
                          "reason": "WITHIN_TOP_K" if rank <= k else "OUTSIDE_TOP_K",
                          "selection_probability": min(k, len(pool)) / len(pool) if policy == "seeded-random" else int(rank <= k),
                          "observations": pool[fid]["observations"], **metadata[fid]})
    return ranked, decisions


def run(root, package, run_id, policy, k, seed, budget):
    root, package = Path(root).resolve(), Path(package).resolve()
    if not package.is_relative_to(root):
        raise ValueError("Input package must be inside the repository for portable references")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id):
        raise ValueError("Invalid run ID")
    destination = root / "artifacts" / run_id / "ranking"
    if not destination.resolve().is_relative_to(root) or destination.parent.exists():
        raise ValueError("Ranking requires a fresh repository artifact run")
    pool, fingerprint, manifest_bytes = load_package(package)
    ranked, decisions = rank_pool(pool, policy, k, seed, budget)
    selected = ranked[:k]
    jsonl = lambda rows: b"".join(canonical(row) + b"\n" for row in rows)
    files = {"ranked_candidates.jsonl": jsonl(ranked), "selected.jsonl": jsonl(selected),
             "decisions.jsonl": jsonl(decisions), "input-manifest.json": manifest_bytes}
    report = {"format_version": 1, "schema_version": "0.1.0-proposal", "policy": policy, "policy_version": VERSION,
              "requested_k": k, "pool_count": len(pool), "selected_count": len(selected), "excluded_count": len(pool)-len(selected),
              "observation_count": sum(len(e["observations"]) for e in pool.values()), "seed": seed,
              "input_package": package.relative_to(root).as_posix(), "input_package_manifest_sha256": fingerprint,
              "per_candidate_ceilings": budget, "total_run_budget": None,
              "sum_selected_ceilings": {key: value * len(selected) for key, value in budget.items()},
              "execution_resources_consumed": {key: 0 for key in budget},
              "severity_fallback_findings": sum(d["severity_fallback"] for d in decisions),
              "missing_severity_observations": sum(d["missing_severity_observations"] for d in decisions),
              "unrecognized_severity_observations": sum(d["unrecognized_severity_observations"] for d in decisions),
              "score_semantics": "RANKING_SCORE", "random_algorithm": "Python random.Random(seed).random; sorted finding IDs; descending scores" if policy == "seeded-random" else None,
              "python_version": sys.version,
              "files_sha256": {name: digest(raw) for name, raw in files.items()}}
    destination.parent.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix=".rank-", dir=root / "artifacts") as temporary:
        stage = Path(temporary) / "out"
        stage.mkdir()
        for name, raw in files.items():
            (stage / name).write_bytes(raw)
            checked(stage, name, report["files_sha256"][name])
        (stage / "manifest.json").write_bytes(canonical(report))
        stage.rename(destination)
    return destination, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--policy", choices=POLICIES, required=True)
    parser.add_argument("--k", type=int, required=True, help="Nonnegative top K; 0 selects none")
    parser.add_argument("--seed", type=int, required=True, help="Recorded for both policies; used only by seeded-random")
    parser.add_argument("--attempts", type=int, required=True, help="Positive per-candidate attempt ceiling")
    parser.add_argument("--tokens", type=int, required=True, help="Positive per-candidate total token ceiling")
    parser.add_argument("--wall-time-ms", type=int, required=True, help="Positive per-candidate total execution wall-time ceiling")
    parser.add_argument("--run-id", default="baseline-" + uuid.uuid4().hex[:12])
    args = parser.parse_args()
    try:
        path, report = run(Path(__file__).resolve().parents[1], args.package, args.run_id, args.policy, args.k,
                           args.seed, {"attempts": args.attempts, "tokens": args.tokens, "wall_time_ms": args.wall_time_ms})
    except (ValueError, OSError) as exc:
        parser.exit(1, f"error: {exc}\n")
    print(json.dumps({"artifact_path": str(path), **{k: v for k, v in report.items() if k.endswith("count") or "severity" in k}}, indent=2))


if __name__ == "__main__":
    main()
