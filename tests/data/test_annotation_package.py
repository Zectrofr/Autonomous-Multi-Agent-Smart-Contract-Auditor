import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from data.annotation_report import export_package, verify_package
from data.corpus_inventory import fingerprint


class AnnotationPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "data").mkdir()
        corpus = self.root / "auditor/corpus"
        corpus.mkdir(parents=True)
        self.source = corpus / "a.sol"
        self.source.write_bytes(b"one\r\ntwo\r\nthree\r\n")
        self.annotation = corpus / "a.labels.json"
        self.annotation.write_text(json.dumps({"contract": "a", "origin": "fixture",
                                              "bug_type": "Re-entrancy", "bug_lines": [3]}))
        self.csv = self.root / "data/findings.csv"
        self.csv.write_bytes(b"contract,line,source,detector_id\r\n"
                             b"a,3,slither,reentrancy-eth\r\n"
                             b"a,3,slither,reentrancy-eth\r\n"
                             b"a,,slither,reentrancy-eth\r\n"
                             b"missing,3,slither,reentrancy-eth\r\n")
        self.destination = self.root / "data/review"

    def export(self):
        return export_package(self.root, "data/review")

    def rewrite_output(self, name, payload):
        (self.destination / name).write_bytes(payload)
        path = self.destination / "manifest.json"
        manifest = json.loads(path.read_bytes())
        manifest["outputs"][name] = fingerprint(payload)
        path.write_text(json.dumps(manifest))

    def test_export_verify_duplicates_and_reproducibility(self):
        self.export()
        summary = verify_package(self.destination)
        self.assertEqual(summary["finding_rows"], 4)
        self.assertEqual(summary["annotation_outcomes"], {
            "line_and_category_match": 2, "location_unavailable": 1, "annotation_unavailable": 1})
        records = [json.loads(line) for line in (self.destination / "findings.jsonl").read_text().splitlines()]
        self.assertEqual([r["csv_record_number"] for r in records], [1, 2, 3, 4])
        self.assertEqual(dict(records[0], csv_record_number=2), records[1])
        manifest = json.loads((self.destination / "manifest.json").read_bytes())
        self.assertEqual(manifest["input_csv"]["sha256"], fingerprint(self.csv.read_bytes()))
        entry = manifest["corpus"]["files"][0]
        self.assertEqual(entry["source_sha256"], fingerprint(self.source.read_bytes()))
        self.assertEqual(entry["annotation_sha256"], fingerprint(self.annotation.read_bytes()))
        self.assertEqual(entry["source_path"], "a.sol")
        other = export_package(self.root, "data/review-again")
        for name in ("manifest.json", "summary.json", "findings.jsonl"):
            self.assertEqual((other / name).read_bytes(), (self.destination / name).read_bytes())

    def test_hashes_describe_bytes_processed_even_if_inputs_change_after_read(self):
        originals = {path: path.read_bytes() for path in (self.csv, self.source, self.annotation)}
        read_bytes = Path.read_bytes
        calls = []

        def changing_read(path):
            payload = read_bytes(path)
            if path in originals:
                calls.append(path)
                path.write_bytes(b"changed after read")
            return payload

        with patch.object(Path, "read_bytes", changing_read):
            self.export()
        self.assertEqual(len(calls), 3)
        self.assertEqual(verify_package(self.destination)["annotation_outcomes"]["line_and_category_match"], 2)
        manifest = json.loads((self.destination / "manifest.json").read_bytes())
        self.assertEqual(manifest["input_csv"]["sha256"], fingerprint(originals[self.csv]))
        entry = manifest["corpus"]["files"][0]
        self.assertEqual(entry["source_sha256"], fingerprint(originals[self.source]))
        self.assertEqual(entry["annotation_sha256"], fingerprint(originals[self.annotation]))

    def test_missing_package_files(self):
        self.export()
        for name in ("manifest.json", "findings.jsonl", "summary.json"):
            with self.subTest(name=name):
                path = self.destination / name
                payload = path.read_bytes()
                path.unlink()
                with self.assertRaisesRegex(ValueError, "Invalid review package"):
                    verify_package(self.destination)
                path.write_bytes(payload)

    def test_modified_outputs(self):
        self.export()
        for name in ("findings.jsonl", "summary.json"):
            with self.subTest(name=name):
                path = self.destination / name
                payload = path.read_bytes()
                path.write_bytes(payload + b" ")
                with self.assertRaisesRegex(ValueError, "hash mismatch"):
                    verify_package(self.destination)
                path.write_bytes(payload)

    def test_inconsistent_summary_even_with_updated_hash(self):
        self.export()
        summary = verify_package(self.destination)
        summary["annotation_outcomes"]["line_and_category_match"] = 1
        self.rewrite_output("summary.json", json.dumps(summary).encode())
        with self.assertRaisesRegex(ValueError, "reconcile"):
            verify_package(self.destination)

    def test_record_numbers_must_be_unique_contiguous_and_ordered(self):
        self.export()
        rows = [json.loads(line) for line in (self.destination / "findings.jsonl").read_text().splitlines()]
        for numbers in ([1, 1, 3, 4], [1, 3, 4, 5], [2, 1, 3, 4]):
            with self.subTest(numbers=numbers):
                payload = "".join(json.dumps(dict(row, csv_record_number=n)) + "\n"
                                  for row, n in zip(rows, numbers)).encode()
                self.rewrite_output("findings.jsonl", payload)
                with self.assertRaisesRegex(ValueError, "record number/order"):
                    verify_package(self.destination)

    def test_existing_destination_is_not_overwritten(self):
        self.destination.mkdir()
        sentinel = self.destination / "keep.txt"
        sentinel.write_bytes(b"existing work")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.export()
        self.assertEqual(sentinel.read_bytes(), b"existing work")
        self.assertEqual(list(self.destination.iterdir()), [sentinel])

    def test_rejects_collisions_and_paths_outside_repository(self):
        for destination in ("data/findings.csv", "auditor/corpus/new", "auditor", "../outside"):
            with self.subTest(destination=destination), self.assertRaises(ValueError):
                export_package(self.root, destination)

    def test_failed_validation_does_not_publish_or_leave_temporary_files(self):
        before = set((self.root / "data").iterdir())
        with patch("data.annotation_report.verify_package", side_effect=ValueError("validation failed")):
            with self.assertRaisesRegex(ValueError, "validation failed"):
                self.export()
        self.assertEqual(set((self.root / "data").iterdir()), before)

    def assert_metadata_rejected(self, cases, message):
        self.export()
        path = self.destination / "manifest.json"
        original = path.read_bytes()
        for keys, value in cases:
            with self.subTest(keys=keys, value=value):
                manifest = json.loads(original)
                target = manifest
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = value
                path.write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, message):
                    verify_package(self.destination)

    def test_malformed_manifest_hashes(self):
        paths = [("input_csv", "sha256"), ("corpus", "files", 0, "source_sha256"),
                 ("corpus", "files", 0, "annotation_sha256"),
                 ("outputs", "findings.jsonl"), ("outputs", "summary.json")]
        self.assert_metadata_rejected(
            [(path, value) for path in paths for value in (None, 17, "a" * 63, "a" * 65, "g" * 64, "a" * 63 + "\n")],
            "64-character hexadecimal SHA-256")

    def test_unsafe_manifest_paths(self):
        paths = [("input_csv", "path"), ("corpus", "path"),
                 ("corpus", "files", 0, "source_path"), ("corpus", "files", 0, "annotation_path")]
        unsafe = ("/absolute", "C:/absolute", "C:relative", "\\\\server\\share", "../outside",
                  "nested/../outside", "nested\\..\\outside", "./a.sol", "a//b.sol", "", None)
        self.assert_metadata_rejected([(path, value) for path in paths for value in unsafe],
                                      "safe relative POSIX path")

    def test_duplicate_source_entries(self):
        self.export()
        path = self.destination / "manifest.json"
        manifest = json.loads(path.read_bytes())
        manifest["corpus"]["files"].append(dict(manifest["corpus"]["files"][0]))
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "duplicate source path"):
            verify_package(self.destination)

    def test_inconsistent_annotation_metadata(self):
        prefix = ("corpus", "files", 0)
        self.assert_metadata_rejected([
            (prefix + ("annotation_status",), "unknown"),
            (prefix + ("annotation_status",), "missing"),
            (prefix + ("annotation_status",), None),
            (prefix + ("annotation_sha256",), None),
            (prefix + ("annotation_path",), "other.labels.json"),
            (prefix + ("annotation_path",), None),
        ], "Invalid review package: Manifest")

    def test_policy_mismatch(self):
        self.assert_metadata_rejected([
            (("classification_policy", "version"), 2),
            (("classification_policy", "version"), True),
            (("classification_policy", "slither_reentrancy_detectors"), []),
            (("classification_policy", "slither_reentrancy_detectors"), ["invented-rule"]),
            (("classification_policy", "slither_reentrancy_detectors"), "reentrancy-eth"),
        ], "policy")

    def test_required_sections_and_versions(self):
        self.export()
        path = self.destination / "manifest.json"
        original = path.read_bytes()
        for section in json.loads(original):
            with self.subTest(section=section):
                manifest = json.loads(original)
                del manifest[section]
                path.write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, "missing fields"):
                    verify_package(self.destination)
        for version in (2, True, "1", None):
            with self.subTest(version=version):
                manifest = json.loads(original)
                manifest["package_format_version"] = version
                path.write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, "Unsupported package format version"):
                    verify_package(self.destination)

    def test_malformed_section_types(self):
        self.assert_metadata_rejected([
            (("input_csv",), []), (("corpus",), None), (("corpus", "files"), {}),
            (("corpus", "files", 0), "not an entry"), (("classification_policy",), []),
            (("outputs",), None), (("limitations",), "not a list"),
        ], "Invalid review package: Manifest")

    def test_missing_and_invalid_annotations_verify_without_live_inputs(self):
        self.annotation.unlink()
        missing = self.export()
        self.annotation.write_bytes(b"invalid annotation")
        invalid = export_package(self.root, "data/invalid-review")
        self.csv.unlink()
        self.source.unlink()
        self.annotation.unlink()
        for package, status in ((missing, "missing"), (invalid, "invalid")):
            with self.subTest(status=status):
                self.assertEqual(verify_package(package)["finding_rows"], 4)
                path = package / "manifest.json"
                manifest = json.loads(path.read_bytes())
                entry = manifest["corpus"]["files"][0]
                self.assertEqual(entry["annotation_status"], status)
                entry["annotation_sha256"] = "a" * 64 if status == "missing" else None
                path.write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, "Invalid review package: Manifest"):
                    verify_package(package)

    def test_uppercase_fingerprints_and_reordered_policy_are_valid(self):
        self.export()
        path = self.destination / "manifest.json"
        manifest = json.loads(path.read_bytes())
        manifest["input_csv"]["sha256"] = manifest["input_csv"]["sha256"].upper()
        for name in manifest["outputs"]:
            manifest["outputs"][name] = manifest["outputs"][name].upper()
        manifest["classification_policy"]["slither_reentrancy_detectors"].reverse()
        path.write_text(json.dumps(manifest))
        self.assertEqual(verify_package(self.destination)["finding_rows"], 4)
        manifest["classification_policy"]["slither_reentrancy_detectors"].append("reentrancy-eth")
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "detector list"):
            verify_package(self.destination)
