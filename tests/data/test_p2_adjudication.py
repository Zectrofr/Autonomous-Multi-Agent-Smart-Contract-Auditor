"""P2.2 adjudication sample: strata from the matcher, seeded determinism, unknown sources never negative."""
import csv
import io
import json
import unittest
from collections import Counter

from data import p2_adjudication as A


def finding(fid, rule, s, e, cat="SWC-107"):
    return {"finding_id": fid, "source_id": "src-x", "build_id": "b", "category": cat,
            "location": {"path": "src-x.sol", "function": "C.f()", "start_line": s, "end_line": e},
            "scanner": [{"name": "slither", "version": "0.11.6", "rule_id": rule, "raw_record_ref": "raw#0"}]}


def ann(t, a, b, ref):
    return {"type": t, "first": a, "last": b, "ref": ref}


def source(sid="src-x", status="scanned", findings=(), anns=(), dropped=(), types=("Re-entrancy",), bench="solidifi"):
    return {"source_id": sid, "benchmark": bench, "split": "train", "raw_path": f"x!{sid}.sol", "raw_sha256": "0" * 64,
            "status": status, "findings": list(findings), "annotations": list(anns), "dropped": list(dropped),
            "types": list(types)}


RE1 = ann("Re-entrancy", 20, 25, "r1")
RE2 = ann("Re-entrancy", 26, 30, "r2")


class Strata(unittest.TestCase):
    def strata(self, src):
        r = A.classify_source(src)
        return Counter(u["stratum"] for u in r["units"]), r["tally"], r["units"]

    def test_positive_over_two_locations(self):
        st, tally, _ = self.strata(source(findings=[finding("f1", "reentrancy-eth", 24, 27)], anns=[RE1, RE2]))
        self.assertEqual(st["F_POS_MULTI_ANNOTATION"], 1)

    def test_same_location_from_identical_files_is_one_location(self):
        dup = ann("Re-entrancy", 20, 25, "r1-copy")
        st, tally, _ = self.strata(source(findings=[finding("f1", "reentrancy-eth", 22, 22)], anns=[RE1, dup]))
        self.assertEqual(st["F_POS_MULTI_ANNOTATION"], 0)
        self.assertEqual(tally["count_only:positive_one_location_annotated_by_identical_files"], 1)
        self.assertEqual(tally["count_only:annotation_location_repeated_by_identical_files"], 1)

    def test_same_type_outside_lines(self):
        st, _, units = self.strata(source(findings=[finding("f1", "reentrancy-eth", 40, 41)], anns=[RE1]))
        self.assertEqual(st["F_UNMATCHED_SAME_TYPE"], 1)
        u = [u for u in units if u["stratum"] == "F_UNMATCHED_SAME_TYPE"][0]
        self.assertIn("15 lines away", u["auto_decision"])
        self.assertTrue(u["negative_eligible"])
        self.assertEqual(st["A_NO_MATCH"], 1)                      # RE1 got no POSITIVE

    def test_line_overlap_other_category(self):
        st, _, units = self.strata(source(findings=[finding("f1", "naming-convention", 21, 21)], anns=[RE1]))
        self.assertEqual(st["F_UNMATCHED_OVERLAP_OTHER"], 1)
        self.assertFalse(units[0]["negative_eligible"])

    def test_outside_types_no_overlap_and_no_span_are_count_only(self):
        f2 = finding("f2", "solc-version", None, None)
        st, tally, _ = self.strata(source(findings=[finding("f1", "naming-convention", 90, 90), f2], anns=[RE1]))
        self.assertEqual(tally["count_only:unmatched_outside_types_no_overlap"], 1)
        self.assertEqual(tally["count_only:finding_no_line_span"], 1)
        self.assertEqual(st["F_UNMATCHED_OVERLAP_OTHER"], 0)

    def test_two_findings_on_one_location(self):
        fs = [finding("f1", "reentrancy-eth", 21, 21), finding("f2", "reentrancy-events", 22, 22)]
        st, _, _ = self.strata(source(findings=fs, anns=[RE1]))
        self.assertEqual(st["A_MULTI_FINDING"], 1)

    def test_no_detector_type_is_count_only(self):
        st, tally, _ = self.strata(source(anns=[ann("TOD", 5, 9, "t1")], types=["TOD"]))
        self.assertEqual(tally["count_only:annotation_no_slither_detector"], 1)
        self.assertEqual(sum(st.values()), 0)

    def test_dropped_lines(self):
        st, _, _ = self.strata(source(dropped=[{**RE1, "dropped_lines": [21]}]))
        self.assertEqual(st["A_LINES_DROPPED"], 1)

    def test_every_unit_is_unreviewed_with_empty_decision(self):
        _, _, units = self.strata(source(findings=[finding("f1", "reentrancy-eth", 40, 41)], anns=[RE1]))
        for u in units:
            self.assertEqual(u["review_status"], "UNREVIEWED")
            self.assertEqual(u["reviewer_decision"], "")


