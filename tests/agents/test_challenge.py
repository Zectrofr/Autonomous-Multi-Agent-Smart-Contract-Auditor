"""P6.3 challenge stratum: cells, runner (stub run functions, no model) and tables."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from support import ROOT

from evidence.canonical import write_canonical
from pipeline import challenge as CH
from scripts.tables_extra import p63_tables, wilson
from verification.cases import CASES, REFERENCES, load_case, render
from verification.proposal import load_proposal

CELLS = {"p63-d1n1": (1, 1), "p63-d2n1": (2, 1), "p63-d3n1": (3, 1), "p63-d1n2": (1, 2), "p63-d1n3": (1, 3)}


class Cells(unittest.TestCase):
    def test_five_cells_one_family_unreviewed(self):
        cells = CH.challenge_cells()
        self.assertEqual({k: (v["depth"], v["tx_count"]) for k, v in cells.items()}, CELLS)
        fams = set()
        for cid in CELLS:
            case = load_case(CASES / cid)
            fams.add(case["family_id"])
            self.assertEqual(case["review"]["status"], "UNREVIEWED", cid)
            self.assertIsNone(case["review"]["reviewer"], cid)
            self.assertEqual(case["time"], {"step_delay_s": 60}, cid)
            self.assertEqual(case["template"], "access-owner-integrity/v1", cid)
            for v in ("faulty", "patched"):
                on_disk = json.loads((CASES / cid / f"recipe.{v}.json").read_text(encoding="utf-8"))
                self.assertEqual(on_disk, render(case, v), f"{cid}.{v}")
                self.assertNotIn("challenge", on_disk)
            ref = load_proposal(REFERENCES / f"{cid}.json")
            self.assertIs(ref.data["evaluator_only"], True)
            self.assertEqual(len(ref.steps), CELLS[cid][1], cid)      # tx count = actor transactions needed
        self.assertEqual(fams, {"fam:p63:unguarded-owner-change"})

    def test_targets_and_jobs(self):
        tg = CH.challenge_targets()
        self.assertEqual(len(tg), 10)
        self.assertTrue(all(not t.reviewed for t in tg))
        jobs = CH.plan_jobs(tg, CH.challenge_cells(), [7, 2, 3])
        self.assertEqual(len(jobs), 30)
        self.assertEqual(len({j["name"] for j in jobs}), 30)
        p = CH.projection(len(jobs), len(tg), 3)
        self.assertAlmostEqual(p["projected_gpu_s"], 30 * 89.7, places=1)

    def test_seed_stages_scan_returns_only_the_seed(self):
        t = next(t for t in CH.challenge_targets() if t.case_id == "p63-d2n1.faulty")
        out = CH.SeedStages(t.seed_finding_id).scan(t.source_path, t.solc, None, [t])
        self.assertEqual([f["finding_id"] for f in out["shared"]], [t.seed_finding_id])
        with self.assertRaises(ValueError):
            CH.SeedStages("case:access-control:other:faulty").scan(t.source_path, t.solc, None, [t])

    def test_reference_trigger_not_in_prompt(self):
        from agent.bounded import build_prompt
        from verification.recipe import load_recipe
        for cid in CELLS:
            ref = json.loads((REFERENCES / f"{cid}.json").read_text(encoding="utf-8"))
            for v in ("faulty", "patched"):
                recipe = load_recipe(CASES / cid / f"recipe.{v}.json")
                finding = {"category": "access-control", "location": {"contract": "Treasury", "function": None},
                           "scanner": {"name": "case-seed", "check": None}}
                system, user = build_prompt(recipe, finding, [])
                for needle in (ref["proposal_id"], ref["description"][:40], "evaluator_only", "EVALUATOR-ONLY",
                               load_case(CASES / cid)["patch"]["why"][:40]):
                    self.assertNotIn(needle, system + user, f"{cid}.{v}")


# ---------------------------------------------------------------- stub runner ---------------
class FakeTarget:
    def __init__(self, case_id):
        self.case_id = case_id
        self.source_path = Path("unused.sol")


def _jobs(seeds=(7, 2)):
    out = []
    for s in seeds:
        for cid, (d, n) in sorted(CELLS.items()):
            for side in ("faulty", "patched"):
                tid = f"{cid}.{side}"
                out.append({"name": CH.job_name(tid, s), "target": tid, "base_case": cid, "side": side, "depth": d,
                            "tx_count": n, "seed": s, "finding_id": f"case:access-control:{cid}:{side}"})
    return out


def stub_run(behaviour):
    """behaviour(name) -> dict(verdict, reason_code, violated, valid) or 'crash' or 'no_summary'."""
    calls = []

    def run_fn(contract, *, run_id, artifacts_root, **kw):
        calls.append(run_id)
        b = behaviour(run_id)
        if b == "crash":
            raise RuntimeError("stub crash")
        d = Path(artifacts_root) / run_id
        d.mkdir(parents=True, exist_ok=True)
        if b == "no_summary":
            return
        att = f"job-001.{run_id}.t1"
        fid = next(j["finding_id"] for j in _jobs((7, 2, 3)) if j["name"] == run_id)
        write_canonical(d / "pipeline" / "summary.json", {"rows": [{
            "decision": "job", "finding_id": fid,
            "outcome": {"attempt_id": att, "verdict": b["verdict"], "reason_code": b["reason_code"],
                        "execution_status": b.get("execution_status", "COMPLETED")},
            "resources": {"tries": 2, "wall_time_ms": 1000, "prompt_tokens": 100, "completion_tokens": 20}}]})
        if b.get("violated") is not None:
            vdir = d / "verification" / att
            write_canonical(vdir / "attempt_result.json", {"evidence_manifest_ref": {"valid": b.get("valid", True)}})
            write_canonical(vdir / "replay_comparison.json", {"violated": b["violated"]})
        (d / "export").mkdir(parents=True, exist_ok=True)
        (d / "export" / "attempts.jsonl").write_text("{}\n", encoding="utf-8")
        (d / "export" / "index.json").write_text("{}", encoding="utf-8")
    return run_fn, calls


REPLAYED = {"verdict": "UNCONFIRMED", "reason_code": "EVIDENCE_INCOMPLETE", "violated": [True, True]}
NO_VIOL = {"verdict": "UNCONFIRMED", "reason_code": "NO_VIOLATION_ESTABLISHED", "violated": [False, False]}


def mixed(name):
    if name.startswith("p63-d3n1.faulty__s7"):
        return "crash"
    if name.startswith("p63-d3n1.faulty__s2"):
        return {"verdict": None, "reason_code": "TIME_BUDGET_EXCEEDED", "execution_status": "TIMEOUT"}
    if name.startswith("p63-d1n3.faulty__s7"):
        return {**REPLAYED, "violated": [True, False]}
    if name.startswith("p63-d1n3.faulty__s2"):
        return {**REPLAYED, "violated": None}               # evidence files missing
    if name.startswith("p63-d2n1.faulty__s2"):
        return {**REPLAYED, "valid": False}
    return REPLAYED if ".faulty" in name else NO_VIOL


class Runner(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="p63-"))
        self.run_dir = self.tmp / "run"
        self.targets = [FakeTarget(f"{c}.{s}") for c in CELLS for s in ("faulty", "patched")]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _exec(self, behaviour, limit=None, jobs=None):
        run_fn, calls = stub_run(behaviour)
        CH.execute_all(self.run_dir, jobs or _jobs(), self.targets, provider_factory=lambda s: f"p{s}",
                       run_fn=run_fn, stages_factory=lambda fid: None, limit=limit, log=lambda *_: None)
        return calls

    def test_resumable_and_moves_incomplete_aside(self):
        jobs = _jobs()
        stale = self.run_dir / "exec" / jobs[2]["name"]
        stale.mkdir(parents=True)
        (stale / "partial.txt").write_text("x", encoding="utf-8")
        first = self._exec(mixed, limit=3)
        self.assertEqual(first, [j["name"] for j in jobs[:3]])
        self.assertTrue((self.run_dir / "exec" / f"{jobs[2]['name']}.incomplete-1" / "partial.txt").is_file())
        second = self._exec(mixed)
        self.assertEqual(second, [j["name"] for j in jobs[3:]])       # exported jobs are skipped
        third = self._exec(mixed)
        self.assertEqual(third, ["p63-d3n1.faulty__s7"])              # only the crashed one is retried
        prog = json.loads((self.run_dir / "progress.json").read_text(encoding="utf-8"))
        self.assertEqual(prog["total"], len(jobs))

    def test_classes_unknown_never_negative(self):
        self._exec(mixed)
        CH.build_records(self.run_dir)
        rows = {r["name"]: r for r in map(json.loads, (self.run_dir / "records" / "attempts.jsonl")
                                           .read_text(encoding="utf-8").splitlines())}
        self.assertEqual(rows["p63-d3n1.faulty__s7"]["class"], "unknown")      # crash
        self.assertEqual(rows["p63-d3n1.faulty__s7"]["status"], "crashed")
        self.assertEqual(rows["p63-d3n1.faulty__s2"]["class"], "unknown")      # timeout, null verdict
        self.assertEqual(rows["p63-d1n3.faulty__s2"]["class"], "unknown")      # evidence files missing
        self.assertIsNone(rows["p63-d1n3.faulty__s2"]["replay_violated"])
        self.assertEqual(rows["p63-d1n3.faulty__s7"]["class"], "not_replayed")  # one replay did not violate
        self.assertFalse(rows["p63-d1n3.faulty__s7"]["replay_violated"])
        self.assertEqual(rows["p63-d2n1.faulty__s2"]["class"], "not_replayed")  # manifest invalid
        self.assertEqual(rows["p63-d1n1.faulty__s7"]["class"], "violation_replayed")
        self.assertTrue(rows["p63-d1n1.faulty__s7"]["replay_violated"])
        self.assertEqual(rows["p63-d1n1.faulty__s7"]["verdict"], "UNCONFIRMED")
        self.assertEqual(rows["p63-d1n1.patched__s7"]["class"], "not_replayed")
        self.assertEqual(rows["p63-d1n1.faulty__s7"]["tokens"], 120)

    def test_missing_output_is_unknown(self):
        self._exec(lambda n: "no_summary")
        counts = CH.build_records(self.run_dir)
        self.assertEqual(counts["unknown"], counts["attempts"])
        self.assertEqual(counts["not_replayed"], 0)

    def test_policy_rejected_is_decided(self):
        self.assertEqual(CH.row_class({"status": "exported", "verdict": None, "reason_code": "POLICY_REJECTED"}),
                         "not_replayed")
        self.assertEqual(CH.row_class({"status": "exported", "verdict": None, "reason_code": "ENVIRONMENT_FAILURE"}),
                         "unknown")
        self.assertEqual(CH.row_class({"status": "exported", "verdict": "CONFIRMED", "reason_code":
                                       "PROPERTY_VIOLATION_REPLAYED", "replay_violated": None}), "unknown")

    def test_table_is_deterministic(self):
        self._exec(mixed)
        CH.build_records(self.run_dir)
        a = p63_tables(self.run_dir / "records")
        CH.build_records(self.run_dir)
        b = p63_tables(self.run_dir / "records")
        self.assertEqual(a.encode("utf-8"), b.encode("utf-8"))
        self.assertIn("## Success versus call depth", a)
        self.assertIn("## Success versus transaction count", a)
        self.assertIn("## Failure profile", a)
        self.assertNotIn("| CONFIRMED |", a)
        # depth 3 faulty: 2 runs (seeds 7, 2): one crash, one timeout -> 0 decided, 2 unknown
        self.assertIn("| faulty | 3 | p63-d3n1 | 1 | 2 | 2 | 0 | 0 | 2 | n/a | n/a |", a)
        # depth 1 faulty (cell d1n1): 2 runs, both replayed
        self.assertIn("| faulty | 1 | p63-d1n1 | 1 | 2 | 2 | 2 | 0 | 0 | 1.00 |", a)

    def test_wilson(self):
        self.assertIsNone(wilson(0, 0))
        lo, hi = wilson(3, 3)
        self.assertAlmostEqual(hi, 1.0)
        self.assertAlmostEqual(lo, 0.4385, places=3)


class P53Placeholder(unittest.TestCase):
    def test_not_implemented(self):
        from scripts.tables_extra import p53_tables
        with self.assertRaises(NotImplementedError):
            p53_tables(ROOT / "nothing")


if __name__ == "__main__":
    unittest.main()
