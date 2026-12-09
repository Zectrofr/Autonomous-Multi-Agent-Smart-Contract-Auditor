import json
import tempfile
import unittest
from pathlib import Path
from auditor.scan import is_true_positive, write_fp_report
from triage.ground_truth import annotation_overlap, load_bug_lines, solidifi_truth


class AnnotationTests(unittest.TestCase):
    def test_overlap_and_non_overlap_do_not_supply_truth(self):
        annotations = {"x": {10}}
        for contract, line in [("x", 10), ("x", 11), ("x", 0), ("missing", 10)]:
            self.assertIsNone(solidifi_truth(contract, line, annotations))
        self.assertTrue(annotation_overlap("x", 10, annotations))
        self.assertFalse(annotation_overlap("x", 11, annotations))
        self.assertIsNone(annotation_overlap("missing", 10, annotations))

    def test_malformed_annotations_warn_and_are_not_negative(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "valid.labels.json").write_text(json.dumps({"bug_lines": [1, 2]}))
            (root / "bad.labels.json").write_text(json.dumps({"bug_lines": [True, 2.5]}))
            with self.assertWarns(UserWarning):
                self.assertEqual(load_bug_lines(root), {"valid": {1, 2}})

    def test_scanner_report_is_coverage_not_fpr(self):
        rows = [{"detector_id": "naming"}, {"detector_id": "reentrancy"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.md"
            counts = write_fp_report(rows, [True, False], ["x"], [("y", "timeout")],
                                     2, path, {"x": "0.5.17"}, {"x": (20, 1)})
            self.assertEqual(counts["unlabeled"], 2)
            self.assertNotIn("fp", counts)
            self.assertIn("precision: unavailable", path.read_text())
            self.assertIn("timeout", path.read_text())
            with self.assertRaises(ValueError):
                write_fp_report(rows, [], [], [], 0, path, {}, {})
        self.assertFalse(is_true_positive(0, [1]))
