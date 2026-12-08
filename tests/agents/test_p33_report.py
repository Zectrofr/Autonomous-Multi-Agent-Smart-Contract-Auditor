"""P3.3 gate: report, local AuditRegistry commitment, altered-artifact mismatch, supersession.

Run: AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/agents -v
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from support import gate, harmless_answer, takeover_answer

from agent.demo import run_demo
from agent.providers import MockProvider
from agent.report import verify_run
from contracts.registry import SIG_COMMIT, SIG_REVOKE, LocalRegistry, receipt_ok


def _mock():
    def by_property(system, user):
        return takeover_answer() if "OWNER-INTEGRITY-01" in user else harmless_answer("VAULT-HONEST-SOLVENCY-01")
    return MockProvider([by_property] * 8)


def _demo(root, reg, run_id):
    return run_demo(run_id, _mock(), artifacts_root=root, registry_dir=reg, max_jobs=2,
                    budget={"max_tries": 1}, use_scanner=False, use_cases=False)


@gate
class ReportAndRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="amasca-p33-"))
        cls.root, cls.reg = cls.tmp / "artifacts", cls.tmp / "registry"
        cls.first = _demo(cls.root, cls.reg, "run-a")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def copy_run(self, name):
        dst = self.root / name
        shutil.copytree(self.root / "run-a", dst)
        return dst

    def test_fresh_run_is_traceable_and_verifies(self):
        v = self.first["verification"]
        self.assertTrue(v["ok"], v["problems"])
        self.assertEqual(len(self.first["commitments"]), 2)
        rep = self.first["report"]
        tested = [e for e in rep["entries"] if e["evidence"]]
        self.assertEqual({e["verdict"]["verdict"] for e in tested}, {"CONFIRMED", "UNCONFIRMED"})
        for e in tested:
            self.assertIn("not a verdict", e["prediction"]["kind"])
            self.assertTrue(e["target"]["target_id"].startswith("sha256:"))
            self.assertTrue(e["evidence"]["replay_command"])
        untested = [e for e in rep["entries"] if not e["evidence"]]
        self.assertEqual(len(untested), 2)
        self.assertTrue(all(e["verdict"]["verdict"] is None for e in untested))
        self.assertTrue(all(e["verdict"]["execution_status"] == "NOT_TESTED" for e in untested))
        md = (self.root / "run-a" / "report" / "report.md").read_text(encoding="utf-8")
        self.assertIn("not verdicts", md)

    def test_changed_evidence_file_fails(self):
        run = self.copy_run("alt-evidence")
        obs = next(run.glob("verification/*/route_b/run-1/observations.json"))
        obs.write_text(obs.read_text(encoding="utf-8").replace("1", "2", 1), encoding="utf-8")
        v = verify_run(run, self.reg)
        self.assertFalse(v["ok"])
        self.assertTrue(any("no longer validates" in p for p in v["problems"]), v["problems"])

    def test_changed_manifest_fails(self):
        run = self.copy_run("alt-manifest")
        m = next(run.glob("verification/*.t1/manifest.json"))
        m.write_bytes(m.read_bytes() + b"\n")
        v = verify_run(run, self.reg)
        self.assertFalse(v["ok"])
        self.assertTrue(any("manifest hash" in p for p in v["problems"]), v["problems"])

    def test_changed_report_verdict_fails(self):
        run = self.copy_run("alt-report")
        p = run / "report" / "report.json"
        rep = json.loads(p.read_text(encoding="utf-8"))
        for e in rep["entries"]:
            if e["verdict"]["verdict"] == "UNCONFIRMED":
                e["verdict"]["verdict"] = "CONFIRMED"
        p.write_text(json.dumps(rep), encoding="utf-8")
        v = verify_run(run, self.reg)
        self.assertFalse(v["ok"])
        self.assertTrue(any("report entry hash" in p for p in v["problems"]), v["problems"])

    def test_missing_manifest_fails(self):
        run = self.copy_run("alt-missing")
        next(run.glob("verification/*.t1/manifest.json")).unlink()
        self.assertFalse(verify_run(run, self.reg)["ok"])

    def test_supersession(self):
        second = _demo(self.root, self.reg, "run-b")
        self.assertTrue(second["verification"]["ok"], second["verification"]["problems"])
        old = {c["target_id"]: c["record_id"] for c in self.first["commitments"]}
        for c in second["commitments"]:
            self.assertEqual(c["supersedes"], old[c["target_id"]])   # same scoped target, explicit link
        v = verify_run(self.root / "run-a", self.reg)               # old evidence still matches its record
        self.assertTrue(v["ok"], v["problems"])
        self.assertTrue(all(r["superseded_by"] > 0 for r in v["records"]))


@gate
class RegistryRules(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="amasca-reg-"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_authorization_append_only_and_revocation(self):
        h = lambda c: "0x" + c * 64  # noqa: E731
        with LocalRegistry(self.dir) as reg:
            outsider = "outsider"   # a keystore key the registry never authorised
            r = reg.raw_send(outsider, SIG_COMMIT, h("a"), h("b"), h("c"), h("d"), 1, 0)
            self.assertFalse(receipt_ok(r), "non-issuer commit must revert")
            rid, _ = reg.commit(target_id=h("a"), runtime_code_hash=h("b"), manifest_hash=h("c"),
                                report_hash=h("d"), verdict="CONFIRMED")
            # a second record for the same target must name the current latest record
            r = reg.raw_send(reg.issuer_name, SIG_COMMIT, h("a"), h("b"), h("e"), h("d"), 2, 0)
            self.assertFalse(receipt_ok(r), "silent replacement must revert")
            self.assertFalse(receipt_ok(reg.raw_send(outsider, SIG_REVOKE, rid, h("f"))))
            reg.revoke(rid, h("f"))
            rec = reg.get(rid)
            self.assertTrue(rec["revoked"])
            self.assertEqual(rec["manifest_hash"], "sha256:" + "c" * 64)    # content unchanged
            self.assertFalse(receipt_ok(reg.raw_send(reg.issuer_name, SIG_REVOKE, rid, h("f"))))
            self.assertEqual(reg.count(), 1)


if __name__ == "__main__":
    unittest.main()
