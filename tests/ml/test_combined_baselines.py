import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from triage.combined_baselines import run, load_combined

class CombinedTests(unittest.TestCase):
    def test_deterministic_policies_budgets_and_unknowns(self):
        pool={"b":{"severities":[None],"observations":[{"review_status":"unknown","raw_record_ref":"b"}]},
              "a":{"severities":["High"],"observations":[{"review_status":"unknown","raw_record_ref":"a"}]}}
        raw=b'{"packages":[]}'
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            with patch("triage.combined_baselines.load_combined",return_value=(pool,raw)):
                a,ma=run(root,None,"a",1,73,dict(attempts=1,tokens=100,wall_time_ms=500))
            with patch("triage.combined_baselines.load_combined",return_value=(dict(reversed(list(pool.items()))),raw)):
                b,mb=run(root,None,"b",1,73,dict(attempts=1,tokens=100,wall_time_ms=500))
            self.assertEqual(ma,mb)
            for name in ma["files_sha256"]:
                self.assertEqual((a/name).read_bytes(),(b/name).read_bytes())
            for policy,report in ma["policies"].items():
                self.assertEqual((report["seed"],report["pool_count"],report["selected_count"],report["excluded_count"]),(73,2,1,1))
                rows=[json.loads(s) for s in (a/policy/"decisions.jsonl").read_text().splitlines()]
                self.assertEqual({r["finding_id"] for r in rows},{"a","b"})
                self.assertTrue(all(o["review_status"]=="unknown" for r in rows for o in r["observations"]))

    def test_index_reconciliation_and_fingerprint(self):
        item=dict(path="package",manifest_sha256="hash",source_count=1,build_count=1,
                  observation_count=1,unique_finding_count=1,dataset="fixture",cohort="development",
                  provenance={"scanner_manifest_sha256":"scanner"})
        manifest={**item,"files_sha256":{"pilot-manifest.json":"scanner"}}
        entry={"x":{"finding":{},"severities":[None],"observations":[{"raw_record_ref":"raw"}]}}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); index=root/"index.json"
            doc=dict(format_version=1,packages=[item],observation_count=1,unique_finding_count=1)
            with patch("triage.combined_baselines.load_package",return_value=(entry,"hash",json.dumps(manifest).encode())):
                index.write_text(json.dumps(doc))
                pool,_=load_combined(root,index)
                self.assertEqual(pool["x"]["observations"][0]["review_status"],"unknown")
                doc["observation_count"]=2;index.write_text(json.dumps(doc))
                with self.assertRaises(ValueError):load_combined(root,index)
                doc["observation_count"]=1;item["manifest_sha256"]="bad";index.write_text(json.dumps(doc))
                with self.assertRaises(ValueError):load_combined(root,index)
