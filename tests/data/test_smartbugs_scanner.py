import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from auditor.scanner_pilot import scan_one
from auditor.smartbugs_build import OUTPUT, build_binding, sha
from auditor.smartbugs_scanner import classify, select_profile


class CuratedScannerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.exe = self.root / "solc.exe"
        self.exe.write_bytes(b"compiler")
        self.raw = b"contract A {}"
        self.profile = dict(binary_sha256=sha(b"compiler"), runtime_version="fixture",
                            args=["--combined-json", OUTPUT], path=str(self.exe))
        self.unit = dict(attempts=[dict(status="compilation_failure", profile="old"),
                                   dict(status="compiled", profile="final", **build_binding(self.profile, self.raw))])

    def select(self):
        return select_profile(self.unit, {"final": self.profile}, self.raw)

    def test_successful_fallback_profile_and_default_settings(self):
        self.assertEqual(self.select()[2:], (self.exe, []))

    def test_changed_runtime_or_settings_fails_binding(self):
        self.profile["runtime_version"] = "different"
        with self.assertRaisesRegex(ValueError, "identity"):
            self.select()

    def test_changed_executable_fails(self):
        self.exe.write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.select()

    def test_classification_preserves_source_compilation_failure(self):
        self.assertEqual(classify("compilation_failure", "Invalid solc compilation: ParserError"),
                         "compilation_failure")
        self.assertEqual(classify("compilation_failure", "Invalid option to --combined-json"),
                         "unsupported_compiler_output")

    def test_private_compiler_inputs_and_flags(self):
        source = self.root / "same.sol"
        def runner(cmd, **kwargs):
            Path(cmd[cmd.index("--json")+1]).write_text('{"success":true,"results":{}}')
            return subprocess.CompletedProcess(cmd, 0)
        with patch("auditor.scanner_pilot.subprocess.run", side_effect=runner):
            for name, flags in [("a", []), ("b", ["--evm-version", "byzantium"])]:
                raw = ("contract " + name + " {}").encode()
                source.write_bytes(raw)
                record, _ = scan_one(self.root/name, source, Path("python"), self.exe, 1,
                                     profile_args=flags, expected_hash=sha(raw))
                self.assertEqual("--solc-args" in record["command"], bool(flags))
        self.assertNotEqual((self.root/"a/source.sol").read_bytes(), (self.root/"b/source.sol").read_bytes())
