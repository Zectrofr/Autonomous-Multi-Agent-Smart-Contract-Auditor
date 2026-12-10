"""P4.3c: metrics (precision@k, recall@k, PR-AUC, family bootstrap), setting label handling, no test-family leakage,
detector-JSON slices and the pipeline model rule (toy data only)."""
import json
import random
import tempfile
import unittest
from pathlib import Path

import p43_synthetic as syn
from triage import ml_data, p43_train
from triage.gnn import json_slice


def rows(labels, fams=None):
    return [{"finding_id": f"f{i:03d}", "family_id": (fams or [f"F{i}" for i in range(len(labels))])[i], "label": v}
            for i, v in enumerate(labels)]


class Metrics(unittest.TestCase):
    def test_precision_recall_at_k(self):
        lab = [1, 0, 1, -1, 0, 1]
        score = [0.9, 0.8, 0.7, 0.6, 0.5, 0.1]
        m = p43_train.metrics_np(lab, score, list(range(6)), ks=(2, 4, 10))
        self.assertEqual(m["precision@2"], 0.5)
        self.assertAlmostEqual(m["precision@4"], 2 / 3)      # unknown in the top 4 is disclosed, not counted
        self.assertEqual(m["unknown@4"], 1)
        self.assertAlmostEqual(m["recall@4"], 2 / 3)
        self.assertEqual(m["recall@10"], 1.0)                 # k larger than the pool

    def test_pr_auc_matches_ml_data_including_ties(self):
        rng = random.Random(3)
        for _ in range(20):
            y = [rng.randint(0, 1) for _ in range(40)]
            s = [rng.choice([0.1, 0.2, 0.3, 0.5]) for _ in range(40)]
            ref = ml_data.average_precision(y, s)
            got = p43_train.ap_np(y, s)
            if ref is None:
                self.assertIsNone(got)
            else:
                self.assertAlmostEqual(got, ref, places=12)
        self.assertIsNone(p43_train.ap_np([1, 1], [0.2, 0.1]))   # one class: undefined, never 0

    def test_tie_break_matches_ranking_metrics(self):
        r = rows([1, 0, 0, 1, 0])
        scores = {x["finding_id"]: 1.0 for x in r}                 # all tied: finding_id order decides
        ref = ml_data.ranking_metrics(r, scores, ks=(2,))
        got = p43_train.metrics_np([x["label"] for x in r], [1.0] * 5, list(range(5)), ks=(2,))
        self.assertEqual(got["precision@2"], ref["at_k"]["2"]["precision_labeled"])
        self.assertEqual(got["recall@2"], ref["at_k"]["2"]["recall"])

    def test_family_bootstrap(self):
        # Two families: F1 all positive ranked high, F2 all negative ranked low; a perfect ranker.
        r = rows([1, 1, 0, 0], ["F1", "F1", "F2", "F2"])
        perfect = {x["finding_id"]: s for x, s in zip(r, [0.9, 0.8, 0.2, 0.1])}
        out = p43_train.evaluate(r, {"m": [perfect, perfect]}, ks=(2,), n_boot=200, seed=1)
        pr = out["methods"]["m"]["pr_auc"]
        self.assertEqual(pr["mean"], 1.0)
        self.assertEqual(pr["std"], 0.0)
        self.assertEqual(pr["ci95"], [1.0, 1.0])
        # Resamples drawing one family only have one class: PR-AUC undefined there, so fewer valid replicates.
        self.assertLess(pr["boot_valid"], 200)
        self.assertEqual(out["families"], 2)

    def test_bootstrap_resamples_whole_families(self):
        r = rows([1, 0, 1, 0, 1, 0], ["A", "A", "B", "B", "C", "C"])
        scores = {x["finding_id"]: float(i % 2 == 0) for i, x in enumerate(r)}
        out = p43_train.evaluate(r, {"m": [scores]}, ks=(2,), n_boot=100, seed=2)
        # within every family the positive ranks first, so any family resample is perfect
        self.assertEqual(out["methods"]["m"]["pr_auc"]["ci95"], [1.0, 1.0])


def bench(fid, value, prop):
    lab = syn.label(fid, "POSITIVE", lid=f"b-{fid}")
    lab["attempt_ids"], lab["label_value"] = [], value
    lab["label_source"]["kind"] = "BENCHMARK_ADJUDICATION"
    lab["scope"]["property_id"] = prop
    return lab


