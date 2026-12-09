"""Fail-closed preparation and execution of the Member 2 ranking comparison.

No acquisition, label adjudication, family assignment or split creation occurs.
The handoff contract is provisional; hashes bind evidence, not its truthfulness.
"""
import argparse
import json
import math
from pathlib import Path
import random
import re
import sys
import tempfile

from auditor.finding_records import canonical, checked, digest
from schemas.proposal_validation import validate_proposal
from triage.baselines import POLICIES, rank_pool
from triage.combined_baselines import load_combined
from triage.comparison_models import CONFIG, VERSION as MODEL_VERSION, fit_scores
from eval.harness import top_k_summary

VERSION = "comparison-runner-v1"
FEATURES = ["visibility_public", "has_guard", "external_call", "delegatecall", "unresolved_call"]
NODE_FEATURES = ["statement", "call", "branch", "storage_read", "storage_write", "unresolved"]
ARMS = [*POLICIES, "xgboost", "program-slice-gnn"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_handoff(path):
    """Read exactly the hashed snapshots; reject unsafe references via checked()."""
    raw = Path(path).read_bytes()
    manifest = json.loads(raw)
    require(type(manifest) is dict, "Handoff manifest must be an object")
    require(manifest.get("format_version") == 1, "Unsupported comparison handoff version")
    require(manifest.get("owner") == "member1" and manifest.get("frozen") is True,
            "Member 1 frozen handoff required")
    require(manifest.get("synthetic") is False, "Synthetic inputs cannot authorize real training")
    files = manifest["files_sha256"]
    require(type(files) is dict and all(isinstance(h, str) and re.fullmatch(r"[0-9a-f]{64}", h)
                                       for h in files.values()), "Invalid input SHA-256")
    snapshots = {name: checked(Path(path).parent, name, fingerprint) for name, fingerprint in files.items()}
    for name in ("labels.json", "splits.json", "features.json", "protocol.json"):
        require(name in snapshots, "Missing required handoff file: " + name)
    return manifest, snapshots, raw


def validate_inputs(pool, index_raw, manifest, snapshots):
    require(manifest["input_index_sha256"] == digest(index_raw), "Finding index fingerprint mismatch")
    protocol = json.loads(snapshots["protocol.json"])
    require(protocol.get("frozen") is True and protocol.get("reviewer_id"), "Reviewed frozen protocol required")
    require(protocol.get("arms") == ARMS and protocol.get("model_config") == CONFIG,
            "Protocol must pin all four arms and supported model configuration")
    require(protocol.get("model_version") == MODEL_VERSION, "Unsupported model configuration version")
    seeds = protocol["seeds"]
    require(len(seeds) >= 3 and len(set(seeds)) == len(seeds) and
            all(type(s) is int and 0 <= s < 2**31 for s in seeds), "At least three distinct nonnegative seeds required")
    require(type(protocol["k"]) is int and protocol["k"] > 0, "Positive K required")
    require(type(protocol["bootstrap_replicates"]) is int and 100 <= protocol["bootstrap_replicates"] <= 10000,
            "Family bootstrap replicates must be between 100 and 10000")
    rank_pool({}, POLICIES[0], protocol["k"], seeds[0], protocol["per_candidate_ceilings"])

    def evidence(ref):
        require(ref in snapshots, "Missing hashed provenance evidence: " + str(ref))

    require(manifest.get("provenance_refs"), "Missing handoff provenance")
    for ref in manifest["provenance_refs"]:
        evidence(ref)
    split = json.loads(snapshots["splits.json"])
    require(split.get("frozen") is True and split.get("reviewer_id") and split.get("provenance_refs"),
            "Frozen reviewed family split required")
    for ref in split["provenance_refs"]:
        evidence(ref)
    assignments, families, sources = {}, {}, {}
    for row in split["assignments"]:
        fid, family, part = row["finding_id"], row["family_id"], row["split"]
        require(fid in pool and fid not in assignments and family, "Unknown/duplicate finding or missing family")
        require(part in ("train", "validation", "test", "excluded"), "Unsupported split")
        require(row.get("reason") if part == "excluded" else row.get("lineage_status") == "reviewed",
                "Exclusion reason or reviewed lineage required")
        require(row.get("evidence_refs"), "Family provenance required")
        for ref in row["evidence_refs"]:
            evidence(ref)
        source = pool[fid]["finding"]["source_id"]
        require(families.setdefault(family, part) == part, "Family crosses splits")
        require(sources.setdefault(source, (family, part)) == (family, part), "Source crosses family/split assignments")
        require(part not in ("validation", "test") or not any(
            o.get("cohort") == "development_only" for o in pool[fid]["observations"]),
            "Development cohort cannot enter held-out evaluation")
        assignments[fid] = row
    require(set(assignments) == set(pool), "Missing split assignments")
    truth = dict.fromkeys(pool)
    seen, label_ids = set(), set()
    for label in json.loads(snapshots["labels.json"]):
        validate_proposal("ReviewedLabel", label)
        fid = label["finding_id"]
        require(fid in pool and fid not in seen and label["label_id"] not in label_ids,
                "Unknown/duplicate label; resolve supersession before freezing")
        seen.add(fid)
        label_ids.add(label["label_id"])
        require(label["label_source"]["supersedes_label_id"] is None, "Resolved current labels required")
        for key in ("source_id", "build_id"):
            require(label["scope"][key] == pool[fid]["finding"][key], "Label source/build scope mismatch")
        for key in ("property_id", "environment_id", "attacker_model_ref"):
            require(label["scope"][key] == protocol["scope"][key], "Non-equivalent label scope")
        for ref in label["label_source"]["evidence_refs"]:
            evidence(ref)
        if label["review_status"] == "APPROVED" and label["label_value"] != "UNLABELED":
            truth[fid] = int(label["label_value"] == "POSITIVE")
    rows = json.loads(snapshots["features.json"])
    require(rows.get("stage") == "pre_execution" and rows.get("reviewer_id") and rows.get("evidence_refs"),
            "Reviewed pre-execution feature provenance required")
    for ref in rows["evidence_refs"]:
        evidence(ref)
    require(rows["feature_names"] == FEATURES and rows["node_feature_names"] == NODE_FEATURES,
            "Only versioned static feature vocabulary is supported")
    features = {}
    def vector(values, width):
        return len(values) == width and all(type(v) in (int, float) and math.isfinite(v) for v in values)
    for row in rows["records"]:
        fid = row["finding_id"]
        require(fid in pool and fid not in features, "Unknown/duplicate feature finding")
        require(row["source_id"] == pool[fid]["finding"]["source_id"] and
                row["build_id"] == pool[fid]["finding"]["build_id"], "Feature identity mismatch")
        require(vector(row["features"], len(FEATURES)), "Invalid static feature vector")
        graph = row["graph"]
        if graph is None:
            require(row.get("graph_unavailable_reason"), "Missing slice needs explicit reason")
        else:
            require(graph.get("extractor_version") and graph.get("evidence_ref"), "Slice extraction provenance required")
            evidence(graph["evidence_ref"])
            require(graph["nodes"] and len(graph["nodes"]) <= 512 and
                    all(vector(v, len(NODE_FEATURES)) for v in graph["nodes"]), "Invalid/capped slice nodes")
            require(all(type(graph.get(k)) is bool for k in
                        ("truncated", "unresolved_calls", "delegatecalls", "storage_aliasing")), "Missing slice limitation flags")
            require(all(len(e) == 3 and all(type(v) is int for v in e) and
                        0 <= e[0] < len(graph["nodes"]) and 0 <= e[1] < len(graph["nodes"]) and
                        e[2] in (0, 1, 2) for e in graph["edges"]), "Invalid typed slice edge")
        features[fid] = row
    eligible = {i for i in pool if assignments[i]["split"] != "excluded"}
    require(eligible <= features.keys(), "Missing eligible features; no silent exclusion")
    for part in ("train", "validation", "test"):
        ids = [i for i in eligible if assignments[i]["split"] == part]
        require({truth[i] for i in ids if truth[i] is not None} == {0, 1}, "Reviewed positive and scoped negative required in " + part)
        require(len({assignments[i]["family_id"] for i in ids}) >= 2, "At least two families required in " + part)
    require({truth[i] for i in eligible if assignments[i]["split"] == "train" and
             features[i]["graph"] is not None and truth[i] is not None} == {0, 1}, "Both training classes need program slices")
    return protocol, assignments, truth, features


def run(root, index, run_id, handoff=None):
    root = Path(root).resolve()
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id), "Invalid run ID")
    destination = root / "artifacts" / run_id / "comparison"
    require(not destination.parent.exists(), "Fresh run required")
    pool, index_raw = load_combined(root, index)
    report = dict(format_version=1, runner_version=VERSION, model_version=MODEL_VERSION,
                  python_version=sys.version,
                  implementation_sha256={name: digest((Path(__file__).resolve().parents[1] / name).read_bytes())
                                         for name in ("eval/comparison.py", "triage/comparison_models.py")},
                  input_index_sha256=digest(index_raw), input_packages=json.loads(index_raw)["packages"],
                  finding_count=len(pool), observation_count=sum(len(e["observations"]) for e in pool.values()),
                  model_evaluation_ran=False, metrics=None, status="BLOCKED", blockers=[])
    files = {"input-index.json": index_raw}
    prepared = None
    if handoff is None:
        report["unknown_count"] = len(pool)
        report["blockers"] = ["MISSING_REVIEWED_LABELS_AND_FROZEN_FAMILY_SPLIT_HANDOFF",
                              "MISSING_REVIEWED_STATIC_FEATURES_AND_PROGRAM_SLICES", "MISSING_FROZEN_COMPARISON_PROTOCOL"]
    else:
        try:
            manifest, snapshots, raw = read_handoff(handoff)
            files["handoff-manifest.json"] = raw
            files.update({"inputs/" + name: data for name, data in snapshots.items()})
            report["handoff_sha256"] = digest(raw)
            report["split_sha256"] = digest(snapshots["splits.json"])
            prepared = validate_inputs(pool, index_raw, manifest, snapshots)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError) as exc:
            report["blockers"] = ["INPUT_GATE: " + str(exc)]
    with tempfile.TemporaryDirectory(prefix="comparison-") as temp:
        stage = Path(temp)
        if prepared is not None:
            protocol, assignments, truth, features = prepared
            report["protocol"] = protocol
            report["unknown_count"] = sum(t is None for t in truth.values())
            try:
                execute(pool, protocol, assignments, truth, features, stage, files, report)
            except (ImportError, ValueError, RuntimeError) as exc:
                report["status"] = "BLOCKED"
                report["blockers"] = ["BACKEND: " + str(exc)]
        report["files_sha256"] = {name: digest(data) for name, data in files.items()}
        destination.mkdir(parents=True, exist_ok=False)
        for name, data in files.items():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (destination / "manifest.json").write_bytes(canonical(report))
    return destination, report


