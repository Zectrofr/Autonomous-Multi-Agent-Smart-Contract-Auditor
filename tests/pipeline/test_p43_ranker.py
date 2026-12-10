"""P4.3c: the pipeline ranks with a trained XGBoost model from a manifest (tiny saved model, no Docker, no LLM)."""
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

from test_e2e_runner import SRC, StubStages  # noqa: E402
import pipeline.run as R  # noqa: E402
from triage import p43_train  # noqa: E402
from triage.features import FindingEncoder  # noqa: E402
from triage.ml_data import file_sha256  # noqa: E402


def detector(check, impact, line):
    sm = {"start": 40, "length": 50, "filename_relative": "c.sol", "filename_short": "c.sol",
          "filename_absolute": "/src/c.sol", "is_dependency": False, "lines": [line], "starting_column": 1,
          "ending_column": 2}
    fn = {"type": "function", "name": "f", "source_mapping": sm,
          "type_specific_fields": {"parent": {"type": "contract", "name": "C", "source_mapping": sm},
                                   "signature": "f()"}}
    return {"check": check, "impact": impact, "confidence": "High", "description": f"{check} in C.f()",
            "elements": [fn]}


DOC = {"success": True, "results": {"detectors": [detector("solc-version", "Informational", 2),
                                                  detector("reentrancy-eth", "High", 2)]}}


def tiny_manifest(root: Path, run_id="tiny") -> Path:
    """A one-feature-group model: reentrancy-eth -> 1, solc-version -> 0."""
    import numpy as np
    from xgboost import XGBClassifier
    enc = FindingEncoder()
    enc.rules, enc.categories = ["reentrancy-eth", "solc-version"], []
    def fnd(rule):
        return {"finding_id": rule, "source_id": "s", "category": "x", "location": {"function": "C.f()"},
                "scanner": [{"rule_id": rule}]}
    x = np.array([enc.transform(fnd(r), {"impact": "High"}) for r in ["reentrancy-eth", "solc-version"] * 10])
    y = [1, 0] * 10
    model = XGBClassifier(n_estimators=5, max_depth=2, n_jobs=1, random_state=0)
    model.fit(x, y)
    d = root / run_id
    (d / "m").mkdir(parents=True)
    path = d / "m" / "model-seed0.json"
    model.save_model(str(path))
    doc = {"schema": p43_train.MANIFEST_SCHEMA, "run_id": run_id, "created_utc": "2026-12-10T00:00:00Z",
           "pipeline_model": {"rule": "setting unmatched_as_0, C1 XGBoost, seed 0", "setting": "unmatched_as_0",
                              "seed": 0, "path": str(path), "sha256": file_sha256(path), "encoder": enc.to_dict(),
                              "stats_by": "source", "features": enc.feature_names()}}
    (d / "manifest.json").write_text(json.dumps(doc), encoding="utf-8")
    return d / "manifest.json"


class ScanCtxStages(StubStages):
    """Stub scan plus the scan context the real scan keeps for the trained ranker."""

    def scan(self, contract, solc, run_dir, seed_targets):
        out = super().scan(contract, solc, run_dir, seed_targets)
        self._scan_ctx = {"doc": DOC, "source_id": "src-test", "build_id": "build:x", "version": "0.11.6",
                          "target": contract, "solc": solc}
        return out


