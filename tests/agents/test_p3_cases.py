"""Case recipes as approved targets: catalog, per-case scan, pending-review reporting.

Run: python -m unittest discover -s tests/agents -v
"""

import unittest

from support import ROOT  # noqa: F401  (sets sys.path)

from agent.report import PENDING_REVIEW, outcome_label
from agent.scan import scan_file, scanner_record
from agent.targets import index, load_targets, match
from verification import sandbox
from verification.toolchain import host_reported_version, unavailable_reason


class Catalog(unittest.TestCase):
    def test_fixtures_plus_every_case_recipe(self):
        targets = load_targets()
        fixtures = [t for t in targets if t.kind == "fixture"]
        cases = [t for t in targets if t.kind == "case"]
        self.assertEqual(len(fixtures), 4)
        self.assertEqual(len(cases), len(list((ROOT / "verification/cases").glob("*/recipe.*.json"))))
        # a case recipe confirms only with an accepted review (a person's REVIEWED, or AUTO_VALIDATED)
        for t in cases:
            self.assertEqual(t.reviewed, t.review_status in ("REVIEWED", "AUTO_VALIDATED"), t.case_id)
        self.assertTrue(all(t.reviewed for t in fixtures))
        # cases span several pinned compilers (P6 growth added 0.8.x); all are pinned majors
        self.assertTrue(all(t.solc.startswith(("0.4.", "0.5.", "0.6.", "0.8.")) for t in cases))
        idx = index(targets)
        self.assertEqual(len(idx), len(targets))                       # one recipe per (source, category)

    def test_join_is_content_and_category_only(self):
        t = next(t for t in load_targets() if t.case_id == "sb-reentrance.faulty")
        hit = {"source_id": t.source_id, "category": "reentrancy"}
        self.assertEqual(match(hit, index(load_targets())).case_id, "sb-reentrance.faulty")
        self.assertIsNone(match({"source_id": t.source_id, "category": "access-control"}, index(load_targets())))
        same_name = {"source_id": "sha256:" + "2" * 64, "category": "reentrancy",
                     "location": {"path": "verification/cases/sb-reentrance/faulty.sol", "contract": "Reentrance"}}
        self.assertIsNone(match(same_name, index(load_targets())))


class Outcome(unittest.TestCase):
    def test_unreviewed_violation_is_pending_review_never_confirmed(self):
        v = {"verdict": "UNCONFIRMED", "reason_code": "EVIDENCE_INCOMPLETE", "recipe_reviewed": False,
             "replays_violated": [True, True]}
        self.assertEqual(outcome_label(v), PENDING_REVIEW)
        self.assertNotIn("CONFIRMED /", outcome_label(v))
        self.assertEqual(outcome_label({**v, "replays_violated": [True, False]}), "UNCONFIRMED / EVIDENCE_INCOMPLETE")
        self.assertEqual(outcome_label({**v, "recipe_reviewed": True}), "UNCONFIRMED / EVIDENCE_INCOMPLETE")
        self.assertEqual(outcome_label({"verdict": None, "execution_status": "TIMEOUT",
                                        "reason_code": "TIME_BUDGET_EXCEEDED"}),
                         "no verdict (TIMEOUT / TIME_BUDGET_EXCEEDED)")


@unittest.skipIf(unavailable_reason(), "toolchain unavailable")
class CaseScan(unittest.TestCase):
    def test_scan_uses_the_case_solc_and_records_status(self):
        t = next(t for t in load_targets() if t.case_id == "sb-reentrance.faulty")
        rec = scanner_record()
        findings, stage = scan_file(t.source_path, rec, t.solc)
        self.assertEqual(stage["solc"], "0.4.18")
        self.assertEqual(stage["scanner_mode"], rec["mode"])
        self.assertIn(stage["status"], ("findings", "zero_findings"))
        self.assertIn("reentrancy", {f["category"] for f in findings})
        self.assertTrue(all(f["source_id"] == t.source_id for f in findings))
        if rec["mode"] == "container":
            self.assertEqual(rec["network"], "none")

    def test_host_prerelease_solc_is_a_failed_scan_not_zero_findings(self):
        if sandbox.mode() == "container":
            self.skipTest("container mode uses the Linux release build")
        if "-nightly" not in host_reported_version("0.4.15"):
            self.skipTest("host 0.4.15 is not a prerelease here")
        t = next(t for t in load_targets() if t.case_id == "sb-reentrancy-simple.faulty")
        findings, stage = scan_file(t.source_path, scanner_record(), t.solc)
        self.assertEqual((findings, stage["status"]), ([], "failed"))
        self.assertIn("prerelease", stage["error"])


if __name__ == "__main__":
    unittest.main()
