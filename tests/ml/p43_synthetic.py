"""Small synthetic fixtures for the P4.3 ranker tests. Never measured data."""

import random

from triage.gnn.slice_graph import build_slice

SPLIT_DOC_SCHEMA = "amasca.p4-splits/v1"


def finding(fid, source_id, rule, category="reentrancy", function="withdraw()", start=10, end=12):
    return {"schema_version": "0.1.0-proposal", "finding_id": fid, "source_id": source_id, "build_id": f"b-{source_id}",
            "location": {"path": "A.sol", "function": function, "start_line": start, "end_line": end},
            "category": category,
            "scanner": [{"name": "slither", "version": "0.11.6", "rule_id": rule, "raw_record_ref": f"raw#{fid}"}]}


def label(fid, value, status="APPROVED", lid=None):
    approved = status == "APPROVED"
    return {"schema_version": "0.1.0-proposal", "label_id": lid or f"l-{fid}-{value}", "finding_id": fid,
            "attempt_ids": [f"a-{fid}"], "label_value": value,
            "label_source": {"kind": "EXECUTION_REVIEW", "evidence_refs": ["ev"] if approved else [],
                             "reviewer_id": "reviewer" if approved else None,
                             "reviewed_at": "2026-12-01T00:00:00Z" if approved else None,
                             "supersedes_label_id": None},
            "scope": {"property_id": "p", "environment_id": "e", "source_id": "s", "build_id": "b",
                      "attacker_model_ref": "m"},
            "review_status": status}


def program(risky: bool):
    """Two-function program: withdraw() makes a call; risky variants use a low-level delegatecall."""
    nodes = [
        {"id": 0, "type": "ENTRY_POINT", "ops": [], "lines": [9]},
        {"id": 1, "type": "EXPRESSION", "ops": ["Index", "Assignment"], "lines": [10], "writes": ["amt"],
         "state_reads": ["A.bal"]},
        {"id": 2, "type": "EXPRESSION", "ops": ["LowLevelCall" if risky else "Transfer"], "lines": [11],
         "reads": ["amt"], "external_call": not risky, "low_level_call": risky, "delegatecall": risky,
         "unresolved_call": risky},
        {"id": 3, "type": "EXPRESSION", "ops": ["Assignment"], "lines": [12], "state_writes": ["A.bal"],
         "calls": ["A.helper()"]},
        {"id": 4, "type": "RETURN", "ops": ["Return"], "lines": [13]},
    ]
    helper = [{"id": 0, "type": "ENTRY_POINT", "ops": [], "lines": [20]},
              {"id": 1, "type": "EXPRESSION", "ops": ["Binary"], "lines": [21], "state_reads": ["A.bal"]}]
    return {"functions": {
        "A.withdraw()": {"nodes": nodes, "succ": [[0, 1], [1, 2], [2, 3], [3, 4]], "path": "A.sol",
                         "signature": "withdraw()"},
        "A.helper()": {"nodes": helper, "succ": [[0, 1]], "path": "A.sol", "signature": "helper()"}}}


def dataset(n_families=60, per_family=3, seed=7, label_fraction=0.8):
    """Findings, labels, splits, source map, meta and graphs with a learnable signal.

    Positives mostly carry rule reentrancy-eth, high impact and a risky slice; negatives mostly not.
    """
    rng = random.Random(seed)
    findings, labels, meta, graphs, source_families = [], [], [], [], {}
    families = {"train": [], "validation": [], "test": []}
    for f in range(n_families):
        fam = f"fam{f:03d}"
        split = "train" if f % 10 < 6 else ("validation" if f % 10 < 8 else "test")
        families[split].append(fam)
        for j in range(per_family):
            sid, fid = f"src-{f}-{j}", f"f-{f}-{j}"
            source_families[sid] = fam
            positive = rng.random() < 0.35
            signal = positive if rng.random() < 0.9 else not positive
            rule = "reentrancy-eth" if signal else rng.choice(["reentrancy-benign", "timestamp", "naming"])
            findings.append(finding(fid, sid, rule))
            meta.append({"finding_id": fid, "impact": "High" if signal else rng.choice(["Low", "Informational"]),
                         "confidence": "Medium", "solc_version": "0.4.24", "source_lines": 40 + j})
            graphs.append({"finding_id": fid, "graph": build_slice(program(signal), "A.withdraw()", [11])})
            if rng.random() < label_fraction:
                labels.append(label(fid, "POSITIVE" if positive else "NEGATIVE_SCOPE"))
    splits = {"schema": SPLIT_DOC_SCHEMA, "seed": 0, "families": families}
    return findings, labels, splits, {"source_families": source_families}, meta, graphs


# ------------------------------------------------------------------ on-disk corpus for end-to-end training runs