class TrainedRanker(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.contract = self.dir / "c.sol"
        self.contract.write_bytes(SRC.encode())
        self.manifest = tiny_manifest(self.dir / "models")

    def tearDown(self):
        self.tmp.cleanup()

    def shared(self):
        from pipeline.stages import shared_finding
        return [shared_finding(source_id="src-test", build="build:x", path="c.sol", function="f", lines=[2, 2],
                               category=c, scanner_name="slither", scanner_version="0.11.6", rule_id=c,
                               raw_ref=f"scan/slither.stdout.json#/results/detectors/{i}")
                for i, c in enumerate(["solc-version", "reentrancy-eth"])]

    def test_scores_use_detector_features_and_name_the_model(self):
        ctx = {"doc": DOC, "source_id": "src-test", "build_id": "build:x", "version": "0.11.6",
               "target": self.contract, "solc": "0.4.24"}
        shared = self.shared()
        info, scores = p43_train.score_with_manifest(self.manifest, shared, ctx)
        self.assertEqual(info["kind"], "xgboost")
        self.assertEqual(info["manifest"], str(self.manifest))
        self.assertEqual(info["findings_with_detector_features"], 2)
        self.assertGreater(scores[shared[1]["finding_id"]], scores[shared[0]["finding_id"]])

    def test_changed_model_file_is_refused(self):
        doc = json.loads(self.manifest.read_text(encoding="utf-8"))
        Path(doc["pipeline_model"]["path"]).write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            p43_train.score_with_manifest(self.manifest, self.shared(), None)

    def test_pipeline_uses_trained_model_from_manifest(self):
        st = ScanCtxStages(findings=[("solc-version", "Informational", "High"), ("reentrancy-eth", "High", "High")])
        st.xgb_dir = self.manifest.parent
        rep = R.run(self.contract, run_id="t1", top_k=5, provider=None, stages=st, artifacts_root=self.dir / "a",
                    targets=[], budget={"max_tries": 2, "time_s": 10})
        self.assertEqual(rep["ranker"]["kind"], "xgboost")
        self.assertEqual(rep["ranker"]["manifest"], str(self.manifest))
        md = (self.dir / "a" / "t1" / "report.md").read_text(encoding="utf-8")
        self.assertIn("Ranker manifest", md)
        self.assertIn(str(self.manifest), md)
        cands = [json.loads(x) for x in (self.dir / "a" / "t1" / "ranking" / "candidates.shared.jsonl")
                 .read_text(encoding="utf-8").splitlines()]
        self.assertTrue(all(c["model_id"] == rep["ranker"]["model_id"] for c in cands))

    def _registry(self, root: Path) -> Path:
        """A registry whose promoted C1 entry is the tiny manifest (written with the registry's own append)."""
        from triage import model_registry as MR
        reg = root / "registry.json"
        doc = json.loads(self.manifest.read_text(encoding="utf-8"))
        pm = doc["pipeline_model"]
        MR.append(reg, {"model_id": "C1:tiny/unmatched_as_0", "kind": "C1", "manifest": str(self.manifest),
                        "manifest_sha256": file_sha256(self.manifest), "promoted": True, "parent": None,
                        "pipeline_model": {k: pm[k] for k in ("path", "sha256", "seed", "rule")},
                        "decision": {"rule_id": MR.BASELINE_RULE_ID, "compared_against": None, "reason": "test"}})
        return reg

    def test_pipeline_uses_promoted_registry_model(self):
        models = self.dir / "models"
        reg = self._registry(models)
        st = ScanCtxStages(findings=[("solc-version", "Informational", "High"), ("reentrancy-eth", "High", "High")])
        st.xgb_dir, st.models_root = None, models
        rep = R.run(self.contract, run_id="t2", top_k=5, provider=None, stages=st, artifacts_root=self.dir / "a",
                    targets=[], budget={"max_tries": 2, "time_s": 10})
        src = rep["ranker"]["model_source"]
        self.assertEqual(src["source"], "registry")
        self.assertEqual(src["registry_model_id"], "C1:tiny/unmatched_as_0")
        self.assertEqual(src["registry"], str(reg))
        md = (self.dir / "a" / "t2" / "report.md").read_text(encoding="utf-8")
        self.assertIn("Model source: registry", md)
        self.assertIn("C1:tiny/unmatched_as_0", md)

    def test_registry_model_with_changed_manifest_is_refused(self):
        models = self.dir / "models"
        self._registry(models)
        self.manifest.write_text(self.manifest.read_text(encoding="utf-8") + " ", encoding="utf-8")
        st = ScanCtxStages(findings=[("reentrancy-eth", "High", "High")])
        st.xgb_dir, st.models_root = None, models
        with self.assertRaises(ValueError):
            st.find_xgb()

    def test_no_registry_keeps_latest_manifest_rule_and_says_so(self):
        st = ScanCtxStages(findings=[("reentrancy-eth", "High", "High")])
        st.xgb_dir, st.models_root = None, self.dir / "models"
        self.assertEqual(st.find_xgb(), self.manifest)     # P4.3c rule: latest manifest with a pipeline_model
        self.assertEqual(st.model_source["source"], "latest-manifest")
        self.assertIn("no model registry at", st.model_source["note"])

    def test_missing_model_falls_back_to_severity(self):
        st = StubStages(findings=[("reentrancy-eth", "High", "High")])   # xgb_dir points nowhere
        self.assertIsNone(st.find_xgb())


if __name__ == "__main__":
    unittest.main()
