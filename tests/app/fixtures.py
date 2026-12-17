"""Small fixture trees mirroring the real file shapes (repo cases, artifacts, corpus) for the console API tests."""

from __future__ import annotations

import json
import os
from pathlib import Path

FAULTY_SOL = "pragma solidity ^0.4.23;\ncontract C {\n  address owner;\n  function f() public { owner = msg.sender; }\n}\n"
PATCHED_SOL = FAULTY_SOL.replace("public {", "public { require(msg.sender == owner);")


def w(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = obj if isinstance(obj, str) else json.dumps(obj, indent=1)
    path.write_bytes(data.encode("utf-8"))
    return path


def build_repo(root: Path) -> Path:
    cases = root / "verification" / "cases"
    w(cases / "case-a" / "case.json", {
        "case_id": "case-a", "class": "access-control", "family_id": "fam:test:a", "description": "owner is unrestricted",
        "review": {"status": "AUTO_VALIDATED", "reviewer": "automated-validation-v1", "date": "2026-12-09"}})
    w(cases / "case-a" / "faulty.sol", FAULTY_SOL)
    w(cases / "case-a" / "patched.sol", PATCHED_SOL)
    w(cases / "case-a" / "variants" / "v1" / "variant.json", {"base_case_id": "case-a", "pinned_via": {"status": "AUTO_VALIDATED"}})
    w(cases / "case-a" / "variants" / "v2" / "variant.json", {"base_case_id": "case-a"})
    w(cases / "case-b" / "case.json", {"case_id": "case-b", "class": "reentrancy", "description": "balance after call",
                                       "review": {"status": "UNREVIEWED", "reviewer": None}})
    w(cases / "case-b" / "faulty.sol", FAULTY_SOL + "// b\n")
    w(cases / "manifest.json", {"run_id": "fixture-cases", "cases": [
        {"case_id": "case-a", "reference_outcome": {
            "faulty": {"verdict": "CONFIRMED", "execution_status": "COMPLETED", "reason_code": "PROPERTY_VIOLATION_REPLAYED",
                       "replays_violated": [True, True]},
            "patched": {"verdict": "UNCONFIRMED", "execution_status": "COMPLETED", "reason_code": "NO_VIOLATION_ESTABLISHED",
                        "replays_violated": [False, False]}}},
        {"case_id": "case-b", "reference_outcome": {
            "faulty": {"verdict": None, "execution_status": "TIMEOUT", "reason_code": "TIME_BUDGET_EXCEEDED"}}}]})
    w(cases / "auto_validation.json", {"cases": [{"case_id": "case-a", "qualifies": True, "failed": []},
                                                 {"case_id": "case-b", "qualifies": False, "failed": ["all_seeds"]}]})
    w(root / "docs" / "demo" / "Pool.sol", "// A demo pool for the walkthrough.\n// Second line.\npragma solidity ^0.8.0;\ncontract Pool {}\n")
    return root


def _pr(mean, lo, hi, n=3):
    return {"pr_auc": {"mean": mean, "ci95": [lo, hi], "n_seeds": n, "std": 0.0, "boot_valid": 1000}}


def build_artifacts(root: Path) -> Path:
    w(root / "p42a-funnel" / "funnel.json", {
        "results": 1000, "scan_set_without_result": 0,
        "total": {"inventory": 5000, "scan_set": 1000, "compiled": 950, "scanned": 940, "findings": 12345,
                  "sources_with_findings": 900},
        "split": {"train": {"inventory": 4000, "scan_set": 800}, "test": {"inventory": 1000, "scan_set": 200}},
        "solc_major": {"0.4": {"inventory": 2000}, "0.8": {"inventory": 3000}},
        "statuses": {"scanned": 940, "compile_failed": 50, "scan_timeout": 10}})
    metrics = {"validation": _pr(0.89, 0.83, 0.95), "test": _pr(0.88, 0.80, 0.94), "test_curated": _pr(0.72, 0.56, 0.88)}
    w(root / "models" / "registry.json", {"schema": "amasca.model-registry/v1", "rules": {"promotion-v1": "rule text"}, "entries": [
        {"seq": 0, "kind": "C1", "model_id": "C1:run0/unmatched_as_0", "method": "C1_xgboost", "promoted": True,
         "decision": {"rule_id": "baseline-registration", "reason": "first"}, "label_snapshot": None, "metrics": metrics,
         "entry_sha256": "a" * 64, "manifest": "Z:/elsewhere/run0/manifest.json"},
        {"seq": 1, "kind": "C1", "model_id": "C1:run1/unmatched_as_0", "method": "C1_xgboost", "promoted": True,
         "decision": {"rule_id": "promotion-v1", "reason": "ok"}, "label_snapshot": {"version": "v1"}, "metrics": metrics,
         "entry_sha256": "b" * 64, "manifest": "Z:/elsewhere/run1/manifest.json"},
        {"seq": 2, "kind": "C2", "model_id": "C2:run1/unmatched_as_0", "method": "C2_slice_gnn", "promoted": True,
         "decision": {"rule_id": "promotion-v1", "reason": "ok"}, "label_snapshot": {"version": "v1"},
         "metrics": {"validation": _pr(1.0, 1.0, 1.0), "test": _pr(0.97, 0.94, 0.99), "test_curated": _pr(0.74, 0.64, 0.84)},
         "entry_sha256": "c" * 64}]})
    methods = lambda: {"C1_xgboost": _pr(0.72, 0.56, 0.88), "severity": _pr(0.28, 0.21, 0.35, 1), "random": _pr(0.06, 0.04, 0.09)}
    w(root / "models" / "run1" / "manifest.json", {"settings": {"unmatched_as_0": {"metrics": {
        "test_curated": {"methods": methods()}, "test": {"methods": methods()}, "validation": {"methods": methods()}}}}})
    for v, pos in (("v1", 3), ("v2", 5)):
        w(root / "labels" / v / "manifest.json", {"built_at": f"2026-12-1{v[1]}T00:00:00+00:00", "rule_version": "r1",
                                                  "counts": {"records": 10, "findings": 10, "attempts": 12,
                                                             "by_label_value": {"POSITIVE": pos, "UNLABELED": 10 - pos},
                                                             "by_split": {"train": {"UNLABELED": 4}},
                                                             "attempt_outcomes": {"NOT_TESTED/None": 2}},
                                                  "sources": [{"run_id": "r", "attempts": 12}]})
    w(root / "gen-sel-1" / "selection" / "summary.json", {"run_id": "gen-sel-1", "policy_version": "p2", "model_id": "C1:run1/unmatched_as_0",
                                                          "candidates": 100, "selected": 10, "stage_c": {"outcomes": {"generated": 4}}})
    w(root / "gen-batch-1" / "generated-batch-summary.json", {"run_id": "gen-batch-1", "status_counts": {"not_accepted": 2},
                                                              "entries": [{"gen_id": "gen-1", "category": "reentrancy",
                                                                           "seeds": {"2": "exported"},
                                                                           "accept": {"qualifies": False, "failed": ["control_clean"], "confirm": None}}]})
    build_run(root / "demo-run")
    return root


def build_run(d: Path, run_id: str = "demo-run") -> Path:
    stages = []
    spec = [("source", "ok", 8, "2026-12-16T23:09:49+00:00"), ("scan", "ok", 3046, "2026-12-16T23:09:49+00:00"),
            ("features", "ok", 1, "2026-12-16T23:09:52+00:00"), ("rank", "ok", 1086, "2026-12-16T23:09:52+00:00"),
            ("select", "ok", 4, "2026-12-16T23:09:53+00:00"), ("warmup", "skipped", 0, "2026-12-16T23:09:53+00:00"),
            ("agent", "ok", 49364, "2026-12-16T23:10:10+00:00"), ("evidence", "ok", 7138, "2026-12-16T23:10:59+00:00"),
            ("export", "ok", 24, "2026-12-16T23:11:06+00:00"), ("report", "ok", 6, "2026-12-16T23:11:06+00:00")]
    for name, st, ms, at in spec:
        stages.append({"stage": name, "status": st, "ms": ms, "started_at": at, **({"findings": 2} if name == "scan" else {})})
    aid = "job-001-case-a.faulty.t1"
    rows = [
        {"rank": 1, "finding_id": "case:access-control:case-a:faulty", "category": "access-control", "scanner": "case-seed",
         "decision": "job", "job_id": "job-001-case-a.faulty", "score": 0.74, "test_status": "tested: case recipe",
         "outcome": {"verdict": "CONFIRMED", "execution_status": "COMPLETED", "reason_code": "PROPERTY_VIOLATION_REPLAYED",
                     "attempt_id": aid, "label": "CONFIRMED / PROPERTY_VIOLATION_REPLAYED"}},
        {"rank": 2, "finding_id": "fd-1", "category": "solc-version", "scanner": "slither", "decision": "unsupported",
         "score": 0.01, "test_status": "not testable: no template for category solc-version",
         "outcome": {"verdict": None, "execution_status": "UNSUPPORTED", "reason_code": "UNSUPPORTED_TARGET",
                     "attempt_id": "untested.002", "label": "not tested (no verdict)"}},
        {"rank": 3, "finding_id": "fd-2", "category": "naming", "scanner": "slither", "decision": "not_scheduled",
         "score": 0.005, "test_status": "not tested: ranked below top-k (NOT_SCHEDULED)",
         "outcome": {"verdict": None, "execution_status": "NOT_TESTED", "reason_code": "NOT_SCHEDULED",
                     "attempt_id": "untested.003", "label": "not tested (no verdict)"}}]
    rep = {"run_id": run_id, "written_at": "2026-12-16T23:11:06+00:00", "provider": {"provider": "ollama", "model_id": "qwen2.5-coder:14b"},
           "contract": {"path": "verification/cases/case-a/faulty.sol", "source_id": "sha256:" + "e" * 64, "solc": "0.4.23"},
           "stages": stages, "stage_ms": {s["stage"]: s["ms"] for s in stages}, "rows": rows, "findings": 3,
           "jobs": {"outcomes": {"CONFIRMED": 1}}}
    w(d / "report.json", rep)
    w(d / "jobs" / "job-001-case-a.faulty.json", {"job_id": "job-001-case-a.faulty", "tries": [
        {"n": 1, "attempt_id": aid, "verdict": "CONFIRMED", "execution_status": "COMPLETED",
         "reason_code": "PROPERTY_VIOLATION_REPLAYED", "label": "CONFIRMED / PROPERTY_VIOLATION_REPLAYED", "verifier_ms": 12341}]})
    ar = w(d / "verification" / aid / "attempt_result.json", {
        "attempt_id": aid, "finding_id": "case:access-control:case-a:faulty", "execution_status": "COMPLETED",
        "verdict": "CONFIRMED", "reason_code": "PROPERTY_VIOLATION_REPLAYED", "oracle_id": "ACCESS@sha256:x",
        "evidence_manifest_ref": {"sha256": "f" * 64, "valid": True}, "resources": {"wall_time_ms": 12341}})
    # attempt file time inside the agent window (23:10:10 + 30 s)
    import datetime as _dt
    t = _dt.datetime(2026, 12, 16, 23, 10, 40, tzinfo=_dt.timezone.utc).timestamp()
    os.utime(ar, (t, t))
    w(d / "verification" / aid / "manifest.json", {"schema": "amasca.evidence-manifest/v1", "artifacts": []})
    w(d / "agent" / "job-001-case-a.faulty" / "t1" / "proposal" / "proposal.json",
      {"property_id": "ACCESS-INTEGRITY-02", "author": "model:ollama:qwen2.5-coder:14b",
       "steps": [{"op": "call", "to": "$victim", "function": "f()", "args": []}]})
    w(d / "report" / "commitments.json", [{"finding_id": "case:access-control:case-a:faulty", "record_id": 1, "block": 3,
                                           "report_hash": "sha256:" + "1" * 64, "manifest_sha256": "sha256:" + "f" * 64,
                                           "tx": "0x" + "2" * 64}])
    w(d / "report" / "verification.json", {"ok": True, "problems": [], "records": [
        {"record_id": 1, "bundle_valid": True, "revoked": False, "superseded_by": 0}]})
    w(d / "scan" / "findings.json", [{"finding_id": "fd-1", "category": "solc-version",
                                      "location": {"path": "verification/cases/case-a/faulty.sol", "lines": [1, 1]},
                                      "scanner": {"name": "slither", "check": "solc-version"}}])
    return d


def build_corpus(root: Path) -> Path:
    w(root / "index_stats.json", {"unique_raw_sha256_total": 8117, "raw_files_read_total": 9000, "unique_normalised_total": 7762,
                                  "unique_raw_sha256_per_dataset": {"smartbugs-curated": 143},
                                  "raw_files_read": {"smartbugs-curated": 143}})
    w(root / "provenance.json", {"schema": "amasca.p4-provenance/v1", "datasets": [
        {"dataset": "smartbugs-curated", "repo": "smartbugs/smartbugs-curated", "revision": "230e", "license": "Apache-2.0",
         "url": "https://github.com/smartbugs/smartbugs-curated", "file_count_sol": 143},
        {"dataset": "disl", "status": "not obtained", "file_count_sol": 0, "reason": "throttled"}]})
    return root
