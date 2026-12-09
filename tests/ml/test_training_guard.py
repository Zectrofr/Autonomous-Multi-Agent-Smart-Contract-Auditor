import unittest
from triage.rank import train_model


class TrainingGuardTests(unittest.TestCase):
    def test_legacy_labels_cannot_train(self):
        with self.assertRaisesRegex(ValueError, "independently reviewed"):
            train_model([{"contract": "x", "line": 10}], {"x": {10}})
