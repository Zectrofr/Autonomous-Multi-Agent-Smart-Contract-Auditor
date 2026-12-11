import unittest

from data.p4_funnel import funnel, to_markdown


def idx(sid, split, major):
    return {"source_id": sid, "split": split, "solc_major": major}


class FunnelTest(unittest.TestCase):
    def setUp(self):
        self.index = [idx("a", "train", "0.8"), idx("b", "train", "0.4"), idx("c", "test", "0.8"),
                      idx("d", "test", None), idx("e", "validation", "0.8")]
        self.scan = ["a", "b", "c", "d"]
        self.results = [
            # the results.jsonl split is stale and must be ignored
            {"source_id": "a", "status": "scanned", "findings_count": 3, "split": "test"},
            {"source_id": "b", "status": "compile_failed", "findings_count": None},
            {"source_id": "c", "status": "scan_failed", "findings_count": None},
            {"source_id": "d", "status": "scanned", "findings_count": 0},
        ]

    def test_counts(self):
        f = funnel(self.index, self.scan, self.results)
        self.assertEqual(f["total"], {"inventory": 5, "scan_set": 4, "compiled": 3, "scanned": 2,
                                      "sources_with_findings": 1, "findings": 3})
        self.assertEqual(f["split"]["train"]["findings"], 3)
        self.assertEqual(f["split"]["test"]["compiled"], 2)
        self.assertEqual(f["split"]["validation"]["scan_set"], 0)
        self.assertEqual(f["solc_major"]["unknown"]["scanned"], 1)
        self.assertEqual(f["solc_major"]["0.4"]["compiled"], 0)
        self.assertEqual(f["statuses"], {"compile_failed": 1, "scan_failed": 1, "scanned": 2})
        self.assertEqual(f["scan_set_without_result"], 0)
        md = to_markdown(f)
        self.assertIn("| **total** | 5 | 4 | 3 | 2 | 1 | 3 | 75.0 % | 50.0 % | 1.5 |", md)

    def test_missing_result_is_counted_not_negative(self):
        f = funnel(self.index, self.scan, self.results[:2])
        self.assertEqual(f["scan_set_without_result"], 2)
        self.assertEqual(f["total"]["compiled"], 1)

    def test_rejects_duplicates_and_unknown_ids(self):
        with self.assertRaises(ValueError):
            funnel(self.index, self.scan, self.results + [self.results[0]])
        with self.assertRaises(ValueError):
            funnel(self.index, self.scan, [{"source_id": "e", "status": "scanned"}])
        with self.assertRaises(ValueError):
            funnel(self.index, ["zz"], [])


if __name__ == "__main__":
    unittest.main()
