"""P5 retrain: verifier-label snapshot merge rules, override / conflict / join counts, no test-family leak, snapshot
hash in the models manifest, and a tiny end-to-end retrain (synthetic data only)."""
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import p43_synthetic as syn  # noqa: E402
from triage import ml_data, p5_retrain  # noqa: E402
from triage.ml_data import file_sha256  # noqa: E402


def vlab(fid, value, status="APPROVED", lid=None, supersedes=None):
    lab = syn.label(fid, value, status=status, lid=lid)
    lab["label_source"]["supersedes_label_id"] = supersedes
    return lab


def bench(fid, value):
    lab = syn.label(fid, "POSITIVE", lid=f"b-{fid}")
    lab["attempt_ids"], lab["label_value"] = [], value
    lab["label_source"]["kind"] = "BENCHMARK_ADJUDICATION"
    if value == "BENCHMARK_UNMATCHED":
        lab["scope"]["property_id"] = "solidifi:unmatched:Re-entrancy"
    return lab


class VerifierLabels(unittest.TestCase):
    def test_only_approved_positive_and_negative_scope_count(self):
        recs = [vlab("a", "POSITIVE"), vlab("b", "NEGATIVE_SCOPE"), vlab("c", "UNLABELED", status="PENDING"),
                vlab("d", "UNLABELED", status="APPROVED"), bench("e", "POSITIVE")]
        labels, rep = p5_retrain.verifier_labels(recs)
        self.assertEqual(labels, {"a": 1, "b": 0})           # UNLABELED / pending never become negatives
        self.assertEqual(rep["ignored:not_verifier_source"], 1)
        self.assertEqual(rep["ignored:status_PENDING"], 1)
        self.assertEqual(rep["ignored:UNLABELED"], 1)

    def test_string_label_source_verifier_is_accepted(self):
        rec = {"schema_version": "0.1.0-proposal", "label_id": "x", "finding_id": "a", "attempt_ids": ["t"],
               "label_value": "POSITIVE", "label_source": "verifier", "scope": {}, "review_status": "APPROVED"}
        self.assertEqual(p5_retrain.verifier_labels([rec])[0], {"a": 1})

    def test_conflicts_excluded_and_superseded_ignored(self):
        recs = [vlab("a", "POSITIVE", lid="l1"), vlab("a", "NEGATIVE_SCOPE", lid="l2"),
                vlab("b", "POSITIVE", lid="old"), vlab("b", "NEGATIVE_SCOPE", lid="new", supersedes="old")]
        labels, rep = p5_retrain.verifier_labels(recs)
        self.assertEqual(labels, {"b": 0})
        self.assertEqual(rep["conflicting_finding_ids"], ["a"])
        self.assertEqual(rep["ignored:superseded"], 1)


class Merge(unittest.TestCase):
    def setUp(self):
        self.findings = {f: {"source_id": f"s-{f}"} for f in ("p", "n", "u", "t", "k")}
        self.sf = {"s-p": "A", "s-n": "A", "s-u": "B", "s-t": "T", "s-k": "A"}
        self.fs = {"A": "train", "B": "validation", "T": "test"}

    def test_overrides_counted_and_unjoined_reported(self):
        bench_labels = {"p": 1, "n": 0, "t": 0, "k": 1}
        ver = {"p": 1, "n": 1, "u": 0, "t": 1, "case-finding": 1}
        merged, rep = p5_retrain.make_merge(ver, [])(bench_labels, self.findings, self.sf, self.fs)
        self.assertEqual(merged, {"p": 1, "n": 1, "u": 0, "t": 1, "k": 1})
        self.assertEqual(rep["override_same_value"], 1)
        self.assertEqual(rep["override_changed_value"], 2)
        self.assertEqual(rep["override_changed_by_direction"], {"0->1": 2})
        self.assertEqual(rep["added_without_benchmark_label"], 1)
        self.assertEqual((rep["joined"], rep["not_joined"]), (4, 1))
        self.assertEqual(rep["not_joined_examples"], ["case-finding"])
        self.assertEqual(rep["not_joined_reasons"], {p5_retrain.NOT_IN_TABLE: 1})
        self.assertEqual(rep["joined_by_split"], {"train": 2, "validation": 1, "test": 1, "no_split": 0})
        self.assertEqual(rep["training_rows_contributed"], 2)

    def test_verifier_conflict_drops_the_benchmark_label(self):
        merged, rep = p5_retrain.make_merge({}, ["k"])({"k": 1, "p": 1}, self.findings, self.sf, self.fs)
        self.assertEqual(merged, {"p": 1})
        self.assertEqual(rep["conflict_dropped_benchmark_label"], 1)

    def test_zero_joined_contributes_zero_rows(self):
        merged, rep = p5_retrain.make_merge({"case-only": 1}, [])({"p": 1}, self.findings, self.sf, self.fs)
        self.assertEqual(merged, {"p": 1})
        self.assertEqual((rep["joined"], rep["training_rows_contributed"]), (0, 0))

    def test_no_test_leak_after_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = syn.write_corpus(Path(tmp) / "c", n_families=20)
            test_fams = set(c["families"]["test"])
            test_fid = next(f["finding_id"] for f in c["findings"] if c["source_families"][f["source_id"]] in test_fams)
            merge = p5_retrain.make_merge({test_fid: 1}, [])
            _, data, _, report, _, _ = ml_data.load_inputs(
                c["labels_dir"] / "findings.jsonl", c["labels_dir"] / "labels.jsonl", c["splits"],
                c["labels_dir"] / "source-families.json", None, "verifier,benchmark", "all", label_merge=merge)
            self.assertNotIn(test_fid, [r["finding_id"] for r in data["train"] + data["validation"]])
            self.assertEqual([r["label"] for r in data["test"] if r["finding_id"] == test_fid], [1])
            self.assertEqual(report["merge"]["joined_by_split"]["test"], 1)
            self.assertEqual(report["merge"]["training_rows_contributed"], 0)
            splits = ml_data.load_family_splits(json.loads(c["splits"].read_text(encoding="utf-8")))
            with self.assertRaises(ValueError):
                ml_data.check_no_test_leak({"train": [{"finding_id": test_fid, "family_id": next(iter(test_fams)),
                                                       "label": 1}], "validation": []}, splits)


