"""Stub pipeline stages for the console tests (AMASCA_CONSOLE_STUB=1): no Docker, no model, no chain.

Real source / features / rank / select / export logic of pipeline.run runs on top of these. The stub scan returns
two fixed findings (a source with unbalanced braces is reported like a solc failure: scanner status "failed",
no findings; a source without any function gives zero findings, scanner status ok); the single job writes two attempt results (a try with no verdict, then a completed try
with UNCONFIRMED / NO_VIOLATION_ESTABLISHED), so every event type of the live stream is exercised. Nothing here
is ever shown as a real result: the run id and console-child.json carry stub=true.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from agent import jobs as J, records
from agent.targets import Target, source_id
from pipeline.stages import RealStages, shared_finding

STUB_CATEGORY = "access-control"


def _pause() -> None:
    time.sleep(float(os.environ.get("AMASCA_CONSOLE_STUB_DELAY", "0.05")))


def stub_targets(contract: Path):
    return [Target(case_id="stub-case.faulty", recipe_path=contract.parent / "recipe.stub.json", property_id="P",
                   category=STUB_CATEGORY, source_path=contract, source_id=source_id(contract), contract="C",
                   variant="", seed_finding_id=f"case:{STUB_CATEGORY}:stub-case", kind="case", solc="0.4.26",
                   reviewed=True, review_status="AUTO_VALIDATED")]


class StubStages(RealStages):
    def __init__(self):
        super().__init__(xgb_dir=Path("Z:/amasca-console-stub-no-model"))

    def scan(self, contract, solc, run_dir, seed_targets):
        _pause()
        sid = source_id(contract)
        text = Path(contract).read_text(encoding="utf-8", errors="replace")
        if text.count("{") != text.count("}"):
            return {"status": "failed", "error": "stub compile check: unbalanced braces (the contract does not "
                    "compile)", "scanner": {"mode": "stub"}, "solc": solc, "internal": [], "shared": []}
        if "function" not in text:
            return {"status": "findings", "error": None, "scanner": {"mode": "stub"}, "solc": solc,
                    "internal": [], "shared": []}
        internal, shared = [], []
        for i, (cat, impact) in enumerate(((STUB_CATEGORY, "High"), ("naming-convention", "Informational"))):
            s = shared_finding(source_id=sid, build="build:stub", path=contract.name, function="f()",
                               lines=[2 + i, 3 + i], category=cat, scanner_name="slither", scanner_version="stub",
                               rule_id=f"rule-{cat}", raw_ref=f"scan/slither.stdout.json#/results/detectors/{i}")
            shared.append(s)
            internal.append(records.finding(
                finding_id=s["finding_id"], source_id=sid, build_id="build:stub",
                location={"path": contract.name, "contract": "C", "function": "f()", "lines": [2 + i, 3 + i]},
                category=cat, scanner={"name": "slither", "version": "stub", "check": f"rule-{cat}",
                                       "impact": impact, "confidence": "High"}))
        return {"status": "findings", "error": None, "scanner": {"mode": "stub"}, "solc": solc,
                "internal": internal, "shared": shared}

    def untested(self, run_dir, run_id, plan, targets, artifacts_root):
        for e in plan["entries"]:
            if e["decision"] == "job":
                continue
            code = "UNSUPPORTED_TARGET" if e["decision"] == "unsupported" else "NOT_SCHEDULED"
            res = records.untested_result(attempt_id=f"untested.{e['rank']:03d}", finding_id=e["finding_id"],
                                          reason_code=code)
            p = Path(run_dir) / "pipeline" / "untested" / f"{e['finding_id'].replace(':', '_')}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(res), encoding="utf-8")

    def warmup(self, provider):
        _pause()
        return {"warmed": True, "model": "stub", "loads": [], "unloaded": []}

    def run_job(self, store, job_id, provider, finding, *, run_id, artifacts_root):
        job = store.transition(store.get(job_id), J.RUNNING, "start")
        vdir = Path(artifacts_root) / run_id / "verification"
        results = [("BUILD_ERROR", None, "COMPILATION_FAILED"),
                   ("COMPLETED", "UNCONFIRMED", "NO_VIOLATION_ESTABLISHED")]
        res = None
        for n, (status, verdict, reason) in enumerate(results, start=1):
            _pause()
            res = {"schema_version": "0.1.0-proposal", "attempt_id": f"{job_id}.t{n}",
                   "finding_id": finding["finding_id"], "execution_status": status, "verdict": verdict,
                   "reason_code": reason, "oracle_id": "stub-oracle" if verdict else None,
                   "environment_id": "env:stub", "evidence_manifest_ref": None,
                   "resources": {"wall_time_ms": 5, "tokens": 0, "attempts": n}}
            d = vdir / res["attempt_id"]
            d.mkdir(parents=True, exist_ok=True)
            (d / "attempt_result.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        store.set_outcome(job, {**res, "result_path": None, "label": None,
                                "attempt_ids": [f"{job_id}.t{n}" for n in range(1, len(results) + 1)]})
        store.transition(store.get(job_id), J.DONE, "stub")

    def evidence(self, run_dir, registry_dir):
        _pause()
        return {"counts": {}, "commitments": [], "verification": {"ok": None, "problems": ["stub run: nothing committed"]}}