class Settings(unittest.TestCase):
    RECORDS = [bench("p", "POSITIVE", "solidifi:Re-entrancy"),
               bench("u_in", "BENCHMARK_UNMATCHED", "solidifi:unmatched:Re-entrancy"),
               bench("u_out", "BENCHMARK_UNMATCHED", "solidifi:unmatched:outside-annotated-types")]

    def test_setting_modes(self):
        self.assertEqual(p43_train.SETTINGS["unmatched_as_0"], "all")
        self.assertEqual(p43_train.SETTINGS["unmatched_excluded"], "exclude")
        got = {name: ml_data.load_labels(self.RECORDS, "verifier,benchmark", mode)[0]
               for name, mode in p43_train.SETTINGS.items()}
        self.assertEqual(got["unmatched_as_0"], {"p": 1, "u_in": 0, "u_out": 0})
        self.assertEqual(got["unmatched_excluded"], {"p": 1})          # no negatives: never invented
        self.assertEqual(got["unmatched_annotated_types"], {"p": 1, "u_in": 0})

    def test_excluded_setting_is_refused_without_negatives(self):
        findings = ml_data.load_findings([syn.finding(f, f"s-{f}", "reentrancy-eth") for f in ("p", "u_in", "u_out")])
        splits = ml_data.load_family_splits({"schema": syn.SPLIT_DOC_SCHEMA,
                                             "families": {"train": ["A"], "validation": ["B"], "test": ["T"]}})
        labels, _ = ml_data.load_labels(self.RECORDS, "verifier,benchmark", "exclude")
        data, _ = ml_data.assemble(findings, labels, {"s-p": "A", "s-u_in": "A", "s-u_out": "B"}, splits)
        self.assertEqual(ml_data.label_counts(data)["train"]["negative"], 0)
        with self.assertRaises(ml_data.InsufficientLabels):
            ml_data.check_label_sufficiency(data, min_labels=1)

    def test_no_test_family_leak_in_any_setting(self):
        findings = ml_data.load_findings([syn.finding(f, f"s-{f}", "reentrancy-eth") for f in ("p", "u_in", "u_out")])
        splits = ml_data.load_family_splits({"schema": syn.SPLIT_DOC_SCHEMA,
                                             "families": {"train": ["A"], "validation": ["B"], "test": ["T"]}})
        for mode in p43_train.SETTINGS.values():
            labels, _ = ml_data.load_labels(self.RECORDS, "verifier,benchmark", mode)
            data, _ = ml_data.assemble(findings, labels, {"s-p": "T", "s-u_in": "A", "s-u_out": "B"}, splits)
            self.assertNotIn("p", [r["finding_id"] for r in data["train"] + data["validation"]])
            bad = {"train": [{"finding_id": "p", "family_id": "T", "label": 1}], "validation": []}
            with self.assertRaises(ValueError):
                ml_data.check_no_test_leak(bad, splits)

    def test_pools_split_test_by_benchmark(self):
        findings = {"a": {"source_id": "s1"}, "b": {"source_id": "s2"}}
        data = {"train": [], "validation": [], "test": [{"finding_id": "a"}, {"finding_id": "b"}]}
        p = p43_train.pools(findings, data, {"s1": "solidifi", "s2": "smartbugs-curated"})
        self.assertEqual([r["finding_id"] for r in p["test_solidifi"]], ["a"])
        self.assertEqual([r["finding_id"] for r in p["test_curated"]], ["b"])


def el_function(name, sig, contract, lines, start):
    return {"type": "function", "name": name, "source_mapping": {"start": start, "lines": lines},
            "type_specific_fields": {"parent": {"type": "contract", "name": contract}, "signature": sig}}


def el_node(text, fn, line, start):
    return {"type": "node", "name": text, "source_mapping": {"start": start, "lines": [line]},
            "type_specific_fields": {"parent": fn}}


class JsonSlices(unittest.TestCase):
    def setUp(self):
        fn = el_function("withdraw", "withdraw()", "Bank", [10, 11, 12, 13], 100)
        self.doc = {"results": {"detectors": [
            {"check": "reentrancy-eth", "impact": "High", "confidence": "Medium",
             "elements": [fn, el_node("msg.sender.call.value(bal)()", fn, 11, 120),
                          el_node("balances[msg.sender] = 0", fn, 12, 150)]},
            {"check": "timestamp", "impact": "Low", "confidence": "Medium",
             "elements": [fn, el_node("require(bool)(now > t)", fn, 10, 105)]},
            {"check": "solc-version", "impact": "Informational", "confidence": "High",
             "elements": [{"type": "pragma", "name": "0.4.24", "source_mapping": {"lines": [1]}}]}]}}

    def test_program_and_slice(self):
        program = json_slice.program_from_json(self.doc)
        nodes = program["functions"]["Bank.withdraw()"]["nodes"]
        self.assertEqual([n["lines"] for n in nodes], [[10], [11], [12]])   # deduplicated, source order
        self.assertTrue(nodes[1]["low_level_call"] and nodes[1]["external_call"])
        self.assertTrue(nodes[0]["env_read"])
        g = json_slice.slice_from_detector(program, self.doc["results"]["detectors"][0])
        self.assertEqual(len(g["nodes"]), 3)
        self.assertEqual(sorted(n["line"] for n in g["nodes"] if n["flags"]["is_seed"]), [11, 12])
        self.assertTrue(any(e[2] == "control" for e in g["edges"]))

    def test_fallbacks_are_flagged(self):
        program = json_slice.program_from_json(self.doc)
        pragma = json_slice.slice_from_detector(program, self.doc["results"]["detectors"][2])
        self.assertTrue(pragma["flags"]["extraction_failed"])
        self.assertTrue(json_slice.slice_from_detector(program, None)["flags"]["extraction_failed"])

    def test_detector_index(self):
        self.assertEqual(json_slice.detector_index("raw/00/x.json.gz#/results/detectors/7"), ("raw/00/x.json.gz", 7))


class PipelineModelRule(unittest.TestCase):
    def _manifest(self, root, run_id, created, with_model=True):
        d = root / run_id
        (d / "m").mkdir(parents=True)
        model = d / "m" / "model-seed0.json"
        model.write_text("{}", encoding="utf-8")
        doc = {"schema": p43_train.MANIFEST_SCHEMA, "run_id": run_id, "created_utc": created}
        if with_model:
            doc["pipeline_model"] = {"path": str(model)}
        (d / "manifest.json").write_text(json.dumps(doc), encoding="utf-8")
        return d / "manifest.json"

    def test_latest_manifest_with_model_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(p43_train.find_pipeline_model(root))
            self._manifest(root, "a", "2026-12-10T01:00:00Z")
            newest = self._manifest(root, "b", "2026-12-10T02:00:00Z")
            self._manifest(root, "c", "2026-12-10T03:00:00Z", with_model=False)   # no pipeline model: skipped
            self.assertEqual(p43_train.find_pipeline_model(root), newest)


if __name__ == "__main__":
    unittest.main()