class Snapshot(unittest.TestCase):
    def test_hash_and_version_and_mismatch_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = syn.write_snapshot(Path(tmp) / "labels" / "v3", [vlab("a", "POSITIVE")], version=3)
            snap = p5_retrain.load_snapshot(d)
            self.assertEqual(snap["info"]["version"], "v3")
            self.assertEqual(snap["info"]["labels_sha256"], file_sha256(d / "labels.jsonl"))
            self.assertTrue(snap["info"]["labels_sha256_checked"])
            bad = syn.write_snapshot(Path(tmp) / "labels" / "v4", [vlab("a", "POSITIVE")], declared_sha="0" * 64)
            with self.assertRaises(ValueError):
                p5_retrain.load_snapshot(bad)


class EndToEnd(unittest.TestCase):
    """Tiny real retrain (1 seed, 1 epoch, 5 resamples, pipeline setting only)."""

    def _run(self, tmp, records, run_id):
        c = syn.write_corpus(Path(tmp) / "c")
        snap = syn.write_snapshot(Path(tmp) / "labels" / "v1", records(c))
        m = p5_retrain.run(run_id, Path(tmp) / "models", c["labels_dir"], [c["scan_dir"]], c["index"], c["splits"],
                           snap, seeds=(0,), epochs=1, n_boot=5, threads=1, settings=["unmatched_as_0"],
                           log=lambda *_: None)
        return m, snap, Path(tmp) / "models" / run_id

    def test_snapshot_hash_recorded_and_rows_counted(self):
        def records(c):
            fams = set(c["families"]["train"])
            train = [f["finding_id"] for f in c["findings"] if c["source_families"][f["source_id"]] in fams]
            return [vlab(train[0], "NEGATIVE_SCOPE", lid="v0"), vlab(train[1], "POSITIVE", lid="v1"),
                    vlab("fd-case-only", "POSITIVE", lid="v2")]
        with tempfile.TemporaryDirectory() as tmp:
            m, snap, root = self._run(tmp, records, "cand")
            self.assertEqual(m["schema"], p5_retrain.MANIFEST_SCHEMA)
            self.assertEqual(m["label_snapshot"]["labels_sha256"], file_sha256(snap / "labels.jsonl"))
            self.assertEqual(m["label_snapshot"]["version"], "v1")
            self.assertFalse(m["selection"]["test_used_for_selection"])
            merge = m["settings"]["unmatched_as_0"]["label_report"]["merge"]
            self.assertEqual((merge["joined"], merge["not_joined"], merge["training_rows_contributed"]), (2, 1, 2))
            disk = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(disk["label_snapshot"], m["label_snapshot"])
            self.assertIn("verifier labels contributed 2 training rows", (root / "report.md").read_text(encoding="utf-8"))
            self.assertIn("pipeline_model", m)

    def test_zero_joined_still_trains_and_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, _, root = self._run(tmp, lambda c: [vlab("fd-case-only", "POSITIVE")], "cand0")
            self.assertTrue(m["settings"]["unmatched_as_0"]["trained"])
            report = (root / "report.md").read_text(encoding="utf-8")
            self.assertIn("verifier labels contributed 0 training rows** (the trained content is benchmark-only)",
                          report)


if __name__ == "__main__":
    unittest.main()
