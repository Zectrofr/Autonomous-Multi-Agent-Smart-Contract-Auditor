import unittest
from eval.harness import legacy_inventory, prediction_metrics, top_k_summary


class UnknownEvaluationTests(unittest.TestCase):
    def test_unknowns_never_enter_confusion_counts(self):
        m = prediction_metrics([1, 0, None, None], [True, False, True, False])
        self.assertEqual((m.total, m.known, m.unknown, m.tp, m.tn, m.fp, m.fn),
                         (4, 2, 2, 1, 1, 0, 0))
        self.assertEqual(m.label_coverage, .5)
        self.assertIsNone(m.false_positive_rate())
        self.assertEqual(m.false_positive_rate(negative_universe_reviewed=True), 0)

    def test_empty_and_all_unknown_metrics_are_unavailable(self):
        for truth in ([], [None], [None, None]):
            m = prediction_metrics(truth, [False] * len(truth))
            self.assertIsNone(m.precision)
            self.assertIsNone(m.recall)
            self.assertIsNone(m.false_positive_rate(negative_universe_reviewed=True))

    def test_abstention_does_not_disappear(self):
        m = prediction_metrics([1, 1, 0, None], [True, None, None, None])
        self.assertEqual((m.abstentions, m.fn, m.tn), (3, 1, 0))
        self.assertEqual(m.recall, .5)
        self.assertIsNone(m.false_positive_rate(negative_universe_reviewed=True))

    def test_failures_and_true_flags_are_both_quarantined(self):
        labels = [{"contract": "SameName", "confirmed": flag, "evidence": reason}
                  for flag, reason in [("false", "timeout"), ("false", "compile error"),
                                       ("false", "revert"), ("true", "self-test")]]
        result = legacy_inventory([{"contract": "SameName"}] * 3, labels)
        self.assertEqual(result["unlabeled_findings"], 3)
        self.assertEqual(result["legacy_execution_rows"], 4)
        self.assertEqual(result["eligible_training_labels"], 0)
        self.assertIsNone(result["verified_confirmations"])
        self.assertIsNone(result["false_positive_rate"])

    def test_partial_top_k_discloses_unknowns_and_full_pool_positive_denominator(self):
        result = top_k_summary([1, None, 0, 1], 2)
        self.assertEqual(result["unknown"], 1)
        self.assertEqual(result["precision_lower_bound"], .5)
        self.assertEqual(result["precision_upper_bound"], 1)
        self.assertEqual(result["recall_known_candidate_pool"], .5)
        self.assertIsNone(result["end_to_end_recall"])

    def test_invalid_inputs_fail(self):
        for truths, predictions in [([1], []), ([False], [True]), ([2], [True]),
                                     ([1], [1]), (["0"], [False])]:
            with self.assertRaises(ValueError):
                prediction_metrics(truths, predictions)
        with self.assertRaises(ValueError):
            top_k_summary([], 0)
