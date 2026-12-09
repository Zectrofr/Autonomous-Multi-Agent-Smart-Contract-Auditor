import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from auditor.finding_records import (adapt, canonical, digest, export, identity, OUTPUTS)
from auditor.scan import write_findings_csv
from auditor.schema import parse_slither_json
from schemas.proposal_validation import validate_proposal


class FindingRecordsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.provenance = {"long_version": "0.5.17+commit.d19bba13", "executable": "bin/solc.exe",
                           "extracted_sha256": {"bin/solc.exe": "a" * 64}}
        self.mock = patch("auditor.finding_records.verified_compiler", return_value=(Path("solc.exe"), self.provenance))
        self.mock.start()
        self.addCleanup(self.mock.stop)

    def fixture(self, name="pilot", machine="C:/old", source=b"pragma solidity ^0.5.0; contract X {}", runs=200,
                distinct=False, no_location=False):
        folder = self.root / name
        unit = folder / "sources/001"
        unit.mkdir(parents=True)
        cwd = machine + "/run/sources/001"
        target = cwd + "/x.sol"
        env = {"compiler_provenance": self.provenance, "compiler_version": "Version: 0.5.17+commit.d19bba13.Windows.msvc",
               "compiler_path": machine + "/solc.exe", "executable": machine + "/python.exe", "slither": "0.11.6",
               "packages": [{"name": "slither-analyzer", "version": "0.11.6"}, {"name": "crytic-compile", "version": "0.4.2"}],
               "compiler_settings": {"optimizer_enabled": False, "optimizer_runs": runs, "evm_version": "petersburg",
                                     "remappings": [], "compilation_interface": "crytic-compile native solc combined-json"}}
        args = f"--evm-version petersburg --optimize-runs {runs}"
        cmd = [env["executable"], "-B", "-m", "slither", target, "--solc", env["compiler_path"], "--solc-args", args,
               "--json", cwd + "/slither.json", "--disable-color", "--fail-none"]
        detector = {"check": "reentrancy-eth", "impact": "High", "confidence": "Medium", "id": "raw-id",
                    "description": "Warning in x.sol", "reference": "https://example.com/rule", "elements": []}
        if not no_location:
            detector["elements"] = [{"type": "node", "name": "call", "source_mapping": {"filename_relative": "x.sol",
                                    "filename_absolute": target, "filename_short": "x.sol", "is_dependency": False,
                                    "lines": [1], "start": 0, "length": 10}}]
        second = copy.deepcopy(detector)
        if distinct:
            second["description"] += " distinct warning"
        doc = {"success": True, "results": {"detectors": [detector, second]}}
        rows = parse_slither_json(doc, "x", "x.sol")
        (unit / "x.sol").write_bytes(source)
        (unit / "slither.json").write_bytes(canonical(doc))
        (unit / "findings.json").write_bytes(canonical(rows))
        (unit / "stdout.txt").write_text(f"'{env['compiler_path']} {target} --combined-json {OUTPUTS} {args} --allow-paths .,{cwd}' running\n", encoding="utf-8")
        write_findings_csv(rows, unit / "findings.csv")
        write_findings_csv(rows, folder / "findings.csv")
        (folder / "environment.json").write_bytes(canonical(env))
        record = {"source_path": "auditor/corpus/x.sol", "source_sha256": digest(source), "command": cmd,
                  "cwd": cwd, "status": "success_findings", "exit_code": 0, "finding_rows": 2,
                  "first_csv_record": 1, "artifact_directory": "sources/001",
                  "environment_sha256": digest(canonical(env)),
                  "artifact_hashes": {p.name: digest(p.read_bytes()) for p in unit.iterdir()}}
        manifest = {"format_version": 1, "selected_sources": 1, "finding_rows": 2, "records": [record],
                    "environment_sha256": digest(canonical(env)), "findings_csv_sha256": digest((folder / "findings.csv").read_bytes())}
        (folder / "manifest.json").write_bytes(canonical(manifest))
        return folder

    def test_repeat_and_relocate_machine_paths(self):
        a = self.fixture()
        b = self.fixture("moved", machine="D:/another/user/run")
        first = adapt(a, "compiler")
        self.assertEqual(first[:4], adapt(a, "compiler")[:4])
        second = adapt(b, "compiler")
        for i in range(3):
            self.assertEqual(set(first[i]), set(second[i]))
        # Raw evidence changes with machine paths; identity does not.
        self.assertNotEqual(first[3][0]["raw_record_ref"], second[3][0]["raw_record_ref"])

    def test_source_and_settings_change_ids(self):
        a = adapt(self.fixture(), "compiler")
        b = adapt(self.fixture("bytes", source=b"contract Y {}"), "compiler")
        c = adapt(self.fixture("settings", runs=500), "compiler")
        for i in range(3):
            self.assertNotEqual(set(a[i]), set(b[i]))
        self.assertEqual(a[0], c[0])
        self.assertNotEqual(set(a[1]), set(c[1]))
        self.assertNotEqual(set(a[2]), set(c[2]))

    def test_compiler_binary_changes_build_and_finding(self):
        a = adapt(self.fixture(), "compiler")
        self.provenance["extracted_sha256"]["bin/solc.exe"] = "b" * 64
        b = adapt(self.fixture("compiler-change"), "compiler")
        self.assertEqual(a[0], b[0])
        self.assertNotEqual(set(a[1]), set(b[1]))
        self.assertNotEqual(set(a[2]), set(b[2]))

    def test_staging_uses_short_artifacts_parent(self):
        factory = tempfile.TemporaryDirectory
        with patch("auditor.finding_records.tempfile.TemporaryDirectory", wraps=factory) as staging:
            export(self.root, self.fixture(), "compiler", "long-run-name")
        self.assertEqual(staging.call_args.kwargs["dir"], self.root / "artifacts")

    def test_relative_source_path_rejects_traversal(self):
        folder = self.fixture()
        manifest = json.loads((folder / "manifest.json").read_bytes())
        manifest["records"][0]["source_path"] = "../x.sol"
        (folder / "manifest.json").write_bytes(canonical(manifest))
        with self.assertRaisesRegex(ValueError, "Unsafe relative path"):
            adapt(folder, "compiler")

    def test_missing_settings_is_not_guessed(self):
        folder = self.fixture()
        manifest = json.loads((folder / "manifest.json").read_bytes())
        env = json.loads((folder / "environment.json").read_bytes())
        del env["compiler_settings"]["optimizer_enabled"]
        raw = canonical(env)
        (folder / "environment.json").write_bytes(raw)
        manifest["environment_sha256"] = digest(raw)
        manifest["records"][0]["environment_sha256"] = digest(raw)
        (folder / "manifest.json").write_bytes(canonical(manifest))
        with self.assertRaisesRegex(ValueError, "compiler settings"):
            adapt(folder, "compiler")

    def test_distinct_raw_observations_with_same_normalized_row_and_id(self):
        result = adapt(self.fixture(distinct=True), "compiler")
        self.assertEqual(len(result[2]), 2)
        self.assertEqual(result[3][0]["normalized"], result[3][1]["normalized"])

    def test_duplicates_and_schema_and_export(self):
        path, report = export(self.root, self.fixture(), "compiler", "export")
        self.assertEqual(report["observation_count"], 2)
        self.assertEqual(report["unique_finding_count"], 1)
        findings = [json.loads(s) for s in (path / "findings.jsonl").read_bytes().splitlines()]
        validate_proposal("Finding", findings[0])
        self.assertEqual(len(findings[0]["scanner"]), 2)
        mappings = [json.loads(s) for s in (path / "observations.jsonl").read_bytes().splitlines()]
        self.assertEqual([m["csv_record"] for m in mappings], [1, 2])
        for name, sha in report["files_sha256"].items():
            self.assertEqual(digest((path / name).read_bytes()), sha)
        with self.assertRaisesRegex(ValueError, "fresh"):
            export(self.root, self.root / "pilot", "compiler", "export")

    def test_unavailable_location(self):
        result = adapt(self.fixture(no_location=True), "compiler")
        finding = next(iter(result[2].values()))
        self.assertIsNone(finding["location"]["start_line"])
        self.assertEqual(result[3][0]["location_status"], "unavailable")
        validate_proposal("Finding", finding)

    def test_missing_metadata_fails_clearly(self):
        folder = self.fixture()
        manifest = json.loads((folder / "manifest.json").read_bytes())
        del manifest["records"][0]["command"]
        (folder / "manifest.json").write_bytes(canonical(manifest))
        with self.assertRaisesRegex(ValueError, "Missing or malformed identity evidence"):
            export(self.root, folder, "compiler", "bad")

    def test_missing_actual_invocation_not_replaced_with_config(self):
        folder = self.fixture()
        m = json.loads((folder / "manifest.json").read_bytes())
        (folder / "sources/001/stdout.txt").write_bytes(b"")
        m["records"][0]["artifact_hashes"]["stdout.txt"] = digest(b"")
        (folder / "manifest.json").write_bytes(canonical(m))
        with self.assertRaisesRegex(ValueError, "actual compiler invocation"):
            adapt(folder, "compiler")

    def test_tampered_source_is_rejected(self):
        folder = self.fixture()
        (folder / "sources/001/x.sol").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            adapt(folder, "compiler")

    def test_paths_and_domains_distinguish_same_bytes(self):
        self.assertNotEqual(identity("source", {"path": "a/x.sol", "sha256": "a" * 64}),
                            identity("source", {"path": "b/x.sol", "sha256": "a" * 64}))
        self.assertNotEqual(identity("source", {}), identity("build", {}))


if __name__ == "__main__":
    unittest.main()
