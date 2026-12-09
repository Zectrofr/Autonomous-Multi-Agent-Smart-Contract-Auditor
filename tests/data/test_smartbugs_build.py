import unittest
from auditor.smartbugs_build import choices, settings, reconcile, OUTPUT

class ProfileTests(unittest.TestCase):
    def test_hint_then_newest_with_two_attempt_limit(self):
        self.assertEqual(choices(["^0.4.0"], "0.4.9", ["0.4.9","0.4.24","0.4.26"]), ["0.4.9","0.4.26"])

    def test_conflicting_hint(self):
        self.assertEqual(choices(["0.4.9"], "0.4.24", ["0.4.9","0.4.24"]), ["0.4.9"])
        self.assertEqual(choices(["0.4.9"], "0.4.24", ["0.4.24"]), [])

    def test_unsupported_pragma(self):
        with self.assertRaises(ValueError):
            choices(["0.4.x"], "0.4.9", ["0.4.9"])

    def test_settings_follow_release_help(self):
        helptext = "--combined-json " + OUTPUT
        self.assertEqual(settings(helptext), ["--combined-json", OUTPUT])
        self.assertEqual(settings(helptext + " --evm-version byzantium")[-2:], ["--evm-version","byzantium"])
        with self.assertRaises(ValueError):
            settings("--help")

    def test_counts_and_duplicate_membership(self):
        rows = [dict(unit_id="x",status="compiled"),dict(unit_id="y",status="timeout")]
        self.assertEqual(reconcile(rows, ["y","x"]), {"compiled":1,"timeout":1})
        for invalid in (rows[:1], rows+rows[:1]):
            with self.assertRaises(ValueError):
                reconcile(invalid, ["x","y"])

class RuntimeIdentityTests(unittest.TestCase):
    from auditor.smartbugs_build import runtime_identity as _identity
    identity = staticmethod(_identity)
    node = {"longVersion":"0.4.24+commit.e67f0147","sha256":"0"*64}

    def test_wrong_reported_version(self):
        with self.assertRaises(ValueError):
            self.identity(self.node,"Version: 0.4.25+commit.e67f0147.Windows.msvc",b"x",b"x")

    def test_unexpected_prerelease(self):
        with self.assertRaises(ValueError):
            self.identity(self.node,"Version: 0.4.24-rc.1+commit.e67f0147.Windows.msvc",b"x",b"x")

    def test_changed_executable(self):
        with self.assertRaisesRegex(ValueError,"Executable"):
            self.identity(self.node,"Version: 0.4.24+commit.e67f0147.Windows.msvc",b"x",b"y")

    def test_documented_exception_checks_both_fingerprints(self):
        from unittest.mock import patch
        node = dict(self.node,sha256="0a9f3620a7c9ab63e92cbeb2a6c5ad1e02c023286576b4e61a9baadfa2fec42e")
        actual = "Version: 0.4.24+commit.6ae8fb59.Windows.msvc"
        with self.assertRaises(ValueError):
            self.identity(node,actual,b"x",b"x")
        with patch("auditor.smartbugs_build.sha",return_value="ed3adcf61d21a6513b76244dfd3d921515ff974c8c5d5065288a9629b26b4dcc"):
            self.assertEqual(self.identity(node,actual,b"x",b"x"),actual.split()[1])
            with self.assertRaises(ValueError):
                self.identity(self.node,actual,b"x",b"x")
