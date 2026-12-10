import json
import tempfile
import unittest
from pathlib import Path

from eval.pilot_reconciliation import digest, verify_files
from eval.verify_pilot_results import verify


class PilotEvidence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.plan = self.directory / "plan.jsonl"
        self.results = self.directory / "results.jsonl"
        self.unit = dict(origin="example", unit_id="one", sha256="source")
        self.plan.write_text(json.dumps(self.unit))
        self.outcome = dict(origin="example", unit_id="one", source_sha256="source",
                            plan_sha256=digest(self.plan), status="unsupported_compiler",
                            label=None, findings=None)

    def check(self, *outcomes):
        self.results.write_text("\n".join(json.dumps(row) for row in outcomes))
        return verify(self.plan, self.results, self.directory)

    def test_duplicate_project_key(self):
        self.plan.write_text("\n".join([json.dumps(self.unit)] * 2))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.check(self.outcome)

    def test_missing_stage(self):
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.check()

    def test_unreached_scan_is_explicit(self):
        self.assertEqual(self.check(self.outcome), 1)

    def test_failed_or_unknown_attempt_cannot_be_negative(self):
        for status in ("compilation_failure", "timeout", "unknown", "unsupported_compiler"):
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "unlabeled"):
                self.check(dict(self.outcome, status=status, label=False))

    def test_mismatched_evidence_and_source(self):
        with self.assertRaisesRegex(ValueError, "Evidence mismatch"):
            verify_files(self.directory, {self.plan.name: "wrong"})
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.check(dict(self.outcome, source_sha256="different"))
