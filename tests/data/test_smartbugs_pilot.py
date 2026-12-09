import json
import tempfile
import unittest
from pathlib import Path

from data.smartbugs_pilot import (
    API_TREE, RAW_BASE, REPOSITORY, REVISION, annotation_index, git_blob_sha,
    cross_dataset_duplicates, resolve_dependencies, select_pilot, source_groups,
    verify_snapshot,
)
from auditor.finding_records import digest


class SmartBugsPilotTests(unittest.TestCase):
    def test_pinned_snapshot_checks_urls_git_blob_and_sha256(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "repository").mkdir()
            raw = b"pragma solidity ^0.4.0;\n"
            (root / "repository" / "A.sol").write_bytes(raw)
            manifest = {
                "format_version": 1, "repository": REPOSITORY, "revision": REVISION,
                "tree_url": API_TREE, "source_base_url": RAW_BASE,
                "file_count": 1, "total_bytes": len(raw),
                "files": [{"path": "A.sol", "url": RAW_BASE + "A.sol", "revision": REVISION,
                           "git_blob_sha1": git_blob_sha(raw), "size": len(raw), "sha256": digest(raw)}],
            }
            (root / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")
            pinned, entries = verify_snapshot(root)
            self.assertEqual(pinned["revision"], REVISION)
            self.assertEqual(entries["A.sol"], raw)
            manifest["files"][0]["url"] = "https://example.invalid/A.sol"
            (root / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unpinned"):
                verify_snapshot(root)

    def test_annotation_index_preserves_taxonomy_and_lines(self):
        entries = {"vulnerabilities.json": json.dumps([
            {"path": "dataset/case.sol", "vulnerabilities": [
                {"category": "reentrancy", "lines": [10, 11]},
                {"category": "access_control", "lines": [21]},
            ]},
        ]).encode()}
        record = annotation_index(entries)["dataset/case.sol"]["record"]
        self.assertEqual([x["category"] for x in record["vulnerabilities"]], ["reentrancy", "access_control"])
        self.assertEqual(record["vulnerabilities"][0]["lines"], [10, 11])

    def test_exact_and_newline_normalized_copies_are_linked(self):
        rows = [
            {"unit_id": "a", "entrypoint": "a.sol", "entry_sha256": "1", "normalized_sha256": "n", "project_origin_key": None},
            {"unit_id": "b", "entrypoint": "b.sol", "entry_sha256": "2", "normalized_sha256": "n", "project_origin_key": None},
            {"unit_id": "c", "entrypoint": "c.sol", "entry_sha256": "2", "normalized_sha256": "n", "project_origin_key": None},
        ]
        groups, links = source_groups(rows)
        self.assertEqual(groups["a"], groups["b"])
        self.assertEqual(groups["b"], groups["c"])
        self.assertEqual({x["kind"] for x in links}, {"newline_normalized_duplicate", "exact_duplicate"})

    def test_cross_dataset_copies_keep_both_provenance_records(self):
        rows = [
            {"unit_id": "dev", "dataset": "SolidiFI-benchmark", "entry_sha256": "a",
             "normalized_sha256": "same"},
            {"unit_id": "curated", "dataset": "SmartBugs Curated", "entry_sha256": "b",
             "normalized_sha256": "same"},
        ]
        groups = cross_dataset_duplicates(rows)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["unit_ids"], ["curated", "dev"])
        self.assertEqual(groups[0]["kind"], "newline_normalized_duplicate")
        self.assertEqual(len(rows), 2)

    def test_shared_explicit_origin_links_groups_transitively(self):
        rows = [
            {"unit_id": "a", "entrypoint": "a.sol", "entry_sha256": "1", "normalized_sha256": "1", "project_origin_key": "github:x/y"},
            {"unit_id": "b", "entrypoint": "b.sol", "entry_sha256": "2", "normalized_sha256": "2", "project_origin_key": "github:x/y"},
            {"unit_id": "c", "entrypoint": "c.sol", "entry_sha256": "2", "normalized_sha256": "2", "project_origin_key": None},
        ]
        groups, links = source_groups(rows)
        self.assertEqual(len({groups[x] for x in ("a", "b", "c")}), 1)
        self.assertTrue(any(x["kind"] == "shared_upstream_project_origin" for x in links))

    def test_selection_is_order_independent_and_covers_available_tags(self):
        rows = [
            {"unit_id": "u1", "entrypoint": "a.sol", "original_taxonomy": ["reentrancy"], "compiler_constraints_raw": ["^0.4.0"]},
            {"unit_id": "u2", "entrypoint": "b.sol", "original_taxonomy": ["access_control"], "compiler_constraints_raw": ["^0.5.0"]},
            {"unit_id": "u3", "entrypoint": "c.sol", "original_taxonomy": ["reentrancy"], "compiler_constraints_raw": ["^0.4.0"]},
        ]
        one, report_one = select_pilot(rows, 2, 41)
        two, report_two = select_pilot(list(reversed(rows)), 2, 41)
        self.assertEqual([x["unit_id"] for x in one], [x["unit_id"] for x in two])
        self.assertEqual(report_one, report_two)
        self.assertEqual(set(report_one["covered_categories"]), {"reentrancy", "access_control"})
        self.assertEqual(set(report_one["covered_pragmas"]), {"^0.4.0", "^0.5.0"})

    def test_missing_import_remains_explicit(self):
        sources = {"dataset/A.sol": b'pragma solidity ^0.4.0; import "./Missing.sol";'}
        resolved, missing = resolve_dependencies("dataset/A.sol", sources)
        self.assertEqual(resolved, ["dataset/A.sol"])
        self.assertEqual(missing, ["./Missing.sol"])


if __name__ == "__main__":
    unittest.main()
