import unittest

import p43_synthetic as syn
from triage import ml_data
from triage.features import BASE_FEATURE_NAMES, FindingEncoder, base_features, family_stats, load_meta


class LabelPolicyTests(unittest.TestCase):
    def test_only_approved_positive_or_negative_scope_are_labels(self):
        records = [syn.label("f1", "POSITIVE"), syn.label("f2", "NEGATIVE_SCOPE"),
                   syn.label("f3", "UNLABELED", status="PENDING"), syn.label("f4", "UNLABELED", status="APPROVED")]
        labels, report = ml_data.load_labels(records)
        self.assertEqual(labels, {"f1": 1, "f2": 0})
        self.assertEqual(report["not_verified"], 2)

    def test_conflicting_labels_are_excluded_not_resolved(self):
        records = [syn.label("f1", "POSITIVE"), syn.label("f1", "NEGATIVE_SCOPE")]
        labels, report = ml_data.load_labels(records)
        self.assertEqual(labels, {})
        self.assertEqual(report["conflicting_findings_excluded"], 1)

    def test_unknown_findings_stay_unknown_in_splits(self):
        findings = ml_data.load_findings([syn.finding("f1", "s1", "r"), syn.finding("f2", "s2", "r"),
                                          syn.finding("f3", "s3", "r")])
        splits = ml_data.load_family_splits({"schema": syn.SPLIT_DOC_SCHEMA,
                                             "families": {"train": ["A"], "validation": [], "test": []}})
        data, report = ml_data.assemble(findings, {"f1": 1}, {"s1": "A", "s2": "A"}, splits)
        self.assertEqual([r["label"] for r in data["train"]], [1, None])
        self.assertEqual(report["no_family"], 1)

    def test_family_in_two_splits_is_rejected(self):
        with self.assertRaises(ValueError):
            ml_data.load_family_splits({"schema": syn.SPLIT_DOC_SCHEMA,
                                        "families": {"train": ["A"], "validation": ["A"], "test": []}})

    def test_scan_set_rows_map_sources_to_families(self):
        doc = {"fields": ["source_id", "normalised_sha256", "raw_sha256", "family_id", "split"],
               "rows": [["s1", "n", "r", "A", "train"], ["s2", "n2", "r2", "B", "test"]]}
        self.assertEqual(ml_data.load_source_families(doc), {"s1": "A", "s2": "B"})

    def test_refusal_reports_how_many_labels_were_found(self):
        findings, labels, splits, fams, _, _ = syn.dataset(n_families=10, per_family=1, label_fraction=0.5)
        f = ml_data.load_findings(findings)
        lab, _ = ml_data.load_labels(labels)
        data, _ = ml_data.assemble(f, lab, fams["source_families"], ml_data.load_family_splits(splits))
        with self.assertRaisesRegex(ml_data.InsufficientLabels, rf"found {len(lab)} verified labels"):
            ml_data.check_label_sufficiency(data, min_labels=50)


class MetricTests(unittest.TestCase):
    def test_precision_at_k_discloses_unknowns(self):
        rows = [{"finding_id": "a", "label": 1}, {"finding_id": "b", "label": None},
                {"finding_id": "c", "label": 0}, {"finding_id": "d", "label": 1}]
        scores = {"a": 0.9, "b": 0.8, "c": 0.7, "d": 0.1}
        m = ml_data.ranking_metrics(rows, scores, ks=[2, 3])
        self.assertEqual(m["at_k"]["2"], {"k_effective": 2, "positive": 1, "negative": 0, "unknown": 1,
                                          "precision_labeled": 1.0, "precision_lower_bound": 0.5, "recall": 0.5})
        self.assertEqual(m["at_k"]["3"]["precision_labeled"], 0.5)
        self.assertEqual(m["label_coverage"], 0.75)

    def test_average_precision_matches_sklearn(self):
        from sklearn.metrics import average_precision_score
        y = [1, 0, 1, 1, 0, 0, 1, 0]
        s = [0.9, 0.8, 0.8, 0.4, 0.3, 0.3, 0.2, 0.1]
        self.assertAlmostEqual(ml_data.average_precision(y, s), average_precision_score(y, s))
        self.assertIsNone(ml_data.average_precision([1, 1], [0.1, 0.2]))


class FeatureTests(unittest.TestCase):
    def test_meta_refuses_post_execution_fields(self):
        with self.assertRaisesRegex(ValueError, "not allowed"):
            load_meta([{"finding_id": "f1", "verdict": "CONFIRMED"}])

    def test_base_features_shape_and_values(self):
        f = syn.finding("f1", "s1", "reentrancy-eth")
        vec = base_features(f, {"impact": "High", "confidence": "Low", "solc_version": "0.4.24",
                                "source_lines": 0}, {"sources": 3, "findings": 5})
        self.assertEqual(len(vec), len(BASE_FEATURE_NAMES))
        named = dict(zip(BASE_FEATURE_NAMES, vec))
        self.assertEqual((named["impact_rank"], named["confidence_rank"], named["solc_minor"]), (3.0, 0.0, 4.0))
        self.assertEqual(named["span_lines"], 3.0)
        self.assertEqual(named["is_public"], -1.0)

    def test_encoder_vocabulary_from_training_only(self):
        enc = FindingEncoder().fit([syn.finding("f1", "s1", "rule-a")])
        vec = enc.transform(syn.finding("f2", "s2", "rule-b", category="other"))
        named = dict(zip(enc.feature_names(), vec))
        self.assertEqual((named["rule=rule-a"], named["rule=OTHER"], named["category=OTHER"]), (0.0, 1.0, 1.0))

    def test_family_stats_use_no_labels(self):
        findings = ml_data.load_findings([syn.finding("f1", "s1", "r"), syn.finding("f2", "s1", "r"),
                                          syn.finding("f3", "s2", "r")])
        self.assertEqual(family_stats(findings, {"s1": "A", "s2": "A"}), {"A": {"sources": 2, "findings": 3}})


if __name__ == "__main__":
    unittest.main()
