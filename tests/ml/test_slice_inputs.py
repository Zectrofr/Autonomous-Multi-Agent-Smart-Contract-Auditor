"""Synthetic preparation fixtures, never model-performance data."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from auditor.finding_records import canonical, digest, identity
from schemas.proposal_validation import validate_proposal
from triage.slice_inputs import prepare_record, run, validate_record


class SliceInputTests(unittest.TestCase):
    def setUp(self):
        self.raw = b"contract Example {}\n"
        self.source = {"files": [{"path": "example.sol", "sha256": digest(self.raw), "size": len(self.raw)}]}
        self.build = dict(source_id=identity("source", self.source), compiler_sha256="a"*64,
                          compiler_version="0.4.24+commit.6ae8fb59", distribution_version="0.4.24+commit.e67f0147",
                          settings=dict(evm_selection="compiler-default", effective_evm=None), imports=[], libraries=[])
        self.finding = dict(schema_version="0.1.0-proposal", finding_id="fixture-finding",
                            source_id=identity("source", self.source), build_id=identity("build", self.build),
                            location=dict(path="example.sol", function=None, start_line=1, end_line=1),
                            category="fixture", scanner=[dict(name="slither", version="fixture", rule_id="fixture", raw_record_ref="raw.json#/results/detectors/0")])
        self.observations = [dict(raw_record_ref="raw.json#/results/detectors/0", input_package="package")]

    def record(self, source_bytes=None):
        return prepare_record(self.finding, self.source, self.build,
                              {"example.sol": self.raw} if source_bytes is None else source_bytes, self.observations)

    def test_determinism_and_schema_compatibility(self):
        validate_proposal("Finding", self.finding)
        self.assertEqual(canonical(self.record()), canonical(self.record()))
        validate_record(self.record())
        self.assertIsNone(self.record()["features"])
        self.assertIsNone(self.record()["graph"])

    def test_distinct_runtime_distribution_and_unknown_default(self):
        row = self.record()
        self.assertNotEqual(row["compiler_runtime_version"], row["build_identity"]["distribution_version"])
        self.assertIsNone(row["build_identity"]["settings"]["effective_evm"])

    def test_missing_location_function_and_source(self):
        self.finding["location"].update(start_line=None, end_line=None)
        self.assertIn("LOCATION_UNAVAILABLE", self.record()["reasons"])
        self.assertIn("FUNCTION_UNAVAILABLE", self.record()["reasons"])
        self.assertIn("SOURCE_UNAVAILABLE", self.record({})["reasons"])

    def test_hash_and_identity_mismatches_fail(self):
        with self.assertRaisesRegex(ValueError, "bytes"):
            self.record({"example.sol": b"different"})
        self.build["compiler_version"] = "wrong"
        with self.assertRaisesRegex(ValueError, "identity"):
            self.record()

    def test_no_review_or_zero_vector_invention(self):
        row = self.record()
        self.assertEqual(row["review_status"], "UNREVIEWED")
        self.assertIsNone(row["reviewer_id"])
        row["reviewer_id"] = "invented-review"
        with self.assertRaises(ValueError):
            validate_record(row)
        row = self.record()
        row["features"] = [0]*5
        with self.assertRaises(ValueError):
            validate_record(row)

    def test_duplicate_observations_preserved(self):
        self.observations.append(copy.deepcopy(self.observations[0]))
        self.assertEqual(len(self.record()["observations"]), 2)

    def test_export_relocation_repeatability_and_missing_source_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root/"package"
            base.mkdir()
            source_name = "sources/" + digest(self.raw) + ".sol"
            files = {"sources.json": canonical({self.finding["source_id"]: self.source}),
                     "builds.json": canonical({self.finding["build_id"]: self.build}), source_name: self.raw}
            for name, raw in files.items():
                path = base/name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(raw)
            manifest = canonical(dict(files_sha256={n:digest(b) for n,b in files.items()}))
            (base/"manifest.json").write_bytes(manifest)
            index = canonical(dict(packages=[dict(path="package", manifest_sha256=digest(manifest))], observation_count=1))
            pool = {self.finding["finding_id"]: dict(finding=self.finding, observations=self.observations)}
            with patch("triage.slice_inputs.load_combined", return_value=(pool,index)):
                a, ma = run(root, None, "first")
                b, mb = run(root, None, "second")
                self.assertEqual(ma, mb)
                self.assertEqual((a/"features-unreviewed.json").read_bytes(), (b/"features-unreviewed.json").read_bytes())
                with self.assertRaises(ValueError):
                    run(root, None, "first")
                (base/source_name).unlink()
                with self.assertRaises(OSError):
                    run(root, None, "missing")
