"""P4.3b benchmark labels: matching rule, unmatched handling, validation, family leak check."""
import json
import unittest
from pathlib import Path

from data import p4_bench_labels as B
from data import p4_corpus as P
from schemas.proposal_validation import validate_proposal


def finding(rule, start, end, fid="f1"):
    return {"schema_version": "0.1.0-proposal", "finding_id": fid, "source_id": "src-1", "build_id": "b-1",
            "location": {"path": "src-1.sol", "function": None, "start_line": start, "end_line": end},
            "category": "SWC-107",
            "scanner": [{"name": "slither", "version": "0.11.6", "rule_id": rule, "raw_record_ref": "raw#1"}]}


RE_ANN = [{"type": "Re-entrancy", "first": 22, "last": 29, "ref": "solidifi@x:BugLog_1.csv#row=1"}]


class Matching(unittest.TestCase):
    def test_buglog_ranges_are_inclusive(self):
        log = "loc,length,bug type,approach\n22,8,Re+AC0-erntrancy,code snippet injection\n81,1,x,y\n,,,\n"
        self.assertEqual(B.parse_buglog(log), [(22, 29), (81, 81)])

    def test_mapped_detector_and_overlapping_lines_is_positive(self):
        for s, e in ((25, 25), (20, 22), (29, 40), (22, 29)):
            m = B.match_finding(finding("reentrancy-eth", s, e), "solidifi", RE_ANN, ["Re-entrancy"])
            self.assertEqual(m["label_value"], "POSITIVE", (s, e))
            self.assertEqual(m["property"], "solidifi:Re-entrancy")
            self.assertEqual(m["refs"], ["solidifi@x:BugLog_1.csv#row=1"])

    def test_lines_outside_the_range_are_unmatched(self):
        for s, e in ((10, 21), (30, 31)):
            m = B.match_finding(finding("reentrancy-eth", s, e), "solidifi", RE_ANN, ["Re-entrancy"])
            self.assertEqual(m["label_value"], "BENCHMARK_UNMATCHED")
            self.assertEqual(m["property"], "solidifi:unmatched:Re-entrancy")   # detector of an annotated type

    def test_unmapped_detector_on_the_lines_is_unmatched_outside_types(self):
        m = B.match_finding(finding("naming-convention", 23, 23), "solidifi", RE_ANN, ["Re-entrancy"])
        self.assertEqual(m["label_value"], "BENCHMARK_UNMATCHED")
        self.assertTrue(m["property"].endswith(":unmatched:outside-annotated-types"))
        m = B.match_finding(finding("timestamp", 23, 23), "solidifi", RE_ANN, ["Re-entrancy"])
        self.assertTrue(m["property"].endswith(":unmatched:outside-annotated-types"))

    def test_finding_without_line_span_gets_no_label(self):
        self.assertIsNone(B.match_finding(finding("reentrancy-eth", None, None), "solidifi", RE_ANN, ["Re-entrancy"]))

    def test_types_without_a_slither_detector_never_match(self):
        ann = [{"type": "TOD", "first": 1, "last": 100, "ref": "r"}, {"type": "Overflow-Underflow", "first": 1,
                                                                       "last": 100, "ref": "r2"}]
        for rule in ("reentrancy-eth", "timestamp", "tx-origin", "arbitrary-send-eth"):
            m = B.match_finding(finding(rule, 5, 5), "solidifi", ann, ["TOD", "Overflow-Underflow"])
            self.assertEqual(m["label_value"], "BENCHMARK_UNMATCHED")

    def test_curated_single_line_inside_a_function_span(self):
        ann = [{"type": "reentrancy", "first": 54, "last": 54, "ref": "c#/0/vulnerabilities/0"}]
        m = B.match_finding(finding("reentrancy-eth", 50, 60), "smartbugs-curated", ann, ["reentrancy"])
        self.assertEqual(m["label_value"], "POSITIVE")
        m = B.match_finding(finding("reentrancy-eth", 55, 60), "smartbugs-curated", ann, ["reentrancy"])
        self.assertEqual(m["label_value"], "BENCHMARK_UNMATCHED")

    def test_line_map_follows_equal_blocks_only(self):
        ann = "a\nb\n// <yes> <report> REENTRANCY\nc\nd\n"
        scanned = "a\nb\nc\nd\n"
        lm = B.line_map(ann, scanned)
        self.assertEqual(lm, {1: 1, 2: 2, 4: 3, 5: 4})
        entry = {"text": ann, "annotations": [{"type": "t", "first": 3, "last": 4, "ref": "r"},
                                              {"type": "t", "first": 3, "last": 3, "ref": "r2"}]}
        mapped, dropped = B.map_annotations(entry, scanned)
        self.assertEqual([(a["first"], a["last"]) for a in mapped], [(3, 3)])
        self.assertEqual(dropped, 2)
        self.assertEqual(B.line_map(scanned, scanned), {1: 1, 2: 2, 3: 3, 4: 4})


