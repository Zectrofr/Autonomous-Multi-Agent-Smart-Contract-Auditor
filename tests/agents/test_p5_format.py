"""B5-2: stricter proposal format guidance and the single lossless normalisation."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.bounded import SYSTEM, normalize_proposal, parse_response, parse_response_ex  # noqa: E402
from verification.proposal import ProposalError, validate_proposal  # noqa: E402


def _reply(value):
    prop = {"schema": "amasca.proposal/v1", "property_id": "P", "description": "d",
            "steps": [{"op": "call", "to": "$victim", "function": "deposit()", "args": [], "value_wei": value}]}
    return "```json\n" + json.dumps(prop) + "\n```"


class Format(unittest.TestCase):
    def test_prompt_has_strict_rules_and_a_valid_worked_example(self):
        self.assertIn("JSON STRING of decimal digits", SYSTEM)
        self.assertIn("never a unit word", SYSTEM)
        self.assertIn("Never write uint, int", SYSTEM)
        example = SYSTEM.split("```json\n", 1)[1].split("```", 1)[0]
        validate_proposal(json.loads(example))                 # the example itself is a valid proposal

    def test_integer_value_wei_becomes_decimal_string(self):
        p, _, problem, notes = parse_response_ex(_reply(10 ** 18))
        self.assertIsNone(problem)
        self.assertEqual(p["steps"][0]["value_wei"], "1000000000000000000")
        self.assertEqual(len(notes), 1)
        validate_proposal(p)

    def test_everything_else_stays_rejected(self):
        for bad in ("1 ether", "1e18", 1e18, 1.5, -1, "0x10", True, None, [1]):
            p, _, _ = parse_response(_reply(bad))
            self.assertNotIsInstance(p["steps"][0]["value_wei"], str) if not isinstance(bad, str) else None
            with self.assertRaises(ProposalError, msg=repr(bad)):
                validate_proposal(p)

    def test_normalisation_touches_nothing_else(self):
        prop = {"steps": [{"op": "call", "args": [5, "7"], "value_wei": "3"}, {"op": "deploy"}, "junk"]}
        before = json.dumps(prop, sort_keys=True)
        self.assertEqual(normalize_proposal(prop), [])
        self.assertEqual(json.dumps(prop, sort_keys=True), before)    # integer args are NOT converted


if __name__ == "__main__":
    unittest.main()