def execute(pool, protocol, assignments, truth, features, stage, files, report):
    """Train only on known training labels. Same test pool/K for all arms."""
    train = sorted(i for i in pool if assignments[i]["split"] == "train" and truth[i] is not None)
    test = sorted(i for i in pool if assignments[i]["split"] == "test")
    results = {}
    for seed in protocol["seeds"]:
        model_dir = stage / str(seed)
        model_dir.mkdir()
        scores, metadata = fit_scores(features, train, test, truth, seed, model_dir)
        for policy in POLICIES:
            ranked, _ = rank_pool({i: pool[i] for i in test}, policy, protocol["k"], seed, protocol["per_candidate_ceilings"])
            scores[policy] = {r["finding_id"]: r["score"] for r in ranked}
        require(set(scores) == set(ARMS) and all(set(v) == set(test) and
                all(math.isfinite(s) for s in v.values()) for v in scores.values()), "Backend score reconciliation failed")
        results[str(seed)] = {"backend": metadata, "arms": {}}
        for arm, values in scores.items():
            order = sorted(test, key=lambda i: (-values[i], i))
            rows = [dict(finding_id=i, rank=n, score=values[i], score_semantics="RANKING_SCORE",
                         selected=n <= protocol["k"], truth=truth[i], observations=pool[i]["observations"])
                    for n, i in enumerate(order, 1)]
            files[f"{seed}/{arm}/ordering.jsonl"] = b"".join(canonical(r) + b"\n" for r in rows)
            results[str(seed)]["arms"][arm] = top_k_summary([truth[i] for i in order], protocol["k"])
        # Same resampled families for all arms, preserving repeated family draws.
        families = sorted({assignments[i]["family_id"] for i in test})
        rng = random.Random(seed)
        deltas = {a: [] for a in ARMS[1:]}
        for _ in range(protocol["bootstrap_replicates"]):
            sample = [i for f in rng.choices(families, k=len(families)) for i in test if assignments[i]["family_id"] == f]
            estimates = {a: top_k_summary([truth[i] for i in sorted(sample, key=lambda i: (-v[i], i))], protocol["k"])["precision_lower_bound"] for a, v in scores.items()}
            for a in deltas:
                deltas[a].append(estimates[a] - estimates["scanner-severity"])
        results[str(seed)]["paired_family_bootstrap"] = {a: {"statistic": "precision_at_k_lower_bound_difference_vs_severity",
            "percentile_95": [sorted(v)[int(0.025 * len(v))], sorted(v)[min(len(v)-1, int(0.975 * len(v)))]]} for a, v in deltas.items()}
        for path in model_dir.iterdir():
            files[f"{seed}/models/{path.name}"] = path.read_bytes()
    report.update(status="COMPLETED_RANKING_COMPARISON", model_evaluation_ran=True, metrics=results,
                  limitations=["Fixed configurations; no calibration or threshold tuning", "No end-to-end scanner recall or execution-arm metrics",
                               "No root-cause yield; family provenance requires independent review"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--handoff", type=Path, help="Member 1 frozen comparison handoff manifest; absent means BLOCKED")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    path, report = run(Path(__file__).resolve().parents[1], args.index, args.run_id, args.handoff)
    print(json.dumps(dict(path=str(path), **report), indent=2))
    return 0 if report["model_evaluation_ran"] else 2


if __name__ == "__main__":
    sys.exit(main())
