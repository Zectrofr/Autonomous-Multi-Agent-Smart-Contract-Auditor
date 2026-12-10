import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dashboard.build import build
from eval.report import main, render
from eval.research_metrics import average_precision, evaluate, execution


def pool():
    return dict(frozen=True, train_families=["training"], validation_families=["validation"],
                thresholds={"xgb": .5}, threshold_split="validation",
                rows=[dict(finding_id=str(i), family_id=str(i), split="test", scores={"xgb": score},
                           independent=True, review_status="APPROVED", scope_id="p", review_ref="review", label=y)
                      for i, (y, score) in enumerate([(1, .9), (0, .6), (1, None), (0, .1), (None, .8)])])


class ReportTests(unittest.TestCase):
    def test_metrics(self):
        data = pool()
        ids = list("01234")
        result = evaluate(data, ids)["xgb"]
        self.assertEqual(result, evaluate(data, ids)["xgb"])
        self.assertEqual((result["precision"], result["recall"], result["f1"]), (.5, .5, .5))
        self.assertEqual(result["coverage"], .8)
        self.assertEqual(result["abstentions"], 1)
        self.assertIsNone(result["fpr"])
        self.assertEqual(result["top_k"]["10"]["unknown"], 1)
        self.assertEqual(result["top_k"]["10"]["recall_known_candidate_pool"], .5)
        self.assertTrue(result["valid_draws"])

    def test_ties_and_missing_classes(self):
        self.assertEqual(average_precision([(1, 1), (1, 0), (.1, None)]), .5)
        self.assertIsNone(average_precision([(1, 1), (.1, None)]))

    def test_review_and_leakage(self):
        data = pool()
        data["rows"][1]["review_status"] = "UNREVIEWED"
        self.assertEqual(evaluate(data, list("01234"))["xgb"]["fp"], 0)
        data["train_families"].append("0")
        with self.assertRaises(ValueError):
            evaluate(data, list("01234"))

    def test_export(self):
        attempts = [dict(attempt_id=i, finding_id=i, verdict="CONFIRMED" if i < 2 else None,
                         reason_code="OK" if i < 2 else "TIME_BUDGET_EXCEEDED",
                         execution_status="DONE" if i < 2 else "TIMEOUT", resources={"tokens": 5})
                    for i in range(3)]
        index = dict(run_id="run", count=3, attempts=[
            dict(attempt_id=i, finding_id=i, decision="job", manifest_valid=True,
                 manifest_path="manifest", recipe_review_status="REVIEWED") for i in range(3)])
        audit = dict(run_id="run", independent=True, budget={"jobs": 3}, known_exploitable=["one"],
                     benchmark_ids=["one", "missed"], jobs=[
                         dict(attempt_id=i, fixture=False, confirmed=i < 2, replay_passed=True if i < 2 else None,
                              review_ref="ref", root_id="one") for i in range(3)])
        result = execution(attempts, index, audit)
        self.assertEqual(result["timeouts"], 1)
        self.assertEqual(result["resources"]["tokens"], 15)
        self.assertIsNone(result["resources"]["wall_time_ms"])
        self.assertEqual(result["audit"]["distinct_confirmed"], 1)
        self.assertEqual(result["audit"]["end_to_end_recall"], .5)
        self.assertNotIn("audit", execution(attempts, index))
        index["attempts"][0]["finding_id"] = "wrong"
        with self.assertRaises(ValueError):
            execution(attempts, index)
        with self.assertRaises(ValueError):
            execution(attempts * 2, index)

    def test_default_report_is_reproducible(self):
        with TemporaryDirectory() as folder:
            main(["--out", folder])
            path = Path(folder) / "report.json"
            report = json.loads(path.read_text(encoding="utf8"))
            self.assertNotIn("prediction", report)
            self.assertEqual(report["scan"]["findings"], len(report["findings"]))
            self.assertEqual(len(report["benchmark"]["methods"]), 4)
            for name, content in render(report).items():
                self.assertEqual((Path(folder)/name).read_bytes(), content.encode())

    def test_scan_and_dashboard(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "results.jsonl"
            finding = dict(finding_id="a", source_id="s", location={"path": "</script><b>"},
                           scanner=[{"rule_id": "warning"}], category="x")
            row = dict(source_id="s", findings_count=1, findings=[finding], status="scanned")
            path.write_text(json.dumps(row))
            args = ["--scan", str(path), "--out", folder]
            main(args)
            report = json.loads((path.parent/"report.json").read_bytes())
            self.assertEqual(report["scan"]["scanned_fraction"], 1)
            html = path.parent/"index.html"
            build(report, html)
            self.assertNotIn(b"</script><b>", html.read_bytes())
            path.write_text(json.dumps(row)+"\n"+json.dumps(row))
            with self.assertRaises(ValueError):
                main(args)
            path.write_text("broken")
            with self.assertRaises(ValueError):
                main(args)

    def test_linked_pilot_ranking_and_studies(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            def write(name, obj):
                path = root / name
                path.write_text(json.dumps(obj))
                return str(path)

            finding = dict(finding_id="a", source_id="s", location={"path": "test.sol"},
                           scanner=[{"rule_id": "warning", "raw_record_ref": "evidence/abc.json#/1"}],
                           category="x")
            unit = dict(source_sha256="s", artifact_hashes={"slither.json": "abc"},
                        finding_rows=1, status="success_findings", duration_seconds=2)
            record = dict.fromkeys(["manifest_hash", "target_id", "report_hash", "runtime_code_hash"],
                                   "sha256:"+"0"*64)
            args = ["--out", folder, "--findings", write("findings", finding),
                    "--pilot", write("pilot", dict(records=[unit])),
                    "--registry", write("registry", dict(record, id=1, revoked=True)),
                    "--robustness", write("pairs", dict(pair_id=1, original=True, variant=False)),
                    "--replay", write("history", dict(incident_id=1, status="missing")),
                    "--rank", write("rank", dict(finding_id="a", model_id="random", rank=1))]
            main(args)
            report = json.loads((root/"report.json").read_bytes())
            self.assertEqual(report["registry_summary"]["revoked"], 1)
            self.assertEqual(report["paired"]["losses"], 1)
            self.assertEqual(report["replay_counts"], {"missing": 1})
            self.assertEqual(report["scan"]["p95_seconds"], 2)
            self.assertEqual(report["findings"][0]["ranks"], {"random": 1})
            unit["finding_rows"] = 2
            write("pilot", dict(records=[unit]))
            with self.assertRaises(ValueError):
                main(args)
