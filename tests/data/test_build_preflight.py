import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from auditor.build_preflight import (SETTINGS, compatible, compile_attempt, declarations,
                                     parse_constraints, probe, run_preflight)
from data.corpus_inventory import fingerprint


class BuildPreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.corpus = self.root / "auditor/corpus"
        self.corpus.mkdir(parents=True)
        self.raw = b"pragma solidity ^0.5.0;\r\ncontract A {}\r\n"
        (self.corpus / "a.sol").write_bytes(self.raw)
        self.compiler = {"path": sys.executable, "version": "0.5.17",
                         "sha256": fingerprint(Path(sys.executable).read_bytes())}

    def run_report(self, compilers=()):
        with patch("auditor.build_preflight.discover_tools", return_value={"tools": [], "compilers": list(compilers)}):
            return run_preflight(self.root, "fixture")

    def test_explicit_repository_corpus_directory_is_supported(self):
        custom = self.root / "artifacts/pilot/selected-corpus"
        custom.mkdir(parents=True)
        (custom / "a.sol").write_bytes(self.raw)
        with patch("auditor.build_preflight.discover_tools", return_value={"tools": [], "compilers": []}):
            destination, report = run_preflight(self.root, "custom-corpus", corpus_path=custom)
        self.assertEqual(report["corpus"], "artifacts/pilot/selected-corpus")
        self.assertEqual(report["source_count"], 1)
        self.assertEqual((destination / "sources/a.sol").read_bytes(), self.raw)

    def test_explicit_corpus_must_remain_inside_repository(self):
        outside = Path(self.temp.name).parent / "outside-corpus"
        with self.assertRaisesRegex(ValueError, "inside the repository"):
            run_preflight(self.root, "outside", corpus_path=outside)

    def test_compatible_and_incompatible_constraints(self):
        for expression, version, expected in [
            ("^0.5.0", "0.5.17", True), ("^0.5.0", "0.6.0", False),
            (">=0.4.22 <0.6.0", "0.5.17", True), (">=0.5.9", "0.8.20", True),
            ("0.5.17", "0.5.16", False), ("~0.5.1", "0.5.17", True),
            ("^0.4.0 || ^0.5.0", "0.5.17", True), ("^0.0.3", "0.0.4", False)]:
            with self.subTest(expression=expression, version=version):
                self.assertEqual(compatible(version, parse_constraints([expression])), expected)
        self.assertFalse(compatible("0.5.17", parse_constraints(["^0.5.0", "<0.5.10"])))
        for pragmas in ([], ["0.5.x"], ["^0.5"], ["0.5.0 - 0.5.17"], [">=0.5.0 garbage"]):
            with self.assertRaises(ValueError):
                parse_constraints(pragmas)

    def test_comments_and_string_contents_are_not_pragmas_or_imports(self):
        raw = b'// pragma solidity ^0.8.0;\npragma solidity ^0.5.0; string x="import \\"fake.sol\\";"; import "./b.sol";'
        pragmas, imports = declarations(raw)
        self.assertEqual(pragmas, ["^0.5.0"])
        self.assertEqual(imports, ["./b.sol"])

    def test_unavailable_compiler_keeps_source_and_hash(self):
        destination, report = self.run_report()
        self.assertEqual(report["outcome_counts"], {"blocked_compiler_unavailable": 1})
        row = report["records"][0]
        self.assertEqual(row["sha256"], fingerprint(self.raw))
        self.assertEqual(row["attempts"], [])
        self.assertEqual((destination / "sources/a.sol").read_bytes(), self.raw)
        with self.assertRaises(FileExistsError):
            self.run_report()

    def test_incompatible_compiler_does_not_attempt_compilation(self):
        with patch("auditor.build_preflight.compile_attempt") as compile_mock:
            _, report = self.run_report([dict(self.compiler, version="0.8.20")])
        self.assertEqual(report["outcome_counts"], {"blocked_incompatible_compiler": 1})
        compile_mock.assert_not_called()

    def test_missing_and_unsupported_imports(self):
        (self.corpus / "a.sol").write_bytes(self.raw + b'import "./missing.sol"; import "@package/X.sol";')
        _, report = self.run_report([self.compiler])
        row = report["records"][0]
        self.assertEqual(row["outcome"], "blocked_dependencies_or_constraints")
        self.assertEqual([i["status"] for i in row["imports"]], ["missing", "unsupported"])
        self.assertEqual(row["attempts"], [])

    def test_transitive_import_constraints_are_checked(self):
        (self.corpus / "a.sol").write_bytes(self.raw + b'import "./b.sol";')
        (self.corpus / "b.sol").write_bytes(b'pragma solidity ^0.8.0; contract B {}')
        _, report = self.run_report([self.compiler])
        self.assertEqual(report["outcome_counts"], {"blocked_incompatible_compiler": 2})
        self.assertEqual(len(report["records"][0]["build_sources"]), 2)

    def test_library_imports_resolve_from_one_pinned_release(self):
        lib = {"Lib/A.sol": b'pragma solidity ^0.5.0; import "./B.sol"; contract LA {}',
               "Lib/B.sol": b'pragma solidity ^0.5.0; contract LB {}'}
        libraries = {"choose": lambda pragma, imports: "v1" if pragma == "^0.5.0" else None,
                     "read": lambda tag, unit: lib.get(unit[len("@pkg/"):]) if unit.startswith("@pkg/") else None,
                     "remappings": lambda tag: [f"@pkg/=libs/{tag}/"]}
        (self.corpus / "a.sol").write_bytes(self.raw + b'import "@pkg/Lib/A.sol";')
        (self.corpus / "c.sol").write_bytes(self.raw + b'import "@pkg/Lib/Missing.sol";')
        captured = {}

        def fake_compile(compiler, names, snapshots, directory, settings, timeout):
            captured[tuple(sorted(names))] = True
            return {"status": "compiled", "compiler": compiler}
        with patch("auditor.build_preflight.discover_tools", return_value={"tools": [], "compilers": [self.compiler]}), \
                patch("auditor.build_preflight.compile_attempt", side_effect=fake_compile):
            _, report = run_preflight(self.root, "libs", libraries=libraries)
        rows = {r["path"]: r for r in report["records"]}
        self.assertEqual(rows["a.sol"]["outcome"], "compiled")
        self.assertEqual(rows["a.sol"]["library_release"], "v1")
        self.assertEqual(rows["a.sol"]["remappings"], ["@pkg/=libs/v1/"])
        self.assertEqual([b["path"] for b in rows["a.sol"]["build_sources"]],
                         ["a.sol", "v1::@pkg/Lib/A.sol", "v1::@pkg/Lib/B.sol"])
        self.assertEqual(rows["c.sol"]["outcome"], "blocked_dependencies_or_constraints")
        self.assertEqual(report["source_count"], 2)        # library files are not corpus sources

    def test_library_unit_names_are_the_import_paths(self):
        out = compile_attempt(self.compiler, ["a.sol", "v1::@pkg/X.sol"],
                              {"a.sol": self.raw, "v1::@pkg/X.sol": b"contract X {}"},
                              self.root / "attempt-lib", SETTINGS, 1)
        sources = json.loads((self.root / "attempt-lib" / "input.json").read_text())["sources"]
        self.assertEqual(sorted(sources), ["@pkg/X.sol", "a.sol"])
        self.assertIn("status", out)

    def attempt(self, runner):
        with patch("auditor.build_preflight.subprocess.run", side_effect=runner):
            return compile_attempt(self.compiler, ["a.sol"], {"a.sol": self.raw},
                                   self.root / "attempt", SETTINGS, 1)

    def test_real_timeout_with_controlled_python_process(self):
        run = subprocess.run
        def runner(command, **kwargs):
            # the base interpreter, not a venv launcher: on Windows the launcher's child process would
            # outlive the timeout kill and keep stderr.txt open, so the temp directory could not be removed
            python = getattr(sys, "_base_executable", None) or sys.executable
            return run([python, "-B", "-c", "import time; time.sleep(5)"], **kwargs)
        result = self.attempt(runner)
        self.assertEqual(result["status"], "timeout")
        self.assertIsNone(result["exit_code"])
        self.assertTrue((self.root / "attempt/stderr.txt").exists())

    def test_compiler_failure_retains_diagnostics_even_with_exit_zero(self):
        def runner(command, **kwargs):
            kwargs["stdout"].write(b'{"errors":[{"severity":"error","message":"fixture compiler failure"}]}')
            return subprocess.CompletedProcess(command, 0)
        result = self.attempt(runner)
        self.assertEqual(result["status"], "compiler_failed")
        self.assertEqual(result["diagnostics"][0]["message"], "fixture compiler failure")

    def test_nonzero_exit_and_malformed_output_are_failures(self):
        def runner(command, **kwargs):
            kwargs["stdout"].write(b'not compiler JSON')
            kwargs["stderr"].write(b'fixture crash')
            return subprocess.CompletedProcess(command, 7)
        result = self.attempt(runner)
        self.assertEqual((result["status"], result["exit_code"]), ("compiler_failed", 7))
        self.assertEqual((self.root / "attempt/stderr.txt").read_bytes(), b'fixture crash')

    def test_controlled_success_requires_artifacts_and_preserves_input(self):
        def runner(command, **kwargs):
            self.assertEqual(command, [sys.executable, "--standard-json"])
            payload = json.loads(kwargs["input"])
            self.assertEqual(payload["sources"]["a.sol"]["content"].encode(), self.raw)
            self.assertEqual(payload["settings"], SETTINGS)
            artifact = {"abi": [], "evm": {key: {"object": "00", "sourceMap": "0:1:0"}
                                           for key in ("bytecode", "deployedBytecode")}}
            kwargs["stdout"].write(json.dumps({"contracts": {"a.sol": {"A": artifact}}}).encode())
            return subprocess.CompletedProcess(command, 0)
        result = self.attempt(runner)
        self.assertEqual(result["status"], "compiled")
        self.assertEqual(set(result["artifact_hashes"]), {"input.json", "stdout.json", "stderr.txt"})

    def test_zero_exit_without_artifacts_is_not_compiled(self):
        def runner(command, **kwargs):
            kwargs["stdout"].write(b'{}')
            return subprocess.CompletedProcess(command, 0)
        self.assertEqual(self.attempt(runner)["status"], "compiler_failed")

    def test_missing_tool_and_probe_failure_are_reported(self):
        self.assertEqual(probe("solc", None)["status"], "missing")
        self.assertEqual(probe("solc", self.root / "absent.exe")["status"], "unavailable")