class Records(unittest.TestCase):
    def label(self, value, kind="BENCHMARK_ADJUDICATION"):
        m = {"label_value": value, "refs": ["r"], "property": "solidifi:Re-entrancy"}
        lab = B.make_label(finding("reentrancy-eth", 1, 2), m, "solidifi", "rev", "2026-12-10T00:00:00+00:00")
        lab["label_source"]["kind"] = kind
        return lab

    def test_positive_passes_the_proposal_validator(self):
        lab = self.label("POSITIVE")
        validate_proposal("ReviewedLabel", lab)
        B.validate_label(lab)
        self.assertEqual(set(lab), {"schema_version", "label_id", "finding_id", "attempt_ids", "label_value",
                                    "label_source", "scope", "review_status"})

    def test_unmatched_needs_the_local_validator(self):
        lab = self.label("BENCHMARK_UNMATCHED")
        with self.assertRaises(ValueError):
            validate_proposal("ReviewedLabel", lab)        # pending schema extension
        B.validate_label(lab)
        with self.assertRaises(ValueError):
            B.validate_label(self.label("BENCHMARK_UNMATCHED", kind="EXECUTION_REVIEW"))
        bad = self.label("BENCHMARK_UNMATCHED")
        bad["extra"] = 1
        with self.assertRaises(ValueError):
            B.validate_label(bad)

    def test_no_negative_scope_from_benchmarks(self):
        self.assertNotIn("NEGATIVE_SCOPE", B.LABEL_VALUES)

    def test_label_id_is_deterministic(self):
        self.assertEqual(B.label_id("f", "solidifi", "r"), B.label_id("f", "solidifi", "r"))
        self.assertNotEqual(B.label_id("f", "solidifi", "r"), B.label_id("g", "solidifi", "r"))


class FamilyLeak(unittest.TestCase):
    def test_solidifi_is_not_forced_but_curated_and_cases_are(self):
        self.assertEqual(set(P.FORCED_TEST), {"smartbugs-curated", "amasca-cases"})
        fams = {"s-only": ["solidifi"], "s-cur": ["solidifi", "smartbugs-curated"], "s-case": ["solidifi", "amasca-cases"]}
        s = P.assign_splits(fams)
        self.assertEqual(s["s-cur"], "test")
        self.assertEqual(s["s-case"], "test")

    def test_committed_manifest_keeps_forced_families_in_test(self):
        sp = P.SPLITS_DIR / "p4-splits.json"
        if not sp.is_file():
            self.skipTest("no split manifest")
        doc = json.loads(sp.read_text(encoding="utf-8"))
        self.assertTrue(set(doc["forced_test_families"]) <= set(doc["families"]["test"]))
        self.assertIn("containing smartbugs-curated or amasca-cases sources are test", doc["rule"])

    def test_built_labels_follow_the_manifest(self):
        """When labels have been built locally, every label's split is its family's manifest split, and no
        SolidiFI family holds a Curated / case source (read from the corpus index)."""
        meta = B.BENCH_OUT / "labels" / "labels-meta.jsonl"
        if not (meta.is_file() and (B.CORPUS / "index.jsonl").is_file()):
            self.skipTest("benchmark labels not built locally")
        fs = B.family_splits()
        idx = B.read_index(B.CORPUS, ("solidifi", "smartbugs-curated", "amasca-cases"))
        fam_ds = {}
        for r in idx.values():
            fam_ds.setdefault(r["family_id"], set()).update(r["datasets"])
        shared = [f for f, ds in fam_ds.items() if "solidifi" in ds and ds & {"smartbugs-curated", "amasca-cases"}]
        self.assertTrue(all(fs[f] == "test" for f in shared))
        with open(meta, encoding="utf-8") as fh:
            for line in fh:
                m = json.loads(line)
                self.assertEqual(m["split"], fs[m["family_id"]])
                if m["benchmark"] == "smartbugs-curated":
                    self.assertEqual(m["split"], "test")


if __name__ == "__main__":
    unittest.main()
