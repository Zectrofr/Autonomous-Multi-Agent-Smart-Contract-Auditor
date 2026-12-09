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
