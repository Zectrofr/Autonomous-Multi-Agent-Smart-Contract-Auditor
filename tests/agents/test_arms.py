"""P6.2 / P7.2 four-arm runner (pipeline.arms) and table regeneration, with stub runs (no LLM, no chain)."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from pipeline import arms
from scripts import regenerate_tables as RT


def _t(name, kind, side, cat="reentrancy"):
    case = name.split("--")[0] if "--" not in name else name.split("--")[0]
    return {"target": name, "case_id": name.replace("--", "~"), "kind": kind, "side": side,
            "base_case": name.split("--")[0].rsplit(".", 1)[0], "variant": None, "family_id": "fam:x",
            "category": cat, "property_id": "p", "review_status": "AUTO_VALIDATED", "source": f"src/{name}.sol",
            "source_sha256": "sha:" + name, "recipe": f"r/{name}.json", "recipe_sha256": "r" + name, "solc": "0.8.28"}


TARGETS = [_t("a.faulty", "case", "faulty"), _t("a.patched", "case", "patched"),
           _t("b.faulty", "case", "faulty", "access-control"), _t("b.patched", "case", "patched", "access-control"),
           _t("a--v1.faulty", "variant", "faulty"), _t("a--v1.patched", "variant", "patched"),
           _t("b--v1.faulty", "variant", "faulty", "access-control"),
           _t("b--v1.patched", "variant", "patched", "access-control")]


def _freeze():
    st = {"lock_sha256": "L", "prompt_files": {"agent/bounded.py": "P"},
          "generation_model": {"provider": "ollama", "name": "m", "digest": "D"}, "ranker_c1": {"id": "c1"},
          "scanner": {"version": "0.11.6"}, "targets": TARGETS}
    return arms.build_freeze(st)


def _finding(fid, cat, impact="High"):
    return ({"finding_id": fid, "category": cat, "scanner": [{"rule_id": "r-" + cat}]},
            {"finding_id": fid, "category": cat, "scanner": {"impact": impact, "confidence": "High"}})


SCANS = {
    # a.faulty: two reentrancy findings, a.patched: one reentrancy (a scanner false alarm), b.*: no access-control
    "a.faulty": [("f1", "reentrancy", 0.9, 30), ("f2", "reentrancy", 0.2, 10), ("f3", "low-level-call", 0.5, 20)],
    "a.patched": [("f4", "reentrancy", 0.8, 30)],
    "b.faulty": [("f5", "events", 0.7, 5)],
    "b.patched": [],
    "a--v1.faulty": [("f6", "reentrancy", 0.4, 30)],
    "a--v1.patched": [("f7", "reentrancy", 0.95, 30)],
    "b--v1.faulty": [("f8", "access-control", 0.6, 20)],
    "b--v1.patched": None,   # scan failed: unknown
}


def _write_scans(run_dir):
    for name, fs in SCANS.items():
        d = run_dir / "scan" / name
        d.mkdir(parents=True)
        if fs is None:
            rec = {"target": name, "status": "failed", "error": "x", "shared": [], "internal": [], "scores": {}}
        else:
            sh, it = zip(*[_finding(f, c) for f, c, _, _ in fs]) if fs else ((), ())
            rec = {"target": name, "status": "findings" if fs else "zero_findings", "shared": list(sh),
                   "internal": list(it), "scores": {"c1": {f: s for f, _, s, _ in fs},
                                                    "severity": {f: v for f, _, _, v in fs}}}
        (d / "scan.json").write_text(json.dumps(rec), encoding="utf-8")


# outcome per (target, finding): confirmed on a.faulty/f1 and b--v1.faulty, no violation elsewhere,
# a.faulty/f2 timed out (unknown)
OUT = {("a.faulty", "f1"): ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"),
       ("a.faulty", "f2"): (None, "TIME_BUDGET_EXCEEDED"),
       ("a.patched", "f4"): ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"),
       ("a--v1.faulty", "f6"): ("UNCONFIRMED", "EVIDENCE_CONTRADICTION"),
       ("a--v1.patched", "f7"): ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"),
       ("b--v1.faulty", "f8"): ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED")}


def stub_run(calls):
    def run(contract, *, run_id, top_k, provider, stages, artifacts_root, budget, targets, generate):
        calls.append(run_id)
        tname, fid, _ = run_id.split("__")
        v, rc = OUT[(tname, fid)]
        d = Path(artifacts_root) / run_id
        (d / "pipeline").mkdir(parents=True)
        (d / "export").mkdir()
        row = {"decision": "job", "finding_id": fid, "outcome": {"verdict": v, "reason_code": rc,
               "execution_status": "COMPLETED" if v else "TIMEOUT", "attempt_id": run_id + ".t1",
               "attempt_ids": [run_id + ".t1"], "result_path": None},
               "resources": {"tries": 1, "prompt_tokens": 100, "completion_tokens": 50, "wall_time_ms": 1000,
                             "verifier_ms": 400}}
        (d / "pipeline" / "summary.json").write_text(json.dumps({"rows": [row]}), encoding="utf-8")
        (d / "export" / "attempts.jsonl").write_text("{}\n", encoding="utf-8")
        (d / "export" / "index.json").write_text("{}", encoding="utf-8")
        return {}
    return run


class ArmsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.run_dir = self.tmp / "run"
        _write_scans(self.run_dir)
        self.freeze = _freeze()
        self.scans = {n: json.loads((self.run_dir / "scan" / n / "scan.json").read_text()) for n in SCANS}
        self.targets = [SimpleNamespace(case_id=x["case_id"], source_path=Path(x["source"])) for x in TARGETS]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _plan(self, median=1000.0):
        return arms.make_plan(self.freeze, self.scans, median)

    def test_budget_k_and_freeze_check(self):
        self.assertEqual(self.freeze["budget_k"], {"clean": 1, "transformed": 1})
        live = json.loads(json.dumps(self.freeze["state"]))
        self.assertEqual(arms.check_freeze(self.freeze, live), [])
        live["lock_sha256"] = "other"
        live["targets"][0]["source_sha256"] = "changed"
        probs = arms.check_freeze(self.freeze, live)
        self.assertTrue(any("lock_sha256" in p for p in probs))
        self.assertTrue(any("a.faulty: source_sha256" in p for p in probs))

    def test_plan_keys_exclude_non_executable(self):
        plan = self._plan()
        keys = {(k["target"], k["finding_id"]) for k in plan["execution_keys"]}
        self.assertEqual(keys, {("a.faulty", "f1"), ("a.faulty", "f2"), ("a.patched", "f4"), ("a--v1.faulty", "f6"),
                                ("a--v1.patched", "f7"), ("b--v1.faulty", "f8")})
        self.assertEqual(plan["matrix"], "full")
        big = self._plan(median=3600 * 1000.0)     # 6 keys x 3 seeds x 1 h > 8 h -> pre-registered subset
        self.assertTrue(big["matrix"].startswith("subset"))
        self.assertEqual(big["seeds"], [7])

    def test_selection_one_job_per_target(self):
        pool = arms.pool_rows(self.freeze, self.scans)
        sel = arms.select(arms.ordering([r for r in pool if r["kind"] == "case"], "c1"), None)
        self.assertEqual(sel, [("a.faulty", "f1"), ("a.patched", "f4")])
        sel1 = arms.select(arms.ordering([r for r in pool if r["kind"] == "variant"], "c1"), 1)
        self.assertEqual(sel1, [("a--v1.patched", "f7")])   # C1 puts the patched variant first: budget spent there

    def test_execute_resumable_and_records(self):
        plan = self._plan()
        calls = []
        arms.execute_all(self.run_dir, self.freeze, plan, self.targets, provider_factory=lambda s: None,
                         run_fn=stub_run(calls), stages_factory=lambda: object(), log=lambda *a: None, limit=4)
        self.assertEqual(len(calls), 4)
        arms.execute_all(self.run_dir, self.freeze, plan, self.targets, provider_factory=lambda s: None,
                         run_fn=stub_run(calls), stages_factory=lambda: object(), log=lambda *a: None)
        self.assertEqual(len(calls), 18)                    # 6 keys x 3 seeds, none run twice
        self.assertEqual(len(set(calls)), 18)
        prog = json.loads((self.run_dir / "progress.json").read_text())
        self.assertEqual(prog["done"], 18)
        arms.build_records(self.run_dir, self.freeze, plan)
        att = arms.read_jsonl(self.run_dir / "records" / "attempts.jsonl")
        cls = {(a["target"], a["finding_id"]): a["class"] for a in att if a["seed"] == 7}
        self.assertEqual(cls[("a.faulty", "f1")], "confirmed")
        self.assertEqual(cls[("a.faulty", "f2")], "exec_unknown")     # timeout is unknown, not a negative
        self.assertEqual(cls[("a--v1.faulty", "f6")], "verifier_failure")
        self.assertEqual(cls[("a.patched", "f4")], "generation_failure")

    def test_tables_reconcile_and_are_byte_identical(self):
        plan = self._plan()
        arms.execute_all(self.run_dir, self.freeze, plan, self.targets, provider_factory=lambda s: None,
                         run_fn=stub_run([]), stages_factory=lambda: object(), log=lambda *a: None)
        arms.build_records(self.run_dir, self.freeze, plan)
        rec = self.run_dir / "records"
        t1 = RT.p62_tables(rec)
        t2 = RT.p62_tables(rec)
        self.assertEqual(t1.encode(), t2.encode())
        self.assertIn("Reconciliation: all rows reconcile.", t1)
        # clean stratum, K=1, D (C1): a.faulty confirmed, b.faulty scanner miss
        line = next(x for x in t1.splitlines() if x.startswith("| clean | 7 | D C1 |"))
        cells = [c.strip() for c in line.strip("|").split("|")]
        self.assertEqual(cells[3:12], ["1", "2", "1", "1", "0", "0", "0", "0", "0"])
        # transformed: b--v1.patched scan failed (unknown), never counted in TN
        line = next(x for x in t1.splitlines() if x.startswith("| transformed | A |"))
        self.assertEqual([c.strip() for c in line.strip("|").split("|")][6], "1")
        # CLI writes the same bytes twice
        out = self.tmp / "out"
        args = ["--p62", "run", "--artifacts-root", str(self.tmp), "--out", str(out)]
        RT.main(args)
        b1 = (out / "p6.2-results.md").read_bytes()
        RT.main(args)
        self.assertEqual(b1, (out / "p6.2-results.md").read_bytes())


if __name__ == "__main__":
    unittest.main()
