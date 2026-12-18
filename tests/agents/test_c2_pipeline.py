"""pipeline.run --ranker c1|c2|severity with a tiny synthetic C2 slice GNN (no GPU, no Ollama, no Docker).

Run: python -m unittest discover -s tests/agents -v
The C2 model here is an untrained, seeded SliceGNN saved to a temp dir: its scores mean nothing; the tests check
the wiring (which model is used, where it came from, fallback counts), never ranking quality.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "tests" / "pipeline"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from test_e2e_runner import SRC, StubStages  # noqa: E402
from test_p43_ranker import tiny_manifest  # noqa: E402
import pipeline.run as R  # noqa: E402
from pipeline.stages import FALLBACK_MODEL_ID, RealStages, shared_finding  # noqa: E402
from triage import model_registry as MR  # noqa: E402
from triage.features import FindingEncoder  # noqa: E402
from triage.ml_data import file_sha256  # noqa: E402


def _sm(lines, start=40):
    return {"start": start, "length": 20, "filename_relative": "c.sol", "filename_short": "c.sol",
            "filename_absolute": "/src/c.sol", "is_dependency": False, "lines": lines, "starting_column": 1,
            "ending_column": 2}


FN = {"type": "function", "name": "f", "source_mapping": _sm([2]),
      "type_specific_fields": {"parent": {"type": "contract", "name": "C", "source_mapping": _sm([2])},
                               "signature": "f()"}}


def det_with_node(check, impact):
    """A detector inside C.f() with one node element: a slice can be extracted."""
    node = {"type": "node", "name": "msg.sender.call.value(1)()", "source_mapping": _sm([2], start=60),
            "type_specific_fields": {"parent": FN}}
    return {"check": check, "impact": impact, "confidence": "High", "description": f"{check} in C.f()",
            "elements": [FN, node]}


def det_contract_level(check, impact):
    """A contract-level detector (no function): the C2 metadata fallback."""
    el = {"type": "contract", "name": "C", "source_mapping": _sm([2])}
    return {"check": check, "impact": impact, "confidence": "High", "description": f"{check} in C",
            "elements": [el]}


DOC = {"success": True, "results": {"detectors": [det_with_node("reentrancy-eth", "High"),
                                                  det_contract_level("solc-version", "Informational")]}}
SPEC = [("reentrancy-eth", "High", "High"), ("solc-version", "Informational", "High")]


def tiny_c2(models: Path, run_id: str) -> Path:
    """A models dir with a manifest + untrained seeded C2 model in the training layout."""
    import torch
    from triage.gnn.model import SliceGNN
    enc = FindingEncoder()
    enc.rules, enc.categories = ["reentrancy-eth", "solc-version"], []
    n = len(enc.feature_names())
    torch.manual_seed(0)
    model = SliceGNN(meta_dim=n, hidden=8)
    d = models / run_id
    gdir = d / "unmatched_as_0" / "gnn"
    gdir.mkdir(parents=True)
    path = gdir / "model-seed0.pt"
    torch.save(model.state_dict(), path)
    doc = {"schema": "amasca.p5-models/v1", "run_id": run_id, "created_utc": "2026-12-11T00:00:00Z",
           "gnn": {"hidden": 8, "meta_features": "encoder"},
           "pipeline_model": {"encoder": enc.to_dict(), "features": enc.feature_names(), "seed": 0,
                              "setting": "unmatched_as_0"},
           "settings": {"unmatched_as_0": {"models": {"gnn": {
               "meta_norm": {"mean": [0.0] * n, "std": [1.0] * n},
               "files": {"seed0": str(path)}, "sha256": {"seed0": file_sha256(path)}}}}}}
    (d / "manifest.json").write_text(json.dumps(doc), encoding="utf-8")
    return d


def register_c2(reg: Path, models_dir: Path, model_id: str, promoted=True, parent=None) -> dict:
    m = models_dir / "manifest.json"
    p = models_dir / "unmatched_as_0" / "gnn" / "model-seed0.pt"
    return MR.append(reg, {"model_id": model_id, "kind": "C2", "manifest": str(m), "manifest_sha256": file_sha256(m),
                           "models_dir": str(models_dir), "setting": "unmatched_as_0", "promoted": promoted,
                           "parent": parent, "pipeline_model": None,
                           "model_files": {"files": {"seed0": str(p)}, "sha256": {"seed0": file_sha256(p)}},
                           "decision": {"rule_id": MR.BASELINE_RULE_ID, "compared_against": parent, "reason": "test"}})


def register_c1(reg: Path, manifest: Path) -> dict:
    pm = json.loads(manifest.read_text(encoding="utf-8"))["pipeline_model"]
    return MR.append(reg, {"model_id": "C1:tiny/unmatched_as_0", "kind": "C1", "manifest": str(manifest),
                           "manifest_sha256": file_sha256(manifest), "promoted": True, "parent": None,
                           "pipeline_model": {k: pm[k] for k in ("path", "sha256", "seed", "rule")},
                           "decision": {"rule_id": MR.BASELINE_RULE_ID, "compared_against": None, "reason": "test"}})


class CtxStages(StubStages):
    """Stub scan plus the Slither JSON context the real scan keeps for the trained rankers."""

    def __init__(self, models_root, ranker=None):
        super().__init__(findings=SPEC)
        self.xgb_dir, self.models_root = None, models_root
        if ranker is not None:
            self.ranker = ranker

    def scan(self, contract, solc, run_dir, seed_targets):
        out = super().scan(contract, solc, run_dir, seed_targets)
        self._scan_ctx = {"doc": DOC, "source_id": "src-test", "build_id": "build:x", "version": "0.11.6",
                          "target": contract, "solc": solc}
        return out


class C2Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.contract = self.dir / "c.sol"
        self.contract.write_bytes(SRC.encode())
        self.models = self.dir / "models"
        self.reg = self.models / "registry.json"

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, stages, run_id, **kw):
        return R.run(self.contract, run_id=run_id, top_k=5, provider=None, stages=stages,
                     artifacts_root=self.dir / "a", targets=[], budget={"max_tries": 2, "time_s": 10}, **kw)

    def rank_stage(self, rep):
        return next(s for s in rep["stages"] if s["stage"] == "rank")

    # ---- default ---------------------------------------------------------------------------------
    def test_default_is_c1(self):
        self.assertEqual(R.build_parser().parse_args(["--contract", "x.sol"]).ranker, "c1")
        self.assertEqual(RealStages().ranker, "c1")
        register_c1(self.reg, tiny_manifest(self.models))
        register_c2(self.reg, tiny_c2(self.models, "c2a"), "C2:c2a/unmatched_as_0")
        rep = self.go(CtxStages(self.models), "d1")
        self.assertEqual(rep["ranker"]["kind"], "xgboost")
        self.assertEqual(rep["ranker"]["model_source"]["registry_model_id"], "C1:tiny/unmatched_as_0")
        self.assertEqual(self.rank_stage(rep)["ranker_requested"], "c1")
        self.assertNotIn("scoring_counts", rep["ranker"])

    def test_cli_accepts_rankers(self):
        for k in ("c1", "c2", "severity"):
            self.assertEqual(R.build_parser().parse_args(["--contract", "x.sol", "--ranker", k]).ranker, k)
        with self.assertRaises(SystemExit):
            R.build_parser().parse_args(["--contract", "x.sol", "--ranker", "c3"])

    # ---- c2 ----------------------------------------------------------------------------------------
    def test_c2_uses_latest_promoted_c2_and_counts_fallback(self):
        register_c1(self.reg, tiny_manifest(self.models))
        a = tiny_c2(self.models, "c2a")
        b = tiny_c2(self.models, "c2b")
        c = tiny_c2(self.models, "c2c")
        register_c2(self.reg, a, "C2:c2a/unmatched_as_0")
        register_c2(self.reg, b, "C2:c2b/unmatched_as_0", parent="C2:c2a/unmatched_as_0")
        register_c2(self.reg, c, "C2:c2c/unmatched_as_0", promoted=False, parent="C2:c2b/unmatched_as_0")
        rep = self.go(CtxStages(self.models), "c2", ranker="c2")
        rk = rep["ranker"]
        self.assertEqual(rk["kind"], "slice-gnn")
        self.assertEqual(rk["requested"], "c2")
        self.assertEqual(rk["model_source"]["registry_model_id"], "C2:c2b/unmatched_as_0")   # rejected c2c ignored
        self.assertEqual(rk["manifest"], str(b / "manifest.json"))
        counts = rk["scoring_counts"]
        self.assertEqual((counts["findings"], counts["gnn_slice"], counts["metadata_fallback"]), (2, 1, 1))
        self.assertEqual(counts["fallback_reasons"],
                         {"finding is not inside a function (contract / variable / pragma level)": 1})
        st = self.rank_stage(rep)
        self.assertEqual(st["status"], "ok")
        self.assertEqual(st["ranker_requested"], "c2")
        self.assertEqual(st["ranker"]["scoring_counts"], counts)
        saved = json.loads((self.dir / "a" / "c2" / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["ranker"]["scoring_counts"], counts)
        md = (self.dir / "a" / "c2" / "report.md").read_text(encoding="utf-8")
        self.assertIn("C2 scoring: 1 of 2 findings scored from their slice graph, 1 by the metadata fallback", md)
        self.assertIn("C2:c2b/unmatched_as_0", md)
        cands = [json.loads(x) for x in (self.dir / "a" / "c2" / "ranking" / "candidates.shared.jsonl")
                 .read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(cands), 2)
        self.assertTrue(all(x["score_semantics"] == "RANKING_SCORE" and x["model_id"] == rk["model_id"]
                            for x in cands))

    def test_recipe_seed_and_missing_scan_use_fallback(self):
        from triage.gnn.infer import NO_SCAN_REASON, RECIPE_SEED_REASON, score_c2
        entry = register_c2(self.reg, tiny_c2(self.models, "c2a"), "C2:c2a/unmatched_as_0")
        seed = shared_finding(source_id="src-test", build="build:x", path="c.sol", function=None, lines=[],
                              category="reentrancy", scanner_name="case-seed", scanner_version="1",
                              rule_id="recipe-declared:reentrancy", raw_ref="cases/x/recipe.json",
                              finding_id="case:reentrancy:x")
        ctx = {"doc": DOC, "source_id": "src-test", "build_id": "build:x", "version": "0.11.6",
               "target": self.contract, "solc": "0.4.24"}
        info, scores = score_c2(entry, [seed], ctx)
        self.assertEqual(info["scoring_counts"]["fallback_reasons"], {RECIPE_SEED_REASON: 1})
        self.assertIn("case:reentrancy:x", scores)
        info, _ = score_c2(entry, [seed], None)
        self.assertEqual(info["scoring_counts"]["fallback_reasons"], {NO_SCAN_REASON: 1})

    def test_changed_c2_model_file_is_refused(self):
        d = tiny_c2(self.models, "c2a")
        register_c2(self.reg, d, "C2:c2a/unmatched_as_0")
        with open(d / "unmatched_as_0" / "gnn" / "model-seed0.pt", "ab") as fh:
            fh.write(b"x")
        rep = self.go(CtxStages(self.models), "bad", ranker="c2")
        st = self.rank_stage(rep)
        self.assertEqual(st["status"], "failed")
        self.assertIn("differs from the sha256", st["error"])

    # ---- missing C2 --------------------------------------------------------------------------------
    def test_missing_c2_fails_rank_stage_without_switching(self):
        register_c1(self.reg, tiny_manifest(self.models))      # a C1 exists, but c2 never switches to it
        rep = self.go(CtxStages(self.models), "m1", ranker="c2")
        st = self.rank_stage(rep)
        self.assertEqual(st["status"], "failed")
        self.assertIn("no promoted C2 model", st["error"])
        self.assertEqual(st["ranker_requested"], "c2")
        self.assertEqual(rep["ranker"]["kind"], "none")
        self.assertIsNone(rep["ranker"]["model_id"])
        sel = next(s for s in rep["stages"] if s["stage"] == "select")
        self.assertEqual(sel["status"], "skipped")
        self.assertEqual(rep["rows"], [])
        self.assertFalse((self.dir / "a" / "m1" / "ranking" / "candidates.shared.jsonl").exists())

    def test_no_registry_fails_rank_stage(self):
        rep = self.go(CtxStages(self.dir / "empty"), "m2", ranker="c2")
        st = self.rank_stage(rep)
        self.assertEqual(st["status"], "failed")
        self.assertIn("no model registry", st["error"])

    # ---- severity --------------------------------------------------------------------------------
    def test_severity_ranker(self):
        register_c1(self.reg, tiny_manifest(self.models))
        rep = self.go(CtxStages(self.models), "s1", ranker="severity")
        self.assertEqual(rep["ranker"]["kind"], "severity-baseline")
        self.assertEqual(rep["ranker"]["model_id"], FALLBACK_MODEL_ID)
        self.assertEqual(rep["rows"][0]["check"], "rule-reentrancy-eth")


if __name__ == "__main__":
    unittest.main()
