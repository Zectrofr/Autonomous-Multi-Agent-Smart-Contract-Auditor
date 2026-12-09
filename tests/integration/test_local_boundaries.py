import subprocess
import sys
import unittest
from pathlib import Path
from triage.ground_truth import repo_root


class LocalBoundaryTests(unittest.TestCase):
    def test_training_refuses_without_overwriting_scores(self):
        root = repo_root()
        path = root / "triage/scores.csv"
        before = path.read_bytes()
        result = subprocess.run([sys.executable, "-B", "-m", "triage.rank"],
                                cwd=root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Training blocked", result.stdout)
        self.assertEqual(before, path.read_bytes())

    def test_inventory_does_not_overwrite_legacy_report(self):
        root = repo_root()
        path = root / "eval/gap_report.md"
        before = path.read_bytes()
        result = subprocess.run([sys.executable, "-B", "-m", "eval.harness"],
                                cwd=root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn('"eligible_training_labels": 0', result.stdout)
        self.assertEqual(before, path.read_bytes())

    def test_dashboard_cannot_regenerate_invalid_claims(self):
        root = repo_root()
        path = root / "dashboard/index.html"
        before = path.read_bytes()
        result = subprocess.run([sys.executable, "-B", "dashboard/build.py"],
                                cwd=root, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Legacy dashboard disabled", result.stderr)
        self.assertEqual(before, path.read_bytes())
        # the committed page is the earlier standalone dashboard; the disabled build leaves it as is
        self.assertIn(b"<title>Autonomous Smart Contract Auditor</title>", before)
