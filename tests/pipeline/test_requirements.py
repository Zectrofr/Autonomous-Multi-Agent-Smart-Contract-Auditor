"""Every third-party package imported by the code is declared in a requirements file (P8.2)."""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_requirements", ROOT / "tools" / "check_requirements.py")
check_requirements = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_requirements)


class RequirementsDeclaredTest(unittest.TestCase):
    def test_every_imported_distribution_is_declared(self):
        missing = check_requirements.missing()
        self.assertEqual({}, missing, f"imported but not in requirements files: {missing}")

    def test_scan_sees_known_imports(self):
        names = set(check_requirements.third_party())
        # Guards against the scan silently finding nothing (e.g. a moved folder).
        for expected in ("eth_account", "Crypto", "requests", "xgboost", "torch"):
            self.assertIn(expected, names)
        self.assertNotIn("json", names)
        self.assertNotIn("verification", names)


if __name__ == "__main__":
    unittest.main()
