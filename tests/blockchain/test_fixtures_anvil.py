"""P1.1 acceptance gate on a real Anvil node (fresh process per test).

Skips with a clear message when Foundry 1.8.1 / solc 0.8.28 are not installed.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from support import gate  # noqa: E402
from verification import verdicts as V  # noqa: E402
from verification.harness import run_check  # noqa: E402
from verification.legitimate import run_legitimate  # noqa: E402

RECIPES = ROOT / "verification" / "recipes"
REF = ROOT / "verification" / "reference"
CASES = {
    "reentrancy": REF / "reentrancy-drain.json",
    "access": REF / "access-takeover.json",
}


def recipe(cls, variant):
    return RECIPES / f"{cls}-{variant}.json"


@gate
class LegitimateBehaviour(unittest.TestCase):
    def _assert_legit(self, cls, variant):
        result = run_legitimate(recipe(cls, variant))
        failed = [c for c in result["checks"] if not c["passed"]]
        self.assertTrue(result["passed"], failed)
        self.assertGreaterEqual(len(result["checks"]), 5)

    def test_reentrancy_faulty(self):
        self._assert_legit("reentrancy", "faulty")

    def test_reentrancy_patched(self):
        self._assert_legit("reentrancy", "patched")

    def test_access_faulty(self):
        self._assert_legit("access", "faulty")

    def test_access_patched(self):
        self._assert_legit("access", "patched")


@gate
class ReferenceSequence(unittest.TestCase):
    def _run(self, cls, variant):
        r = run_check(recipe(cls, variant), CASES[cls])
        # Only the audited actor funding may use node management, and only in setup.
        self.assertEqual([a["method"] for a in r["setup_audit"]],
                         ["anvil_setBlockTimestampInterval", "anvil_setBalance"])
        self.assertEqual(r["setup_audit"][0]["params"], [1])
        self.assertEqual(r["setup_audit"][1]["params"][0], r["actor"])
        self.assertNotEqual(r["verdict"], "CONFIRMED")              # P1.2 replay not done
        self.assertNotEqual(r["verdict"], "VERIFIED_NEGATIVE_SCOPE")
        self.assertTrue(r["oracle_id"].startswith(r["property_id"] + "@sha256:"))
        self.assertRegex(r["trusted_set_sha256"], r"^[0-9a-f]{64}$")
        self.assertIn(r["reason_code"], V.REASON_CODES)
        V.check_pair(r["verdict"], r["reason_code"])
        return r

    def test_faulty_vault_violates_solvency(self):
        r = self._run("reentrancy", "faulty")
        self.assertTrue(r["property_violated"], r["oracle_reason"])
        # single run: replay evidence missing; "pending replay" is internal only
        self.assertEqual((r["verdict"], r["reason_code"]), ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))
        self.assertEqual(r["internal_state"], V.INTERNAL_PENDING_REPLAY)
        self.assertLess(r["post"]["vault_eth"], r["pre"]["vault_eth"])

    def test_faulty_wallet_violates_owner_integrity(self):
        r = self._run("access", "faulty")
        self.assertTrue(r["property_violated"], r["oracle_reason"])
        self.assertEqual(r["post"]["owner"], r["actor"])

    def test_patched_vault_resists_sequence(self):
        r = self._run("reentrancy", "patched")
        self.assertFalse(r["property_violated"], r["oracle_reason"])
        self.assertEqual((r["verdict"], r["reason_code"]),
                         ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"))
        # the sequence really ran: every step was executed, none skipped
        self.assertTrue(all(s["status"] in ("success", "reverted") for s in r["steps"]), r["steps"])
        self.assertEqual(len(r["steps"]), 3)

    def test_patched_wallet_resists_sequence(self):
        r = self._run("access", "patched")
        self.assertFalse(r["property_violated"], r["oracle_reason"])
        self.assertEqual((r["verdict"], r["reason_code"]),
                         ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"))
        self.assertEqual([s["status"] for s in r["steps"]], ["reverted", "reverted"])


if __name__ == "__main__":
    unittest.main()