class Unknowns(unittest.TestCase):
    STATUSES = ("scan_timeout", "compile_timeout", "compile_failed", "compile_blocked", "scan_failed",
                "worker_crash", "not_scanned", "scanned_text_hash_mismatch")

    def test_unscanned_sources_are_never_negative_and_findings_ignored(self):
        for st in self.STATUSES:
            r = A.classify_source(source(status=st, findings=[finding("f1", "reentrancy-eth", 40, 41)], anns=[RE1]))
            self.assertEqual([u["stratum"] for u in r["units"]], ["S_NOT_SCANNED"], st)
            u = r["units"][0]
            self.assertFalse(u["negative_eligible"], st)
            self.assertIn("never a negative", u["auto_decision"])
            self.assertNotIn("NEGATIVE", u["auto_decision"].replace("never a negative", ""))
            self.assertEqual(u["findings"], [])

    def test_negative_eligible_only_for_two_strata(self):
        self.assertEqual(A.NEGATIVE_ELIGIBLE, {"F_POS_MULTI_ANNOTATION", "F_UNMATCHED_SAME_TYPE"})
        self.assertNotIn("S_NOT_SCANNED", A.NEGATIVE_ELIGIBLE)


class Sampling(unittest.TestCase):
    def population(self):
        srcs = []
        for i in range(30):
            fs = [finding(f"f{i}-{k}", "reentrancy-eth", 40 + k, 40 + k) for k in range(3)]
            fs.append(finding(f"g{i}", "naming-convention", 21, 21))
            srcs.append(source(sid=f"src-{i:03d}", findings=fs, anns=[RE1]))
        srcs.append(source(sid="src-t", status="scan_timeout", anns=[RE1]))
        return A.classify(srcs)

    def test_seeded_draw_is_deterministic_and_capped(self):
        c = self.population()
        s1 = A.draw(json.loads(json.dumps(c["units"])), per_cell=7, seed=20261218)
        s2 = A.draw(list(reversed(json.loads(json.dumps(c["units"])))), per_cell=7, seed=20261218)
        self.assertEqual([u["unit_id"] for u in s1], [u["unit_id"] for u in s2])
        cells = Counter((u["stratum"], u["benchmark"]) for u in s1)
        self.assertEqual(cells[("F_UNMATCHED_SAME_TYPE", "solidifi")], 7)       # 90 units -> 7
        self.assertEqual(cells[("F_UNMATCHED_OVERLAP_OTHER", "solidifi")], 7)   # 30 units -> 7
        self.assertEqual(cells[("S_NOT_SCANNED", "solidifi")], 1)               # whole cell when n < cap
        self.assertEqual([u["row"] for u in s1], list(range(1, len(s1) + 1)))

    def test_other_seed_other_draw(self):
        c = self.population()
        a = A.draw(json.loads(json.dumps(c["units"])), per_cell=7, seed=1)
        b = A.draw(json.loads(json.dumps(c["units"])), per_cell=7, seed=2)
        self.assertNotEqual([u["unit_id"] for u in a], [u["unit_id"] for u in b])

    def test_render_keeps_reviewer_columns_empty_and_no_solidifi_text(self):
        c = self.population()
        s = A.draw(c["units"], per_cell=3)
        out = A.render(s, c["units"], c["tally"], [source()], 20261218, 3, "cmd")
        rows = list(csv.DictReader(io.StringIO(out[A.CSV_NAME])))
        self.assertEqual(len(rows), len(s))
        self.assertTrue(all(r["reviewer_decision"] == "" and r["review_status"] == "UNREVIEWED" for r in rows))
        self.assertIn("source text not reproduced", out[A.SHEET])
        self.assertNotIn("```solidity", out[A.SHEET])
        self.assertIn("No FPR or precision is computed", out[A.SHEET])

    def test_snippet_window(self):
        lines = [f"line {i}" for i in range(1, 101)]
        u = {"findings": [{"start_line": 50, "end_line": 50}], "annotations": [{"first": 10, "last": 10}]}
        sn = A.snippet(lines, u)
        self.assertEqual(sn[0], "    8: line 8")
        self.assertIn("...", sn)
        self.assertEqual(sn[-1], "   52: line 52")


if __name__ == "__main__":
    unittest.main()
