"""Verdict decision rules (no chain needed)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from verification.decide import decide  # noqa: E402


def run(violated=True, digest="d1", attribution=True, complete=True):
    return {"violated": violated, "observation_digest": digest, "attribution_ok": attribution,
            "evidence_complete": complete}


A_VIOLATED = {"completed": True, "violated": True}
A_CLEAN = {"completed": True, "violated": False}


class Decide(unittest.TestCase):
    def pair(self, d):
        return d["verdict"], d["reason_code"]

    def test_two_matching_violations_confirm(self):
        self.assertEqual(self.pair(decide([run(), run()], A_VIOLATED, [])),
                         ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"))

    def test_route_a_alone_never_confirms(self):
        self.assertEqual(self.pair(decide([], A_VIOLATED, [])), ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))
        self.assertEqual(self.pair(decide([], None, [])), ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))

    def test_single_replay_is_incomplete(self):
        self.assertEqual(self.pair(decide([run()], A_VIOLATED, [])), ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))

    def test_disagreeing_replays_contradict(self):
        self.assertEqual(self.pair(decide([run(True), run(False, "d2")], None, [])),
                         ("UNCONFIRMED", "EVIDENCE_CONTRADICTION"))
        self.assertEqual(self.pair(decide([run(digest="d1"), run(digest="d2")], None, [])),
                         ("UNCONFIRMED", "EVIDENCE_CONTRADICTION"))

    def test_attribution_failure_contradicts(self):
        self.assertEqual(self.pair(decide([run(), run(attribution=False)], None, [])),
                         ("UNCONFIRMED", "EVIDENCE_CONTRADICTION"))

    def test_route_a_disagreement_contradicts(self):
        self.assertEqual(self.pair(decide([run(), run()], A_CLEAN, [])),
                         ("UNCONFIRMED", "EVIDENCE_CONTRADICTION"))

    def test_incomplete_or_invalid_evidence(self):
        self.assertEqual(self.pair(decide([run(), run(complete=False)], None, [])),
                         ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))
        self.assertEqual(self.pair(decide([run(), run()], A_VIOLATED, ["missing artifact x"])),
                         ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))

    def test_no_violation(self):
        self.assertEqual(self.pair(decide([run(False), run(False)], A_CLEAN, [])),
                         ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"))

    def test_never_verified_negative_scope(self):
        for runs in ([run(False), run(False)], [run(), run()], []):
            self.assertNotEqual(decide(runs, None, [])["verdict"], "VERIFIED_NEGATIVE_SCOPE")


if __name__ == "__main__":
    unittest.main()
