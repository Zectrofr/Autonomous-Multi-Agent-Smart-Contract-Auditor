"""P1.1 review fixes: shared reason codes, trusted_set_sha256, AMASCA_REQUIRE_TOOLCHAIN."""

import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import support  # noqa: E402
from verification import toolchain  # noqa: E402
from verification import trusted_set as TS  # noqa: E402
from verification import verdicts as V  # noqa: E402
from verification.properties import oracle_id  # noqa: E402

RECIPE = ROOT / "verification" / "recipes" / "reentrancy-faulty.json"
PID = "VAULT-HONEST-SOLVENCY-01"


class SharedReasonCodes(unittest.TestCase):
    def test_exact_vocabulary(self):
        self.assertEqual(set(V.VERDICT_REASONS), {
            "PROPERTY_VIOLATION_REPLAYED", "NO_VIOLATION_ESTABLISHED",
            "EVIDENCE_INCOMPLETE", "EVIDENCE_CONTRADICTION", "SCOPED_NEGATIVE_REVIEWED"})
        self.assertEqual(set(V.NULL_VERDICT_REASONS), {
            "TIME_BUDGET_EXCEEDED", "COMPILATION_FAILED", "ENVIRONMENT_FAILURE",
            "UNSUPPORTED_TARGET", "POLICY_REJECTED", "NOT_SCHEDULED"})

    def test_retired_codes_absent_from_verifier_code(self):
        for path in list((ROOT / "verification").rglob("*.py")) + list((ROOT / "evidence").rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            for old in ("PROPERTY_VIOLATED_PENDING_REPLAY", "NO_VIOLATION_FOR_THIS_SEQUENCE"):
                self.assertNotIn(old, text, path)

    def test_execution_statuses(self):
        self.assertEqual(set(V.EXECUTION_STATUSES), {
            "COMPLETED", "TIMEOUT", "BUILD_ERROR", "INFRA_ERROR", "UNSUPPORTED", "REJECTED", "NOT_TESTED"})

    def test_pairs(self):
        V.check_pair("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED")
        V.check_pair("VERIFIED_NEGATIVE_SCOPE", "SCOPED_NEGATIVE_REVIEWED")
        V.check_pair(None, "POLICY_REJECTED")
        for verdict, reason in [("CONFIRMED", "EVIDENCE_INCOMPLETE"),
                                ("UNCONFIRMED", "PROPERTY_VIOLATION_REPLAYED"),
                                ("UNCONFIRMED", "POLICY_REJECTED"),
                                (None, "NO_VIOLATION_ESTABLISHED"),
                                ("VERIFIED_NEGATIVE_SCOPE", "NO_VIOLATION_ESTABLISHED"),
                                ("UNCONFIRMED", "SCOPED_NEGATIVE_REVIEWED"),
                                ("UNCONFIRMED", "pending_replay")]:
            with self.assertRaises(ValueError, msg=(verdict, reason)):
                V.check_pair(verdict, reason)


class TrustedSet(unittest.TestCase):
    def test_members_and_shape(self):
        entries = TS.trusted_set_entries(PID, RECIPE)
        roles = {e["role"] for e in entries}
        self.assertEqual(roles, {"oracle", "property_registry", "recipe", "fixture_source", "trusted_code"})
        paths = {e["path"] for e in entries}
        for must in ("verification/properties/vault_honest_solvency.py",
                     "verification/properties/__init__.py",
                     "verification/recipes/reentrancy-faulty.json",
                     "verification/fixtures/Vault.sol",
                     "verification/chain.py", "verification/harness.py"):
            self.assertIn(must, paths)
        self.assertRegex(TS.trusted_set_sha256(PID, RECIPE), r"^[0-9a-f]{64}$")

    def test_oracle_id_unchanged_by_trusted_set(self):
        self.assertTrue(re.fullmatch(PID + r"@sha256:[0-9a-f]{64}", oracle_id(PID)))

    def test_any_member_byte_changes_set_hash(self):
        entries = TS.trusted_set_entries(PID, RECIPE)
        base = TS.set_sha256(entries)
        for i in range(len(entries)):
            changed = [dict(e) for e in entries]
            changed[i]["sha256"] = "0" * 64
            self.assertNotEqual(TS.set_sha256(changed), base, entries[i]["path"])

    def test_edit_to_recipe_copy_changes_hash(self):
        tmp = Path(tempfile.mkdtemp(dir=ROOT / "verification" / "recipes"))
        try:
            copy = tmp / "r.json"
            shutil.copy(RECIPE, copy)
            a = TS.trusted_set_sha256(PID, copy)
            copy.write_bytes(copy.read_bytes().replace(b"Positive control", b"Positive c0ntrol"))
            self.assertNotEqual(TS.trusted_set_sha256(PID, copy), a)
        finally:
            shutil.rmtree(tmp)


class RequireToolchain(unittest.TestCase):
    def _run_probe(self, reason, required):
        class Probe(unittest.TestCase):
            def test_x(self):
                pass
        Probe = support.gate(Probe, reason=reason, required=required)
        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(Probe).run(result)
        return result

    def test_missing_toolchain_skips_by_default(self):
        r = self._run_probe("Foundry/solc toolchain unavailable: x", required=False)
        self.assertEqual((len(r.skipped), len(r.errors), len(r.failures)), (1, 0, 0))

    def test_missing_toolchain_fails_when_required(self):
        r = self._run_probe("Foundry/solc toolchain unavailable: x", required=True)
        self.assertTrue(r.errors or r.failures)
        self.assertFalse(r.wasSuccessful())

    def test_present_toolchain_runs(self):
        r = self._run_probe(None, required=True)
        self.assertTrue(r.wasSuccessful())
        self.assertEqual((r.testsRun, len(r.skipped)), (1, 0))

    def test_env_flag(self):
        with mock.patch.dict(os.environ, {"AMASCA_REQUIRE_TOOLCHAIN": "1"}):
            self.assertTrue(toolchain.required())
        with mock.patch.dict(os.environ, {"AMASCA_REQUIRE_TOOLCHAIN": "0"}):
            self.assertFalse(toolchain.required())


if __name__ == "__main__":
    unittest.main()
