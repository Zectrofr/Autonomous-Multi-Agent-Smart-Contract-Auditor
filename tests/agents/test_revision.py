"""P5.3 runner (pipeline.revision) and its tables, with stub runs (no LLM, no chain)."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from pipeline import revision as R
from scripts import tables_p53 as T

FREEZE = {"seeds": [7, 2], "per_job_budget": {"max_tries": 3, "time_s": 180.0, "max_tokens": 24000,
                                              "max_tokens_per_call": 2048},
          "state": {"targets": [{"target": "a.faulty", "side": "faulty"}, {"target": "a.patched", "side": "patched"},
                                {"target": "b.faulty", "side": "faulty"}]}}
# (arm, target, seed) -> (verdict, reason, tries, rejected)
OUT = {("single", "a.faulty", 7): ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED", 1, 1),
       ("revision", "a.faulty", 7): ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED", 2, 1),
       ("single", "b.faulty", 7): ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED", 1, 0),
       ("revision", "b.faulty", 7): ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED", 1, 0),
       ("single", "a.faulty", 2): ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED", 1, 0),
       ("revision", "a.faulty", 2): ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED", 3, 0),
       ("single", "b.faulty", 2): (None, "TIME_BUDGET_EXCEEDED", 1, 0),
       ("revision", "b.faulty", 2): ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED", 1, 0)}


def stub(calls):
    def run(contract, *, run_id, top_k, provider, stages, artifacts_root, budget, targets, generate):
        arm, tg, s = run_id.split("__")
        calls.append((run_id, budget["max_tries"], budget["time_s"], budget["max_tokens"]))
        v, rc, tries, rej = OUT[(arm, tg, int(s[1:]))]
        d = Path(artifacts_root) / run_id
        (d / "pipeline").mkdir(parents=True)
        (d / "export").mkdir()
        fid = stages.fid
        row = {"decision": "job", "finding_id": fid, "outcome": {"verdict": v, "reason_code": rc},
               "resources": {"tries": tries, "prompt_tokens": 100 * tries, "completion_tokens": 10, "wall_time_ms": 500,
                             "llm_calls": tries}}
        (d / "pipeline" / "summary.json").write_text(json.dumps({"rows": [row]}), encoding="utf-8")
        lines = [json.dumps({"finding_id": fid, "attempt_id": f"job.t{i + 1}",
                             "reason_code": "POLICY_REJECTED" if i < rej else rc}) for i in range(tries)]
        (d / "export" / "attempts.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (d / "export" / "index.json").write_text("{}", encoding="utf-8")
    return run


class RevisionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.targets = []
        for n in ("a.faulty", "a.patched", "b.faulty"):
            src = self.tmp / f"{n}.sol"
            src.write_text(f"// {n}\n", encoding="utf-8")
            self.targets.append(SimpleNamespace(case_id=n, source_path=src, solc="0.8.28", category="reentrancy",
                                                kind="case", recipe_path=src, seed_finding_id=f"case:{n}",
                                                contract="C"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_jobs_budgets_resume_records_tables(self):
        jobs = R.jobs_for(FREEZE, ["single", "revision"], [7, 2])
        self.assertEqual(len(jobs), 8)                      # 2 faulty tasks x 2 arms x 2 seeds; patched excluded
        run = self.tmp / "run"
        calls = []
        R.run_all(run, FREEZE, jobs, self.targets, provider_factory=lambda s: None, run_fn=stub(calls),
                  stages_factory=lambda: object(), log=lambda *a: None, limit=3)
        R.run_all(run, FREEZE, jobs, self.targets, provider_factory=lambda s: None, run_fn=stub(calls),
                  stages_factory=lambda: object(), log=lambda *a: None)
        self.assertEqual(len(calls), 8)
        self.assertEqual({c[1] for c in calls if c[0].startswith("single")}, {1})
        self.assertEqual({c[1] for c in calls if c[0].startswith("revision")}, {3})
        self.assertEqual({(c[2], c[3]) for c in calls}, {(180.0, 24000)})   # same total cap in both arms
        R.build_records(run)
        rows = {(r["arm"], r["target"], r["seed"]): r for r in R.read_jsonl(run / "records" / "attempts.jsonl")}
        self.assertEqual(rows[("revision", "a.faulty", 7)]["rejected_tries"], 1)
        self.assertEqual(rows[("single", "b.faulty", 2)]["class"], "exec_unknown")   # timeout: unknown
        t1, t2 = T.p53_tables(run / "records"), T.p53_tables(run / "records")
        self.assertEqual(t1.encode(), t2.encode())
        line = next(x for x in t1.splitlines() if x.startswith("| 3 |"))
        cells = [c.strip() for c in line.strip("|").split("|")]
        # 3 known pairs: b/7 both, a/7 and a/2 revision only; b/2 has an unknown
        self.assertEqual(cells[:6], ["3", "1", "0", "2", "0", "1"])


if __name__ == "__main__":
    unittest.main()
