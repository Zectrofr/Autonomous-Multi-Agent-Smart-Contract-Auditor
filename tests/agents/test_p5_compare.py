"""agent.compare reads counts from a run's own records and never upgrades a pending case."""

import json
import tempfile
import unittest
from pathlib import Path

from agent.compare import PENDING, summarize


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj), encoding="utf-8")


def _entry(fid, verdict, outcome):
    return {"finding_id": fid, "testing": {"decision": "job"},
            "verdict": {"verdict": verdict, "outcome": outcome}}


class CompareTest(unittest.TestCase):
    def test_counts_come_from_records(self):
        with tempfile.TemporaryDirectory() as d:
            run = Path(d) / "r1"
            _write(run / "report" / "report.json", {
                "run_id": "r1", "provider": {"model_id": "m"},
                "jobs": {"jobs": 3, "states": {"DONE": 3},
                         "resources": {"prompt_tokens": 10, "completion_tokens": 5, "llm_calls": 4,
                                       "wall_time_ms": 60000, "verifier_ms": 1}},
                "entries": [
                    _entry("a", "CONFIRMED", "CONFIRMED / PROPERTY_VIOLATION_REPLAYED"),
                    _entry("b", "UNCONFIRMED", PENDING),
                    _entry("c", "UNCONFIRMED", "UNCONFIRMED / NO_VIOLATION_ESTABLISHED"),
                    {"finding_id": "u", "testing": {"decision": "unsupported"}, "verdict": {"outcome": "x"}},
                ]})
            attempts = [("a.t1", [True, True], "PROPERTY_VIOLATION_REPLAYED"),
                        ("b.t1", [True, True], "EVIDENCE_INCOMPLETE"),
                        ("c.t1", [], "POLICY_REJECTED"),
                        ("c.t2", [False, False], "EVIDENCE_INCOMPLETE")]
            for aid, rv, rc in attempts:
                _write(run / "verification" / aid / "manifest.json",
                       {"decision": {"reason_code": "EVIDENCE_CONTRADICTION", "checks": {"replays_violated": rv}}})
                _write(run / "verification" / aid / "attempt_result.json", {"reason_code": rc})
            s = summarize(run)
        self.assertEqual(s["confirmed_jobs"], ["a"])
        self.assertEqual(s["pending_review_jobs"], ["b"])
        self.assertEqual(s["replays_violated_jobs"], 2)
        self.assertEqual(s["rejected_proposals"], 1)
        self.assertEqual(s["attempts"], 4)
        self.assertEqual(s["attempts_replays_violated"], 2)
        # reason codes come from the canonical AttemptResult, not the manifest decision
        self.assertNotIn("EVIDENCE_CONTRADICTION", s["attempt_reasons"])
        self.assertEqual(s["attempt_reasons"]["EVIDENCE_INCOMPLETE"], 2)


if __name__ == "__main__":
    unittest.main()
