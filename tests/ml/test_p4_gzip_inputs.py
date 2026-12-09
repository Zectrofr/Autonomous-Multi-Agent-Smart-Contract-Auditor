"""ml_data reads the committed gzip scan set (.json.gz) and gzip JSON Lines as well as plain files."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path

from triage import ml_data

SCAN_DOC = {"fields": ["source_id", "normalised_sha256", "raw_sha256", "family_id", "split"],
            "rows": [["s1", "n1", "r1", "A", "train"], ["s2", "n2", "r2", "B", "test"]]}
SPLITS_DOC = {"schema": "amasca.p4-splits/v1", "families": {"train": ["A"], "validation": [], "test": ["B"]}}


class GzipInputs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name, doc, gz):
        path = self.d / name
        body = json.dumps(doc).encode("utf-8")
        path.write_bytes(gzip.compress(body) if gz else body)
        return path

    def test_json_and_json_gz_give_the_same_maps(self):
        plain, packed = self._write("scan.json", SCAN_DOC, False), self._write("scan.json.gz", SCAN_DOC, True)
        self.assertEqual(ml_data.load_source_families(ml_data.read_json(packed)), {"s1": "A", "s2": "B"})
        self.assertEqual(ml_data.read_json(plain), ml_data.read_json(packed))
        sp = self._write("splits.json.gz", SPLITS_DOC, True)
        self.assertEqual(ml_data.load_family_splits(ml_data.read_json(sp)), {"A": "train", "B": "test"})

    def test_jsonl_gz(self):
        path = self.d / "rows.jsonl.gz"
        path.write_bytes(gzip.compress(b'{"a": 1}\n\n{"a": 2}\n'))
        self.assertEqual(ml_data.read_jsonl(path), [{"a": 1}, {"a": 2}])

    def test_committed_scan_set_loads(self):
        from data.p4_corpus import SCAN_SET_PATH
        if not SCAN_SET_PATH.is_file():
            self.skipTest("committed scan set not present")
        mapping = ml_data.load_source_families(ml_data.read_json(SCAN_SET_PATH))
        self.assertGreater(len(mapping), 0)


if __name__ == "__main__":
    unittest.main()
