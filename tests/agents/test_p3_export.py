"""evidence.export: one AttemptResult per line + a sidecar index, no labels (B-evidence)."""

import json
import tempfile
import unittest
from pathlib import Path

from agent.records import ATTEMPT_RESULT_FIELDS
from agent.targets import load_targets
from evidence.export import export_run


def _result(attempt_id, finding_id, verdict, status, reason, case_id=None, valid=True):
    return {
        "schema_version": "0.1.0-proposal", "attempt_id": attempt_id, "finding_id": finding_id,
        "execution_status": status, "verdict": verdict, "reason_code": reason,
        "oracle_id": "ORACLE@sha256:" + "0" * 64, "environment_id": "env:sha256:" + "0" * 64,
        "evidence_manifest_ref": {"path": f"artifacts/x/{attempt_id}/manifest.json",
                                  "sha256": "1" * 64, "valid": valid, "errors": []},
        "resources": {"wall_time_ms": 10, "tokens": 5, "attempts": 1},
    }


class ExportShape(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.case = next(t for t in load_targets() if t.kind == "case")
        rows = [
            {"rank": 1, "finding_id": "fixture:reentrancy:Vault.withdraw", "decision": "job",
             "case_id": "reentrancy-faulty",
             "outcome": _result("a1", "reentrancy-faulty", "CONFIRMED", "COMPLETED",
                                "PROPERTY_VIOLATION_REPLAYED", valid=True)},
            {"rank": 2, "finding_id": self.case.case_id + ":f", "decision": "job",
             "case_id": self.case.case_id,
             "outcome": _result("a2", self.case.case_id + ":f", "UNCONFIRMED", "COMPLETED",
                                "NO_VIOLATION_ESTABLISHED")},
            {"rank": 3, "finding_id": "x:unsupported", "decision": "unsupported", "case_id": None,
             "outcome": _result("u3", "x:unsupported", None, "NOT_TESTED", "UNSUPPORTED_TARGET", valid=None)},
        ]
        (self.root / "r1" / "pipeline").mkdir(parents=True)
        (self.root / "r1" / "pipeline" / "summary.json").write_text(
            json.dumps({"rows": rows}), encoding="utf-8")

    def test_jsonl_has_exactly_the_shared_fields_and_no_labels(self):
        out = export_run("r1", self.root)
        lines = [json.loads(l) for l in Path(out["attempts_jsonl"]).read_text().splitlines()]
        self.assertEqual(out["count"], 3)
        for rec in lines:
            self.assertEqual(tuple(rec), ATTEMPT_RESULT_FIELDS)        # exact fields, in order
            for banned in ("label", "label_value", "label_source", "is_vulnerable", "review_status"):
                self.assertNotIn(banned, rec)

    def test_unconfirmed_and_not_tested_pass_through_untouched(self):
        out = export_run("r1", self.root)
        recs = {json.loads(l)["attempt_id"]: json.loads(l)
                for l in Path(out["attempts_jsonl"]).read_text().splitlines()}
        self.assertEqual(recs["a2"]["verdict"], "UNCONFIRMED")         # not flipped to a negative
        self.assertEqual(recs["a2"]["reason_code"], "NO_VIOLATION_ESTABLISHED")
        self.assertIsNone(recs["u3"]["verdict"])
        self.assertEqual(recs["u3"]["execution_status"], "NOT_TESTED")

    def test_sidecar_index_carries_case_family_review_and_manifest(self):
        out = export_run("r1", self.root)
        idx = json.loads(Path(out["index"]).read_text())
        by = {a["attempt_id"]: a for a in idx["attempts"]}
        self.assertEqual(by["a1"]["recipe_review_status"], "n/a (fixture)")
        self.assertEqual(by["a2"]["recipe_review_status"], "UNREVIEWED")
        self.assertEqual(by["a2"]["case_id"], self.case.case_id)
        self.assertEqual(by["a2"]["family_id"], self.case.family_id)
        self.assertTrue(by["a1"]["manifest_path"].endswith("manifest.json"))
        self.assertTrue(by["a1"]["manifest_valid"])
        self.assertIsNone(by["u3"]["manifest_valid"])


if __name__ == "__main__":
    unittest.main()
