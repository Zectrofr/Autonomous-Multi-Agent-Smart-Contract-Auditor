"""Rank validated combined Finding packages with the existing baseline policies."""
import argparse
import json
from pathlib import Path
import re
import tempfile
from auditor.finding_records import canonical, checked, digest, relative
from triage.baselines import load_package, rank_pool, POLICIES, VERSION


def load_combined(root, index_path):
    raw = Path(index_path).read_bytes()
    index = json.loads(raw)
    if index["format_version"] != 1:
        raise ValueError("Unsupported combined index")
    pool, seen, observations = {}, set(), 0
    for item in index["packages"]:
        path = (root / relative(item["path"])).resolve()
        if not path.is_relative_to(root) or path in seen:
            raise ValueError("Unsafe or repeated package")
        seen.add(path)
        entries, fingerprint, manifest_bytes = load_package(path)
        manifest = json.loads(manifest_bytes)
        if fingerprint != item["manifest_sha256"] or any(
                manifest[k] != item[k] for k in ("source_count","build_count","observation_count","unique_finding_count")):
            raise ValueError("Index/package fingerprint or counts differ")
        if item["provenance"]["scanner_manifest_sha256"] != manifest["files_sha256"]["pilot-manifest.json"]:
            raise ValueError("Scanner provenance mismatch")
        observations += manifest["observation_count"]
        for fid, entry in entries.items():
            entry = dict(entry, observations=[dict(o, input_package=item["path"],
                             dataset=item["dataset"], cohort=item["cohort"], review_status="unknown")
                             for o in entry["observations"]])
            if fid in pool:
                if pool[fid]["finding"] != entry["finding"]:
                    raise ValueError("Conflicting duplicate finding ID")
                pool[fid]["observations"].extend(entry["observations"])
                pool[fid]["severities"].extend(entry["severities"])
            else:
                pool[fid] = entry
    if observations != index["observation_count"] or len(pool) != index["unique_finding_count"]:
        raise ValueError("Combined counts differ")
    return pool, raw


def run(root, index_path, run_id, k, seed, budget):
    root = Path(root).resolve()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id):
        raise ValueError("Invalid run ID")
    destination = root/"artifacts"/run_id/"ranking"
    if destination.parent.exists():
        raise ValueError("Fresh artifact run required")
    pool, raw = load_combined(root, index_path)
    files = {"input-index.json":raw}
    reports = {}
    for policy in POLICIES:
        ranked, decisions = rank_pool(pool,policy,k,seed,budget)
        for name, rows in (("ranked_candidates",ranked),("selected",ranked[:k]),("decisions",decisions)):
            files[f"{policy}/{name}.jsonl"] = b"".join(canonical(row)+b"\n" for row in rows)
        reports[policy] = dict(policy_version=VERSION, pool_count=len(pool), selected_count=len(ranked[:k]),
                               excluded_count=len(pool)-len(ranked[:k]), seed=seed, requested_k=k,
                               exclusion_reason="OUTSIDE_TOP_K", score_semantics="RANKING_SCORE")
    manifest = dict(format_version=1, schema_version="0.1.0-proposal", policies=reports,
                    input_index_sha256=digest(raw), input_packages=json.loads(raw)["packages"],
                    observation_count=sum(len(e["observations"]) for e in pool.values()),
                    per_candidate_ceilings=budget, total_run_budget=None,
                    execution_resources_consumed={key:0 for key in budget}, review_status="unknown",
                    files_sha256={name:digest(data) for name,data in files.items()})
    destination.parent.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix=".combined-",dir=root/"artifacts") as temp:
        stage=Path(temp)/"out"
        stage.mkdir()
        for name,data in files.items():
            target=stage/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
            checked(stage,name,manifest["files_sha256"][name])
        (stage/"manifest.json").write_bytes(canonical(manifest))
        stage.rename(destination)
    return destination,manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index",type=Path,required=True)
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--k",type=int,required=True)
    parser.add_argument("--seed",type=int,required=True)
    parser.add_argument("--attempts",type=int,required=True)
    parser.add_argument("--tokens",type=int,required=True)
    parser.add_argument("--wall-time-ms",type=int,required=True)
    args=parser.parse_args()
    path,m=run(Path(__file__).resolve().parents[1],args.index,args.run_id,args.k,args.seed,
               dict(attempts=args.attempts,tokens=args.tokens,wall_time_ms=args.wall_time_ms))
    print(json.dumps(dict(path=str(path),policies=m["policies"],observations=m["observation_count"]),indent=2))


if __name__=="__main__":
    main()
