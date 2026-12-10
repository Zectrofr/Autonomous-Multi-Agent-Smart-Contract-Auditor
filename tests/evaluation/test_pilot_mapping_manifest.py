import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from eval.pilot_mapping_manifest import BASE, read_evidence, trace


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan = self.root / "review"
        self.evidence = self.root / "historical"
        self.docs = self.plan / "docs/member2"
        self.docs.mkdir(parents=True)
        self.row = dict(unit_id="unit", origin="origin", sha256="recorded",
                        source="upstream/a.sol", revision="benchmark", strata=["test"])
        self.outcome = dict(unit_id="unit", origin="origin", source_sha256="recorded",
                            status="compilation_failure", label=None)
        self.write("pilot-plan.jsonl", [self.row])
        self.write("pilot-outcomes.jsonl", [self.outcome])

    def write(self, name, rows):
        (self.docs / name).write_text("\n".join(json.dumps(r) for r in rows))

    def test_cli_with_separate_roots_preserves_failed_row(self):
        directory = self.evidence / BASE
        directory.mkdir(parents=True)
        (directory / "sources.json").write_text(json.dumps([dict(self.row, source_origin="https://example.test")]))
        output = self.root / "mapping.jsonl"
        subprocess.run([sys.executable, "-B", "-m", "eval.pilot_mapping_manifest",
                        str(self.plan), str(self.evidence), str(output)], check=True)
        rows = [json.loads(s) for s in output.read_text().splitlines()]
        self.assertEqual([r["unit_id"] for r in rows], ["unit"])
        self.assertEqual(rows[0]["scan_outcome"], self.outcome)
        self.assertEqual(rows[0]["source_evidence"]["status"], "file_missing")
        self.assertEqual(rows[0]["upstream_evidence_location"], "https://example.test")

    def test_missing_plan_is_error(self):
        (self.docs / "pilot-plan.jsonl").unlink()
        with self.assertRaises(FileNotFoundError):
            trace(self.plan, self.evidence)

    def test_duplicate_plan_id_is_error(self):
        self.write("pilot-plan.jsonl", [self.row, self.row])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            trace(self.plan, self.evidence)

    def test_denied_read_is_explicit(self):
        with patch.object(Path, "read_bytes", side_effect=PermissionError):
            raw, evidence = read_evidence(self.evidence, BASE / "sources.json")
        self.assertIsNone(raw)
        self.assertEqual(evidence["status"], "access_denied")

    def test_missing_inventory_keeps_row(self):
        rows = trace(self.plan, self.evidence)
        self.assertEqual(len(rows), 1)
        self.assertIn("inventory row", rows[0]["missing_fields"])
        self.assertEqual(rows[0]["eligibility"], "unresolved")
