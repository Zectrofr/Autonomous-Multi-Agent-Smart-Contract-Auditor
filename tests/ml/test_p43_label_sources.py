"""P4.3b: ml_data label sources (verifier default, benchmark by flag, BENCHMARK_UNMATCHED modes, test leak)."""
import copy
import unittest

import p43_synthetic as syn
from triage import ml_data


def bench(fid, value, prop="solidifi:Re-entrancy"):
    lab = syn.label(fid, "POSITIVE", lid=f"b-{fid}-{value}")
    lab["attempt_ids"] = []
    lab["label_value"] = value
    lab["label_source"]["kind"] = "BENCHMARK_ADJUDICATION"
    lab["scope"]["property_id"] = prop
    return lab


RECORDS = [syn.label("v1", "POSITIVE"), syn.label("v2", "NEGATIVE_SCOPE"),
           bench("b1", "POSITIVE"),
           bench("b2", "BENCHMARK_UNMATCHED", "solidifi:unmatched:Re-entrancy"),
           bench("b3", "BENCHMARK_UNMATCHED", "solidifi:unmatched:outside-annotated-types")]


class LabelSources(unittest.TestCase):
    def test_default_is_verifier_only(self):
        labels, report = ml_data.load_labels(RECORDS)
        self.assertEqual(labels, {"v1": 1, "v2": 0})
        self.assertEqual(report["source_not_selected:benchmark"], 3)

    def test_benchmark_flag_adds_positives_only(self):
        labels, report = ml_data.load_labels(RECORDS, "verifier,benchmark")
        self.assertEqual(labels, {"v1": 1, "v2": 0, "b1": 1})
        self.assertEqual(report["benchmark_unmatched_excluded"], 2)
        labels, _ = ml_data.load_labels(RECORDS, ["benchmark"])
        self.assertEqual(labels, {"b1": 1})

    def test_unmatched_modes(self):
        labels, _ = ml_data.load_labels(RECORDS, "benchmark", "annotated-types")
        self.assertEqual(labels, {"b1": 1, "b2": 0})
        labels, _ = ml_data.load_labels(RECORDS, "benchmark", "all")
        self.assertEqual(labels, {"b1": 1, "b2": 0, "b3": 0})
        with self.assertRaises(ValueError):
            ml_data.load_labels(RECORDS, "benchmark", "some")
        with self.assertRaises(ValueError):
            ml_data.load_labels(RECORDS, "verifier,oracle")

    def test_unmatched_is_rejected_for_verifier_records(self):
        bad = syn.label("v3", "POSITIVE")
        bad["label_value"] = "BENCHMARK_UNMATCHED"
        with self.assertRaises(ValueError):
            ml_data.load_labels([bad], "verifier,benchmark", "all")

    def test_test_family_labels_stay_in_test(self):
        findings = ml_data.load_findings([syn.finding(f, f"s-{f}", "reentrancy-eth") for f in ("b1", "v1", "v2")])
        splits = ml_data.load_family_splits({"schema": syn.SPLIT_DOC_SCHEMA,
                                             "families": {"train": ["A"], "validation": ["B"], "test": ["T"]}})
        labels, _ = ml_data.load_labels(RECORDS, "verifier,benchmark")
        data, _ = ml_data.assemble(findings, labels, {"s-b1": "T", "s-v1": "A", "s-v2": "B"}, splits)
        self.assertEqual([r["finding_id"] for r in data["test"]], ["b1"])
        self.assertNotIn("b1", [r["finding_id"] for r in data["train"] + data["validation"]])

    def test_leak_check_rejects_a_test_family_in_train(self):
        data = {"train": [{"finding_id": "x", "family_id": "T", "label": 1}], "validation": [], "test": []}
        with self.assertRaises(ValueError):
            ml_data.check_no_test_leak(data, {"T": "test"})
        ok = copy.deepcopy(data)
        ok["train"][0]["family_id"] = "A"
        ml_data.check_no_test_leak(ok, {"A": "train", "T": "test"})

    def test_cli_defaults(self):
        import argparse
        p = argparse.ArgumentParser()
        ml_data.add_label_arguments(p)
        a = p.parse_args([])
        self.assertEqual((a.label_sources, a.benchmark_unmatched), ("verifier", "exclude"))
        a = p.parse_args(["--label-sources", "verifier,benchmark", "--benchmark-unmatched", "all"])
        self.assertEqual(ml_data.parse_label_sources(a.label_sources), ("verifier", "benchmark"))


if __name__ == "__main__":
    unittest.main()
