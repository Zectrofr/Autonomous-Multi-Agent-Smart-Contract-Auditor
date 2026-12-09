import json
import tempfile
import unittest
from pathlib import Path

import p43_synthetic as syn
from triage import ml_data

try:
    import xgboost  # noqa: F401
    HAVE_XGB = True
except ImportError:
    HAVE_XGB = False


def _write(directory, findings, labels, splits, fams, meta):
    paths = {}
    for name, rows in (("findings", findings), ("labels", labels), ("meta", meta)):
        paths[name] = directory / f"{name}.jsonl"
        paths[name].write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    for name, doc in (("splits", splits), ("families", fams)):
        paths[name] = directory / f"{name}.json"
        paths[name].write_text(json.dumps(doc), encoding="utf-8")
    return paths


@unittest.skipUnless(HAVE_XGB, "xgboost not installed")
class XgbTrainingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _args(self, paths, run_id, extra=()):
        return ["--findings", str(paths["findings"]), "--labels", str(paths["labels"]),
                "--splits", str(paths["splits"]), "--source-families", str(paths["families"]),
                "--meta", str(paths["meta"]), "--run-id", run_id, "--root", str(self.dir), *extra]

    def test_trains_on_signal_and_reports_every_split(self):
        from triage import train_xgb
        findings, labels, splits, fams, meta, _ = syn.dataset()
        paths = _write(self.dir, findings, labels, splits, fams, meta)
        self.assertEqual(train_xgb.main(self._args(paths, "t1", ["--seeds", "0", "1", "--min-labels", "20"])), 0)
        report = json.loads((self.dir / "artifacts/t1/ranking-xgb/report.json").read_text())
        self.assertEqual(set(report["per_seed"]["0"]["metrics"]), set(ml_data.SPLITS))
        self.assertGreater(report["summary"]["validation"]["pr_auc_labeled"]["mean"], 0.7)
        self.assertEqual(report["score_semantics"], "RANKING_SCORE")
        self.assertIn("scanner-severity", report["baselines"])
        self.assertTrue((self.dir / "artifacts/t1/ranking-xgb/model-seed1.json").exists())

    def test_same_seed_is_reproducible(self):
        from triage import train_xgb
        findings, labels, splits, fams, meta, _ = syn.dataset()
        f = ml_data.load_findings(findings)
        lab, _ = ml_data.load_labels(labels)
        data, _ = ml_data.assemble(f, lab, fams["source_families"], ml_data.load_family_splits(splits))
        m = {r["finding_id"]: r for r in meta}
        a = train_xgb.train_and_evaluate(f, data, m, fams["source_families"], [3], min_labels=20)[1][3][1]
        b = train_xgb.train_and_evaluate(f, data, m, fams["source_families"], [3], min_labels=20)[1][3][1]
        self.assertEqual(a, b)

    def test_refuses_with_too_few_labels_and_writes_nothing(self):
        from triage import train_xgb
        findings, labels, splits, fams, meta, _ = syn.dataset(n_families=10, per_family=2)
        paths = _write(self.dir, findings, labels, splits, fams, meta)
        self.assertEqual(train_xgb.main(self._args(paths, "t2", ["--min-labels", "500"])), 2)
        self.assertFalse((self.dir / "artifacts/t2").exists())


if __name__ == "__main__":
    unittest.main()
