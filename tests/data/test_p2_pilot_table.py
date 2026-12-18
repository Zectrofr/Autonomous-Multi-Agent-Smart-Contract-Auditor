"""P2.3 pilot table: reconciliation, terminal statuses, missing memory -> "not recorded"."""
import json
import tempfile
import unittest
from pathlib import Path

from data import p2_pilot_table as T


def row(sid, outcome="compiled", scan="scanned", f=10, loc=500, cs=0.5, ss=7.0, major="0.8", **kw):
    r = {"source_id": sid, "solc_major": major, "line_count": loc, "compile_outcome": outcome, "compile_s": cs,
         "compile_reasons": ["x"], "scan_status": scan if outcome == "compiled" else "not_scanned"}
    if outcome == "compiled":
        r.update({"scan_s": ss, "findings": f if scan == "scanned" else None, "scan_error": None})
    r.update(kw)
    return r


ROWS = [row("s1"), row("s2", f=30, loc=1500), row("s3", scan="scan_failed", scan_error="boom"),
        row("s4", outcome="compiler_failed"),
        row("s5", outcome="blocked_dependencies_or_constraints", major=None,
            compile_reasons=["s5.sol: No supported Solidity pragma; no default compiler is assumed"])]
IDS = [r["source_id"] for r in ROWS]


class Reconcile(unittest.TestCase):
    def test_counts_reconcile_to_selection(self):
        s = T.summarise(ROWS, IDS)
        self.assertTrue(s["reconciled"])
        self.assertEqual(sum(s["status"].values()), 5)
        self.assertEqual(s["status"], {"scanned": 2, "scan_failed": 1, "compiler_failed": 1,
                                       "blocked_dependencies_or_constraints": 1})
        self.assertEqual((s["compiled"], s["scanned"]), (3, 2))
        self.assertEqual(s["findings_per_kloc"], 20.0)               # 40 findings / 2.0 kLOC
        self.assertEqual(sum(s["exclusions"].values()), 3)
        self.assertEqual(s["by_major"]["unknown"], {"blocked_dependencies_or_constraints": 1})

    def test_missing_and_duplicate_results_fail(self):
        s = T.summarise(ROWS[:4], IDS)
        self.assertFalse(s["reconciled"])
        self.assertEqual(s["missing"], ["s5"])
        self.assertEqual(s["status"]["no_result"], 1)
        s = T.summarise(ROWS + [row("s1")], IDS)
        self.assertFalse(s["reconciled"])
        self.assertEqual(s["duplicates"], ["s1"])

    def test_percentile_rule_matches_pilot(self):
        from data.p4_pilot import p95
        xs = [0.1 * i for i in range(37)]
        self.assertEqual(T.pct(xs, 0.95), p95(xs))

    def test_crosscheck_flags_disagreement(self):
        s = T.summarise(ROWS, IDS)
        self.assertEqual(T.crosscheck(s, {"selected": 5, "compile": {"compiled": 3}, "scan": {"scanned": 2}}), [])
        self.assertTrue(T.crosscheck(s, {"selected": 5, "scan": {"scanned": 9}}))


class Memory(unittest.TestCase):
    def test_missing_memory_is_not_recorded(self):
        s = T.summarise(ROWS, IDS)
        self.assertEqual(s["peak_memory_mb"], "not recorded")
        md = T.render(s, {"run_id": "r", "seed": 1, "strata": {}}, None, [], None, "cmd")
        self.assertIn("| peak memory | not recorded |", md)

    def test_recorded_memory_is_reported(self):
        rows = [dict(r) for r in ROWS]
        rows[0]["peak_rss_mb"] = 812.5
        self.assertEqual(T.summarise(rows, IDS)["peak_memory_mb"], 812.5)


class EndToEnd(unittest.TestCase):
    def test_cli_on_recorded_files(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "selection.json").write_text(json.dumps({"run_id": "r", "count": 5, "seed": 1, "strata": {"a": 5},
                                                          "sources": [{"source_id": i} for i in IDS]}))
            (d / "results-after.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ROWS))
            (d / "report-after.json").write_text(json.dumps({"selected": 5, "workers": 2,
                                                             "wall_s": {"total": 10.0}}))
            log = d / "progress.log"
            log.write_text("2026-12-10 01:00:00 START pid=1 workers=2\n"
                           "2026-12-10 02:00:00 done 5/5 (100.0%) | workers 2 | RAM 50% | statuses "
                           "{'scanned': 4, 'compile_failed': 1}\n2026-12-10 02:00:00 END done 5/5\n")
            out = d / "t.md"
            rc = T.main(["--pilot-dir", str(d), "--progress-log", str(log), "--out", str(out)])
            self.assertEqual(rc, 0)
            md = out.read_text(encoding="utf-8")
            self.assertIn("**OK**: 5 = 5", md)
            self.assertIn("| peak memory | not recorded |", md)
            self.assertIn("1.0 h active in 1 sessions", md)


if __name__ == "__main__":
    unittest.main()
