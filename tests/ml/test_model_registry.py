"""Model registry and promotion-v1: tolerance edges, test metrics never read, append-only chain, baseline
registration (fake manifests, no training)."""
import json
import tempfile
import unittest
from pathlib import Path

from triage import model_registry as MR
from triage.ml_data import file_sha256

SPLITS_SHA = "s" * 64


def metric(v):
    return {"mean": v, "std": 0.0, "n_seeds": 3, "ci95": [v, v], "boot_valid": 10}


def fake_run(models_root: Path, run_id: str, val: float, test: float, *, splits=SPLITS_SHA, schema="amasca.p5-models/v1",
             test_used=False, val_c2=None, snapshot=None) -> Path:
    d = models_root / run_id
    files, shas = {}, {}
    for comp, ext in (("xgb", "json"), ("gnn", "pt")):
        (d / "unmatched_as_0" / comp).mkdir(parents=True)
        p = d / "unmatched_as_0" / comp / f"model-seed0.{ext}"
        p.write_text(f"{run_id}-{comp}", encoding="utf-8")
        files[comp], shas[comp] = {"seed0": str(p)}, {"seed0": file_sha256(p)}

    def pool(v1, v2):
        return {"pool": 10, "families": 4, "positive": 3, "negative": 6, "unknown": 1, "n_boot": 10,
                "methods": {"C1_xgboost": {"pr_auc": metric(v1)}, "C2_slice_gnn": {"pr_auc": metric(v2)}}}
    doc = {"schema": schema, "run_id": run_id, "created_utc": "2026-12-10T00:00:00Z",
           "input_sha256": {"splits": splits, "findings": "f" * 64},
           "selection": {"split": "validation", "test_used_for_selection": test_used},
           "label_snapshot": snapshot,
           "pipeline_model": {"path": files["xgb"]["seed0"], "sha256": shas["xgb"]["seed0"], "seed": 0, "rule": "r"},
           "settings": {"unmatched_as_0": {
               "trained": True, "label_counts": {"validation": {"positive": 3, "negative": 6}},
               "models": {"xgb": {"files": files["xgb"], "sha256": shas["xgb"]},
                          "gnn": {"files": files["gnn"], "sha256": shas["gnn"]}},
               "metrics": {"validation": pool(val, val if val_c2 is None else val_c2), "test": pool(test, test)}}}}
    (d / "manifest.json").write_text(json.dumps(doc), encoding="utf-8")
    return d


class Rule(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.reg = self.root / "registry.json"
        MR.register_baseline(self.reg, fake_run(self.root, "base", 0.893, 0.891, schema="amasca.p43-models/v1"))

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, run_id, val, test, **kw):
        return {e["kind"]: e for e in MR.decide(self.reg, fake_run(self.root, run_id, val, test, **kw))}

    def test_baseline_registration(self):
        doc = MR.load(self.reg)
        self.assertEqual([e["model_id"] for e in doc["entries"]], ["C1:base/unmatched_as_0", "C2:base/unmatched_as_0"])
        for e in doc["entries"]:
            self.assertTrue(e["promoted"])
            self.assertIsNone(e["parent"])
            self.assertEqual(e["decision"]["rule_id"], MR.BASELINE_RULE_ID)
            self.assertAlmostEqual(MR.val_pr_auc(e), 0.893)
            self.assertIsNone(e["label_snapshot"])
        self.assertEqual(doc["entries"][0]["pipeline_model"]["seed"], 0)
        with self.assertRaises(MR.RegistryError):           # only once per kind
            MR.register_baseline(self.reg, fake_run(self.root, "base2", 0.9, 0.9))

    def test_promoted_at_minus_0009(self):
        out = self.decide("c1", 0.893 - 0.009, 0.5)
        self.assertTrue(out["C1"]["promoted"])
        self.assertEqual(out["C1"]["decision"]["rule_id"], MR.PROMOTION_RULE_ID)
        self.assertEqual(out["C1"]["parent"], "C1:base/unmatched_as_0")
        self.assertEqual(MR.current(MR.load(self.reg), "C1")["model_id"], "C1:c1/unmatched_as_0")

    def test_rejected_at_minus_0011_and_baseline_stays_current(self):
        out = self.decide("c2", 0.893 - 0.011, 0.99)
        self.assertFalse(out["C1"]["promoted"])
        self.assertIn("<", out["C1"]["decision"]["reason"])
        self.assertEqual(out["C1"]["parent"], "C1:base/unmatched_as_0")
        doc = MR.load(self.reg)
        self.assertEqual(MR.current(doc, "C1")["model_id"], "C1:base/unmatched_as_0")
        self.assertIn("C1:c2/unmatched_as_0", [e["model_id"] for e in doc["entries"]])   # rejected stays recorded

    def test_test_metrics_are_ignored(self):
        self.assertTrue(self.decide("good-val-bad-test", 0.90, 0.0)["C1"]["promoted"])
        self.assertFalse(self.decide("bad-val-good-test", 0.80, 1.0)["C1"]["promoted"])
        cand = MR.entry_from_manifest(fake_run(self.root, "x", 0.9, 0.1), "C1")
        base = MR.current(MR.load(self.reg), "C1")
        stripped = {**cand, "metrics": {"validation": cand["metrics"]["validation"]}}
        a, b = MR.promotion_decision(cand, base), MR.promotion_decision(stripped, base)
        self.assertEqual((a["promoted"], a["reason"]), (b["promoted"], b["reason"]))

    def test_other_split_or_unrecorded_selection_rejected(self):
        self.assertFalse(self.decide("other-split", 0.95, 0.9, splits="x" * 64)["C1"]["promoted"])
        out = self.decide("test-used", 0.95, 0.9, test_used=True)["C1"]
        self.assertFalse(out["promoted"])
        self.assertIn("test data", out["decision"]["reason"])

    def test_kinds_decided_separately_and_snapshot_recorded(self):
        snap = {"version": "v1", "labels_sha256": "a" * 64}
        out = self.decide("mixed", 0.90, 0.9, val_c2=0.5, snapshot=snap)
        self.assertTrue(out["C1"]["promoted"])
        self.assertFalse(out["C2"]["promoted"])
        self.assertEqual(out["C1"]["label_snapshot"], snap)

    def test_append_only(self):
        self.decide("c3", 0.9, 0.9)
        doc = json.loads(self.reg.read_text(encoding="utf-8"))
        n = len(doc["entries"])
        with self.assertRaises(MR.RegistryError):           # same model twice
            MR.decide(self.reg, self.root / "c3")
        self.assertEqual(len(MR.load(self.reg)["entries"]), n)
        doc["entries"][0]["promoted"] = False                # edit history
        self.reg.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(MR.RegistryError):
            MR.load(self.reg)
        doc = json.loads(self.reg.read_text(encoding="utf-8"))
        doc["entries"][0]["promoted"] = True
        del doc["entries"][1]                                 # drop an entry
        self.reg.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(MR.RegistryError):
            MR.load(self.reg)

    def test_changed_model_file_refused(self):
        d = fake_run(self.root, "tampered", 0.9, 0.9)
        (d / "unmatched_as_0" / "xgb" / "model-seed0.json").write_text("other", encoding="utf-8")
        with self.assertRaises(ValueError):
            MR.decide(self.reg, d)

    def test_no_baseline_no_decision(self):
        with self.assertRaises(MR.RegistryError):
            MR.decide(self.root / "empty.json", fake_run(self.root, "lonely", 0.9, 0.9))


if __name__ == "__main__":
    unittest.main()
