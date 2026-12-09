import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from auditor.scanner_pilot import interpret_result, scan_one, verified_compiler
from data.corpus_inventory import fingerprint


class ScannerPilotTests(unittest.TestCase):
    def test_success_with_findings_uses_existing_csv_fields(self):
        doc = {"success": True, "results": {"detectors": [
            {"check": "reentrancy-eth", "impact": "High", "elements": []}]}}
        status, _, rows = interpret_result(doc, 0, "", "a", "a.sol")
        self.assertEqual(status, "success_findings")
        self.assertEqual(rows, [{"contract": "a", "function": "", "line": 0,
                                 "detector_id": "reentrancy-eth", "severity": "High",
                                 "swc_id": "SWC-107", "source": "slither"}])

    def test_success_zero_requires_valid_success_envelope(self):
        for results in ({}, {"detectors": []}):
            self.assertEqual(interpret_result({"success": True, "results": results}, 0, "", "a", "a.sol")[0],
                             "success_zero_findings")
        for doc in ({}, [], {"success": True}, {"success": True, "results": {"detectors": [None]}},
                    {"success": "true", "results": {}}):
            self.assertEqual(interpret_result(doc, 0, "", "a", "a.sol")[0], "scanner_error")

    def test_failure_states_are_not_zero_findings(self):
        for message, expected in (("InvalidCompilation: syntax error", "compilation_failure"),
                                  ("Invalid compilation: syntax error", "compilation_failure"),
                                  ("InvalidCompilation: FileNotFoundError", "infrastructure_error"),
                                  ("internal detector error", "scanner_error")):
            self.assertEqual(interpret_result({"success": False, "error": message}, 1, "", "a", "a.sol")[0], expected)
        self.assertEqual(interpret_result({"success": True, "results": {}}, 2, "", "a", "a.sol")[0], "scanner_error")

    def test_malformed_normalization_is_reported(self):
        doc = {"success": True, "results": {"detectors": [
            {"check": "x", "elements": [{"source_mapping": {"lines": [float('inf')]}}]}]}}
        self.assertEqual(interpret_result(doc, 0, "", "a", "a.sol")[0], "scanner_error")

    def test_subprocess_timeout_and_missing_output_preserve_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "a.sol"
            source.write_bytes(b"pragma solidity ^0.5.0;\r\ncontract A {}")
            for failure, status in ((subprocess.TimeoutExpired("slither", 1), "timeout"),
                                    (OSError("cannot launch"), "infrastructure_error")):
                with self.subTest(status=status), patch("auditor.scanner_pilot.subprocess.run", side_effect=failure):
                    record, rows = scan_one(root / status, source, Path("python"), Path("solc"), 1)
                    self.assertEqual(record["status"], status)
                    self.assertEqual(rows, [])
                    self.assertIn("stderr.txt", record["artifact_hashes"])
                    self.assertEqual((root / status / "a.sol").read_bytes(), source.read_bytes())
            with patch("auditor.scanner_pilot.subprocess.run", return_value=subprocess.CompletedProcess([], 0)):
                record, _ = scan_one(root / "missing", source, Path("python"), Path("solc"), 1)
                self.assertEqual(record["status"], "scanner_error")

    def test_command_pins_compiler_and_preserves_crlf(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "a.sol"
            raw = b"pragma solidity ^0.5.0;\r\ncontract A {}\r\n"
            source.write_bytes(raw)
            def runner(command, **kwargs):
                self.assertEqual(command[command.index("--solc") + 1], "pinned-solc")
                self.assertEqual(command[command.index("--solc-args") + 1], "--evm-version petersburg --optimize-runs 200")
                self.assertEqual(Path(command[4]).read_bytes(), raw)
                Path(command[command.index("--json") + 1]).write_text('{"success": true, "results": {}}')
                return subprocess.CompletedProcess(command, 0)
            with patch("auditor.scanner_pilot.subprocess.run", side_effect=runner):
                record, rows = scan_one(root / "run", source, Path("python"), Path("pinned-solc"), 1)
            self.assertEqual(record["status"], "success_zero_findings")
            self.assertEqual(record["source_sha256"], fingerprint(raw))

    def test_compilation_failure_before_json_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "invalid.sol"
            source.write_bytes(b"pragma solidity ^0.5.0; contract Invalid { function broken( }")
            def runner(command, **kwargs):
                kwargs["stderr"].write(b"crytic_compile.platform.exceptions.InvalidCompilation: Invalid solc compilation Error: Expected type name")
                return subprocess.CompletedProcess(command, 1)
            with patch("auditor.scanner_pilot.subprocess.run", side_effect=runner):
                record, rows = scan_one(root / "run", source, Path("python"), Path("solc"), 1)
            self.assertEqual(record["status"], "compilation_failure")
            self.assertEqual(rows, [])
            self.assertIn("stderr.txt", record["artifact_hashes"])

    def test_changed_compiler_is_rejected_before_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "solc.exe").write_bytes(b"fixture")
            (root / "provenance.json").write_text(json.dumps({"executable": "solc.exe",
                "extracted_sha256": {"solc.exe": fingerprint(b"fixture")}}))
            self.assertEqual(verified_compiler(root)[0], root / "solc.exe")
            (root / "solc.exe").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                verified_compiler(root)