def _el_function(lines):
    return {"type": "function", "name": "withdraw", "source_mapping": {"start": 100, "lines": lines},
            "type_specific_fields": {"parent": {"type": "contract", "name": "Bank"}, "signature": "withdraw()"}}


def _detector(rule, impact, risky):
    fn = _el_function([10, 11, 12, 13])
    text = "msg.sender.call.value(bal)()" if risky else "balances[msg.sender] = 0"
    node = {"type": "node", "name": text, "source_mapping": {"start": 120, "lines": [11]},
            "type_specific_fields": {"parent": fn}}
    return {"check": rule, "impact": impact, "confidence": "Medium", "elements": [fn, node]}


def write_corpus(root, n_families=40, per_family=3, seed=11):
    """A tiny P4.3b-shaped label dir + scan dir + corpus index + split manifest under `root`, readable by
    triage.p43_train.run (benchmark labels: POSITIVE or BENCHMARK_UNMATCHED). Returns the paths and the findings."""
    import json
    from pathlib import Path
    root = Path(root)
    labels_dir, scan_dir = root / "labels", root / "scan"
    (scan_dir / "raw").mkdir(parents=True)
    labels_dir.mkdir(parents=True)
    rng = random.Random(seed)
    findings, labels, meta_rows, results, index, source_families = [], [], [], [], [], {}
    families = {"train": [], "validation": [], "test": []}
    for f in range(n_families):
        fam = f"fam{f:03d}"
        split = "train" if f % 10 < 6 else ("validation" if f % 10 < 8 else "test")
        families[split].append(fam)
        for j in range(per_family):
            sid = f"src-{f:08x}{j:08x}"
            fid = f"fd-{f:04d}{j:04d}"
            source_families[sid] = fam
            positive = rng.random() < 0.35
            signal = positive if rng.random() < 0.9 else not positive
            rule = "reentrancy-eth" if signal else rng.choice(["reentrancy-benign", "timestamp", "naming-convention"])
            det = _detector(rule, "High" if signal else rng.choice(["Low", "Informational"]), signal)
            (scan_dir / "raw" / f"{sid}.json").write_text(json.dumps({"results": {"detectors": [det]}}),
                                                          encoding="utf-8")
            fd = finding(fid, sid, rule, start=10, end=13)
            fd["scanner"][0]["raw_record_ref"] = f"raw/{sid}.json#/results/detectors/0"
            findings.append(fd)
            lab = label(fid, "POSITIVE", lid=f"b-{fid}")
            lab["attempt_ids"] = []
            lab["label_source"]["kind"] = "BENCHMARK_ADJUDICATION"
            if not positive:
                lab["label_value"] = "BENCHMARK_UNMATCHED"
                lab["scope"]["property_id"] = "solidifi:unmatched:Re-entrancy"
            labels.append(lab)
            meta_rows.append({"source_id": sid, "benchmark": "solidifi" if split != "test" or j else
                              "smartbugs-curated"})
            results.append({"source_id": sid, "status": "scanned", "compiler": "0.4.24"})
            index.append({"source_id": sid, "line_count": 40 + j})

    def dump(path, rows, compact=False):
        with open(path, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write((json.dumps(r, separators=(",", ":")) if compact else json.dumps(r)) + "\n")
    dump(labels_dir / "findings.jsonl", findings)
    dump(labels_dir / "labels.jsonl", labels)
    dump(labels_dir / "labels-meta.jsonl", meta_rows)
    (labels_dir / "source-families.json").write_text(json.dumps({"source_families": source_families}),
                                                     encoding="utf-8")
    dump(scan_dir / "results.jsonl", results, compact=True)
    dump(root / "index.jsonl", index)
    splits = root / "splits.json"
    splits.write_text(json.dumps({"schema": SPLIT_DOC_SCHEMA, "seed": 0, "families": families}), encoding="utf-8")
    return {"labels_dir": labels_dir, "scan_dir": scan_dir, "index": root / "index.jsonl", "splits": splits,
            "findings": findings, "families": families, "source_families": source_families}


def write_snapshot(snapshot_dir, records, version="v1", parent=None, declared_sha=None):
    """A verifier label snapshot (labels.jsonl + manifest.json) in the evidence/labels.py layout."""
    import hashlib
    import json
    from pathlib import Path
    d = Path(snapshot_dir)
    d.mkdir(parents=True)
    body = "".join(json.dumps(r, sort_keys=True) + "\n" for r in records)
    (d / "labels.jsonl").write_text(body, encoding="utf-8", newline="\n")
    sha = hashlib.sha256((d / "labels.jsonl").read_bytes()).hexdigest()
    (d / "manifest.json").write_text(json.dumps({"version": version, "parent": parent, "source_run_ids": ["syn"],
                                                 "counts": {"records": len(records)},
                                                 "labels_sha256": declared_sha or sha}), encoding="utf-8")
    return d
