import json
import tempfile
import unittest
from pathlib import Path
from data.corpus_inventory import inventory


class InventoryTests(unittest.TestCase):
    def test_injection_log_must_support_reported_lines(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "x.sol").write_bytes(b"line1\nline2\nline3\n")
            annotation = {"contract": "x", "origin": "fixture", "bug_type": "test",
                          "bug_lines": [1, 2], "injections": [{"loc": 1, "length": 2}]}
            path = root / "x.labels.json"
            path.write_text(json.dumps(annotation))
            row = inventory(root)["records"][0]
            self.assertEqual((row["benchmark_category"], row["injection_count"]), ("test", 1))
            for start, length in [(2, 2), (3, 2), (0, 2), (1, True)]:
                annotation["injections"] = [{"loc": start, "length": length}]
                path.write_text(json.dumps(annotation))
                row = inventory(root)["records"][0]
                self.assertEqual(row["annotation_status"], "invalid")
                self.assertIsNone(row["injection_count"])

    def test_duplicates_and_invalid_annotations_remain_visible(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.sol").write_bytes(b"contract A {}\r\n")
            (root / "b.sol").write_bytes(b"contract A {}\n")
            (root / "c.sol").write_bytes(b"contract C {}\n")
            note = root / "b.labels.json"
            note.write_text(json.dumps({"contract": "b", "origin": "fixture", "bug_lines": [2]}))
            report = inventory(root)
            self.assertEqual(report["source_files"], 3)
            self.assertEqual(report["distinct_normalized_sources"], 2)
            self.assertEqual(report["duplicate_groups"], [["a.sol", "b.sol"]])
            self.assertEqual(report["annotation_counts"], {"missing": 2, "invalid": 1})
            note.write_text(json.dumps({"contract": "b", "origin": "fixture", "bug_lines": [1, 1]}))
            report = inventory(root)
            self.assertEqual(report["records"][1]["annotated_line_count"], 1)
            self.assertEqual(report, inventory(root))
