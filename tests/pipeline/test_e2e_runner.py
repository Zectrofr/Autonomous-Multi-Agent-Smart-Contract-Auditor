"""pipeline.run wiring with a stub for every heavy stage (no Docker, no LLM).

Run: python -m unittest discover -s tests/pipeline -v
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent import jobs as J, records  # noqa: E402
from agent.targets import Target, source_id  # noqa: E402
from pipeline import run as R  # noqa: E402
from pipeline.stages import FALLBACK_MODEL_ID, RealStages, shared_finding  # noqa: E402
from schemas.proposal_validation import validate_proposal  # noqa: E402

SRC = "pragma solidity ^0.4.24;\ncontract C { address owner; function f() public { owner = msg.sender; } }\n"


class StubStages(RealStages):
    """Real features / rank / export; stubbed scan, untested markers, jobs and registry."""

    def __init__(self, *, job_errors=None, scan_error=None, scanner_status="findings", findings=None):
        super().__init__(xgb_dir=Path("Z:/no-such-model-dir"))
        self.calls = []
        self.job_errors = job_errors or {}
        self.scan_error = scan_error
        self.scanner_status = scanner_status
        self.spec = findings or []

    def scan(self, contract, solc, run_dir, seed_targets):
        self.calls.append("scan")
        if self.scan_error:
            raise self.scan_error
        sid = source_id(contract)
        internal, shared = [], []
        if self.scanner_status == "findings":
            for i, (cat, impact, conf) in enumerate(self.spec):
                s = shared_finding(source_id=sid, build="build:x", path="c.sol", function="f()", lines=[2, 2],
                                   category=cat, scanner_name="slither", scanner_version="0.11.6",
                                   rule_id=f"rule-{cat}", raw_ref=f"scan/slither.stdout.json#/results/detectors/{i}")
                shared.append(s)
                internal.append(records.finding(
                    finding_id=s["finding_id"], source_id=sid, build_id="build:x",
                    location={"path": "c.sol", "contract": "C", "function": "f()", "lines": [2, 2]},
                    category=cat, scanner={"name": "slither", "version": "0.11.6", "check": f"rule-{cat}",
                                           "impact": impact, "confidence": conf}))
        return {"status": self.scanner_status, "error": None if self.scanner_status == "findings" else "stub",
                "scanner": {"mode": "stub"}, "solc": solc, "internal": internal, "shared": shared}

    def features(self, shared, meta):
        self.calls.append("features")
        return super().features(shared, meta)

    def rank(self, shared, meta, features):
        self.calls.append("rank")
        return super().rank(shared, meta, features)

    def untested(self, run_dir, run_id, plan, targets, artifacts_root):
        self.calls.append("untested")
        for e in plan["entries"]:
            if e["decision"] == "job":
                continue
            code = "UNSUPPORTED_TARGET" if e["decision"] == "unsupported" else "NOT_SCHEDULED"
            res = records.untested_result(attempt_id=f"untested.{e['rank']:03d}", finding_id=e["finding_id"],
                                          reason_code=code)
            p = run_dir / "pipeline" / "untested" / f"{e['finding_id'].replace(':', '_')}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(res), encoding="utf-8")

    def run_job(self, store, job_id, provider, finding, *, run_id, artifacts_root):
        self.calls.append(f"job:{job_id}")
        err = self.job_errors.get(finding["category"])
        if err:
            raise err
        job = store.transition(store.get(job_id), J.RUNNING, "start")
        res = {"schema_version": "0.1.0-proposal", "attempt_id": f"{job_id}.t1", "finding_id": finding["finding_id"],
               "execution_status": "COMPLETED", "verdict": "UNCONFIRMED", "reason_code": "NO_VIOLATION_ESTABLISHED",
               "oracle_id": "stub-oracle", "environment_id": "env:stub", "evidence_manifest_ref": None,
               "resources": {"wall_time_ms": 5, "tokens": 0, "attempts": 1}}
        store.set_outcome(job, {**res, "result_path": None, "label": None, "attempt_ids": [res["attempt_id"]]})
        store.transition(store.get(job_id), J.DONE, "stub")

    def evidence(self, run_dir, registry_dir):
        self.calls.append("evidence")
        return {"counts": {}, "commitments": [], "verification": {"ok": None, "problems": []}}

    def export(self, run_id, artifacts_root):
        self.calls.append("export")
        return super().export(run_id, artifacts_root)


def _target(contract: Path, case: str, cat: str) -> Target:
    return Target(case_id=case, recipe_path=contract.parent / f"recipe.{case}.json", property_id="P", category=cat,
                  source_path=contract, source_id=source_id(contract), contract="C", variant="",
                  seed_finding_id=f"case:{cat}:{case}", kind="case", solc="0.4.26", reviewed=True,
                  review_status="AUTO_VALIDATED")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.contract = self.dir / "c.sol"
        self.contract.write_bytes(SRC.encode())
        self.root = self.dir / "artifacts"

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, stages, targets, top_k=5, run_id="t1"):
        return R.run(self.contract, run_id=run_id, top_k=top_k, provider=None, stages=stages,
                     artifacts_root=self.root, targets=targets, budget={"max_tries": 2, "time_s": 10})

    def lines(self, rel):
        return [json.loads(x) for x in (self.root / "t1" / rel).read_text(encoding="utf-8").splitlines()]


class Wiring(Base):
    def test_stage_order_and_records(self):
        st = StubStages(findings=[("access-control", "High", "High"), ("naming", "Informational", "High")])
        rep = self.go(st, [_target(self.contract, "k1", "access-control")])
        self.assertEqual([s["stage"] for s in rep["stages"]], list(R.STAGES))
        self.assertTrue(all(s["status"] == "ok" for s in rep["stages"]), rep["stages"])
        self.assertEqual(st.calls, ["scan", "features", "rank", "untested", "job:job-001-k1", "evidence", "export"])
        for f in self.lines("scan/findings.shared.jsonl"):
            validate_proposal("Finding", f)
        cands = self.lines("ranking/candidates.shared.jsonl")
        self.assertEqual([c["rank"] for c in cands], [1, 2])
        for c in cands:
            validate_proposal("RankedCandidate", c)
        attempts = self.lines("export/attempts.jsonl")
        self.assertEqual(len(attempts), 2)
        for a in attempts:
            validate_proposal("AttemptResult", a)
        self.assertTrue(all(a["schema_ok"] for a in rep["attempt_result_schema"]))
        self.assertTrue((self.root / "t1" / "report.md").is_file())
        self.assertTrue((self.root / "t1" / "export" / "index.json").is_file())
        self.assertEqual(set(rep["stage_ms"]), set(R.STAGES))

    def test_top_k_budget_spent_only_on_testable_findings(self):
        cats = ["access-control", "reentrancy", "x3"]
        st = StubStages(findings=[(c, "High", "High") for c in cats] + [("naming", "High", "High")])
        rep = self.go(st, [_target(self.contract, f"k{i}", c) for i, c in enumerate(cats)], top_k=2)
        dec = {r["category"]: r["decision"] for r in rep["rows"]}
        self.assertEqual(sorted(d for d in dec.values()), ["job", "job", "not_scheduled", "unsupported"])
        self.assertEqual(dec["naming"], "unsupported")
        ns = [r for r in rep["rows"] if r["decision"] == "not_scheduled"][0]
        self.assertIn("top-k", ns["note"])
        self.assertEqual(ns["outcome"]["verdict"], None)
        self.assertEqual(len([c for c in st.calls if c.startswith("job:")]), 2)
        budgets = {c["finding_id"]: c["budget"] for c in self.lines("ranking/candidates.shared.jsonl")}
        self.assertEqual(sum(1 for b in budgets.values() if b["attempts"] > 0), 2)

    def test_fallback_ranker_is_named(self):
        st = StubStages(findings=[("access-control", "Low", "High"), ("reentrancy", "High", "Medium")])
        rep = self.go(st, [])
        self.assertEqual(rep["ranker"]["kind"], "fallback-baseline")
        self.assertEqual(rep["ranker"]["model_id"], FALLBACK_MODEL_ID)
        self.assertIn("not a trained model", rep["ranker"]["note"])
        cands = self.lines("ranking/candidates.shared.jsonl")
        self.assertTrue(all(c["model_id"] == FALLBACK_MODEL_ID for c in cands))
        self.assertEqual(rep["rows"][0]["category"], "reentrancy")     # High impact first
        self.assertIn("fallback-baseline", (self.root / "t1" / "report.md").read_text(encoding="utf-8"))


class Unknowns(Base):
    def test_failed_and_timed_out_jobs_are_unknown_not_negative(self):
        st = StubStages(findings=[("access-control", "High", "High"), ("reentrancy", "High", "High")],
                        job_errors={"access-control": TimeoutError("stub budget"),
                                    "reentrancy": RuntimeError("docker went away")})
        rep = self.go(st, [_target(self.contract, "k1", "access-control"), _target(self.contract, "k2", "reentrancy")])
        by = {a["finding_id"]: a for a in self.lines("export/attempts.jsonl")}
        self.assertEqual(len(by), 2)
        stat = sorted((a["execution_status"], a["reason_code"], a["verdict"]) for a in by.values())
        self.assertEqual(stat, [("INFRA_ERROR", "ENVIRONMENT_FAILURE", None), ("TIMEOUT", "TIME_BUDGET_EXCEEDED", None)])
        for a in by.values():
            validate_proposal("AttemptResult", a)
        for row in rep["rows"]:
            self.assertIsNone(row["outcome"]["verdict"])
            self.assertTrue(row["outcome"]["label"].startswith("unknown"), row["outcome"])
            self.assertEqual(row["job_state"], "FAILED")

    def test_scan_stage_crash_skips_downstream(self):
        st = StubStages(scan_error=RuntimeError("compiler exploded"))
        rep = self.go(st, [])
        status = {s["stage"]: s["status"] for s in rep["stages"]}
        self.assertEqual(status["scan"], "failed")
        for name in ("features", "rank", "select", "agent", "evidence", "export"):
            self.assertEqual(status[name], "skipped", name)
        self.assertEqual(status["report"], "ok")
        self.assertEqual(rep["rows"], [])
        self.assertIn("unknown", [s for s in rep["stages"] if s["stage"] == "scan"][0]["note"])
        self.assertEqual(st.calls, ["scan"])

    def test_scanner_failure_is_unknown_and_not_zero_findings(self):
        st = StubStages(scanner_status="timeout")
        rep = self.go(st, [])
        scan = [s for s in rep["stages"] if s["stage"] == "scan"][0]
        self.assertEqual(scan["scanner_status"], "timeout")
        self.assertIn("unknown", scan["note"])
        self.assertEqual(rep["rows"], [])

    def test_existing_run_id_is_refused(self):
        st = StubStages(findings=[("naming", "Low", "Low")])
        self.go(st, [])
        with self.assertRaises(FileExistsError):
            self.go(StubStages(findings=[]), [])


if __name__ == "__main__":
    unittest.main()
