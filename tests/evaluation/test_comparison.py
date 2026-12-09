"""Synthetic fixtures test plumbing only; no model-performance claims."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from auditor.finding_records import canonical, digest
from eval.comparison import (ARMS, CONFIG, FEATURES, MODEL_VERSION, NODE_FEATURES,
                             execute, read_handoff, run, validate_inputs)


def fixture():
    pool, labels, assignments, records = {}, [], [], []
    for n in range(7):
        fid = str(n)
        source, build = "s" + fid, "b" + fid
        pool[fid] = {"finding": {"source_id": source, "build_id": build},
                     "severities": ["High"], "observations": [{"cohort": "selected_pilot", "review_status": "unknown"}]}
        assignments.append(dict(finding_id=fid, family_id="family" + fid,
            split=("train" if n < 2 else "validation" if n < 4 else "test"),
            lineage_status="reviewed", evidence_refs=["evidence.txt"]))
        labels.append(dict(schema_version="0.1.0-proposal", label_id="label" + fid,
            finding_id=fid, attempt_ids=[], label_value="UNLABELED" if n == 6 else "POSITIVE" if n % 2 else "NEGATIVE_SCOPE",
            label_source=dict(kind="BENCHMARK_ADJUDICATION", evidence_refs=["evidence.txt"],
                reviewer_id="synthetic-reviewer", reviewed_at="2026-01-01T00:00:00Z", supersedes_label_id=None),
            review_status="PENDING" if n == 6 else "APPROVED",
            scope=dict(source_id=source, build_id=build, property_id="property", environment_id="env", attacker_model_ref="scope")))
        records.append(dict(finding_id=fid, source_id=source, build_id=build, features=[0]*len(FEATURES),
            graph=dict(nodes=[[0]*len(NODE_FEATURES)], edges=[], extractor_version="synthetic-v1",
                evidence_ref="evidence.txt", truncated=False, unresolved_calls=False, delegatecalls=False, storage_aliasing=False)))
    protocol = dict(frozen=True, reviewer_id="synthetic-reviewer", arms=ARMS, model_config=CONFIG,
        model_version=MODEL_VERSION, seeds=[1, 2, 3], k=2, bootstrap_replicates=100,
        per_candidate_ceilings=dict(attempts=1, tokens=100, wall_time_ms=1000),
        scope=dict(property_id="property", environment_id="env", attacker_model_ref="scope"))
    documents = {"protocol.json": protocol, "labels.json": labels,
        "splits.json": dict(frozen=True, reviewer_id="synthetic-reviewer", provenance_refs=["evidence.txt"], assignments=assignments),
        "features.json": dict(stage="pre_execution", reviewer_id="synthetic-reviewer", evidence_refs=["evidence.txt"],
             feature_names=FEATURES, node_feature_names=NODE_FEATURES, records=records)}
    index = b'{"packages":[]}'
    manifest = dict(format_version=1, owner="member1", frozen=True, synthetic=True,
                    input_index_sha256=digest(index), provenance_refs=["evidence.txt"])
    return pool, index, manifest, documents


def snapshots(documents):
    return {**{name: canonical(data) for name, data in documents.items()}, "evidence.txt": b"SYNTHETIC plumbing only"}


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.pool, self.index, self.manifest, self.docs = fixture()

    def validate(self):
        return validate_inputs(self.pool, self.index, self.manifest, snapshots(self.docs))

    def test_unknown_preserved_and_no_family_creation(self):
        _, assignments, truth, _ = self.validate()
        self.assertIsNone(truth["6"])
        self.assertEqual(len(assignments), 7)

    def test_pending_positive_refused(self):
        self.docs["labels.json"][0]["review_status"] = "PENDING"
        with self.assertRaisesRegex(ValueError, "Unreviewed"):
            self.validate()

    def test_family_and_source_leakage_refused(self):
        for field in ("family", "source"):
            with self.subTest(field=field):
                self.setUp()
                if field == "family":
                    self.docs["splits.json"]["assignments"][4]["family_id"] = "family0"
                else:
                    self.pool["4"]["finding"]["source_id"] = "s0"
                with self.assertRaisesRegex(ValueError, "crosses"):
                    self.validate()

    def test_development_cohort_refused_on_test(self):
        self.pool["4"]["observations"][0]["cohort"] = "development_only"
        with self.assertRaisesRegex(ValueError, "Development"):
            self.validate()

    def test_missing_and_duplicate_assignments(self):
        for duplicate in (True, False):
            self.setUp()
            rows = self.docs["splits.json"]["assignments"]
            rows.append(copy.deepcopy(rows[0])) if duplicate else rows.pop()
            with self.assertRaises(ValueError):
                self.validate()

    def test_scope_hash_and_evidence_failures(self):
        for change in ("scope", "hash", "evidence"):
            self.setUp()
            if change == "scope":
                self.docs["labels.json"][0]["scope"]["build_id"] = "wrong"
            elif change == "hash":
                self.manifest["input_index_sha256"] = "0"*64
            else:
                self.manifest["provenance_refs"] = ["missing"]
            with self.assertRaises(ValueError):
                self.validate()

    def test_feature_leakage_and_slice_flags(self):
        for change in ("leakage", "flags", "edge", "missing"):
            self.setUp()
            features = self.docs["features.json"]
            if change == "leakage":
                features["feature_names"] = ["verdict"]
            elif change == "flags":
                del features["records"][0]["graph"]["truncated"]
            elif change == "edge":
                features["records"][0]["graph"]["edges"] = [[0, 99, 0]]
            else:
                features["records"].pop()
            with self.assertRaises(ValueError):
                self.validate()

    def test_seed_and_budget_gate(self):
        for key, value in (("seeds", [1]), ("k", 0), ("per_candidate_ceilings", {"attempts": -1})):
            self.setUp()
            self.docs["protocol.json"][key] = value
            with self.assertRaises(ValueError):
                self.validate()

    def test_real_loader_rejects_synthetic_and_modified_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = snapshots(self.docs)
            for name, raw in data.items():
                (root/name).write_bytes(raw)
            self.manifest["files_sha256"] = {name:digest(raw) for name, raw in data.items()}
            path = root/"manifest.json"
            path.write_bytes(canonical(self.manifest))
            with self.assertRaisesRegex(ValueError, "Synthetic"):
                read_handoff(path)
            # A deliberate loader-only flag change tests byte integrity, not real training.
            self.manifest["synthetic"] = False
            path.write_bytes(canonical(self.manifest))
            (root/"labels.json").write_bytes(b"[]")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                read_handoff(path)

    def test_missing_handoff_blocks_without_backend(self):
        with tempfile.TemporaryDirectory() as tmp, patch("eval.comparison.load_combined", return_value=(self.pool, self.index)), patch("eval.comparison.fit_scores") as backend:
            path, report = run(tmp, None, "gate")
            backend.assert_not_called()
            self.assertFalse(report["model_evaluation_ran"])
            self.assertIsNone(report["metrics"])
            self.assertEqual(report["observation_count"], 7)
            self.assertTrue((path/"manifest.json").exists())
            with self.assertRaises(ValueError):
                run(tmp, None, "gate")

    def test_malformed_handoff_records_block_without_backend(self):
        for n, malformed in enumerate(([], None, {"format_version": 999})):
            with tempfile.TemporaryDirectory() as tmp, patch("eval.comparison.load_combined", return_value=(self.pool, self.index)), patch("eval.comparison.fit_scores") as backend:
                handoff = Path(tmp)/"handoff.json"
                handoff.write_bytes(canonical(malformed))
                _, report = run(tmp, None, "malformed" + str(n), handoff)
                backend.assert_not_called()
                self.assertEqual(report["status"], "BLOCKED")
                self.assertTrue(report["blockers"][0].startswith("INPUT_GATE:"))
                self.assertIsNone(report["metrics"])

    def test_absent_label_remains_unknown(self):
        self.docs["labels.json"].pop()
        _, _, truth, _ = self.validate()
        self.assertIsNone(truth["6"])

    def test_orchestration_is_repeatable_and_trains_only_known_training_ids(self):
        protocol, assignments, truth, features = self.validate()
        def fake(rows, train, predict, labels, seed, output):
            self.assertEqual(train, ["0", "1"])
            self.assertEqual(predict, ["4", "5", "6"])
            return {name: {i: float(i) for i in predict} for name in ARMS[2:]}, {"fixture": True}
        outputs = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as tmp, patch("eval.comparison.fit_scores", side_effect=fake):
                files, report = {}, {}
                execute(self.pool, protocol, assignments, truth, features, Path(tmp), files, report)
                outputs.append(files)
                for raw in files.values():
                    records = [json.loads(line) for line in raw.splitlines()]
                    self.assertEqual(len(records), 3)
                    self.assertEqual(next(r for r in records if r["finding_id"] == "6")["truth"], None)
        self.assertEqual(*outputs)
        # All transient metrics are discarded. These are not model performance.
