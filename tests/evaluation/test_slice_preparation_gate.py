"""Unreviewed preparation cannot satisfy the comparison review gate."""
import unittest
from test_comparison import fixture, snapshots
from eval.comparison import validate_inputs


class PreparationGateTests(unittest.TestCase):
    def test_unreviewed_features_refused_before_training(self):
        pool, index, manifest, documents = fixture()
        document = documents["features.json"]
        document.update(review_status="UNREVIEWED", reviewer_id=None)
        for row in document["records"]:
            row.update(features=None, graph=None, graph_unavailable_reason="DEPENDENCE_GRAPH_NOT_RETAINED")
        with self.assertRaisesRegex(ValueError, "Reviewed pre-execution"):
            validate_inputs(pool, index, manifest, snapshots(documents))
