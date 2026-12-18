"""P3.1 unit tests: job state machine, heuristic ranking, records, planning, prompt hygiene.

No toolchain needed. Run: python -m unittest discover -s tests/agents -v
"""

import json
import unittest

from support import ROOT, TempArtifacts, fenced  # noqa: F401  (sets sys.path)

from agent import heuristic, jobs as J, records
from agent.bounded import build_prompt, parse_response
from agent.pipeline import plan_stage
from agent.targets import load_targets
from verification.recipe import load_recipe


def _job(store, job_id="job-001-x", **kw):
    args = dict(job_id=job_id, run_id="r", finding_id="f1", case_id="access-faulty",
                recipe="verification/recipes/access-faulty.json", rank=1, budget={"max_tries": 1})
    args.update(kw)
    return store.create(**args)


class StateMachine(TempArtifacts):
    def test_legal_path_and_terminal(self):
        s = J.JobStore(self.root)
        j = _job(s)
        self.assertEqual(j["state"], J.PENDING)
        j = s.transition(j, J.RUNNING)
        j = s.transition(j, J.DONE)
        for to in (J.PENDING, J.RUNNING, J.FAILED, J.CANCELLED):
            with self.assertRaises(J.JobStateError):
                s.transition(s.get(j["job_id"]), to)

    def test_illegal_shortcut(self):
        s = J.JobStore(self.root)
        with self.assertRaises(J.JobStateError):
            s.transition(_job(s), J.DONE)        # PENDING -> DONE skips RUNNING

    def test_create_is_idempotent(self):
        s = J.JobStore(self.root)
        a = _job(s)
        s.transition(a, J.RUNNING)
        b = _job(s)                              # planning again must not reset or duplicate
        self.assertEqual(b["state"], J.RUNNING)
        self.assertEqual(len(s.all()), 1)

    def test_recover_running_to_pending_keeps_tries(self):
        s = J.JobStore(self.root)
        j = s.transition(_job(s), J.RUNNING)
        s.record_try(j, {"attempt_id": "job-001-x.t1", "execution_status": "COMPLETED",
                         "verdict": "UNCONFIRMED", "reason_code": "NO_VIOLATION_ESTABLISHED"})
        self.assertEqual(s.recover(), ["job-001-x"])
        j = s.get("job-001-x")
        self.assertEqual(j["state"], J.PENDING)
        self.assertEqual(len(j["tries"]), 1)

    def test_record_try_never_duplicates(self):
        s = J.JobStore(self.root)
        j = _job(s)
        e = {"attempt_id": "a.t1", "execution_status": "COMPLETED", "verdict": None, "reason_code": "X",
             "prompt_tokens": 10, "completion_tokens": 5, "llm_calls": 1}
        s.record_try(j, e)
        s.record_try(j, dict(e))
        j = s.get(j["job_id"])
        self.assertEqual(len(j["tries"]), 1)
        self.assertEqual(j["resources"]["prompt_tokens"], 10)

    def test_single_outcome(self):
        s = J.JobStore(self.root)
        j = _job(s)
        s.set_outcome(j, {"attempt_id": "a.t1"})
        s.set_outcome(s.get(j["job_id"]), {"attempt_id": "a.t1"})       # same outcome again is a no-op
        with self.assertRaises(J.JobStateError):
            s.set_outcome(s.get(j["job_id"]), {"attempt_id": "a.t2"})

    def test_cancel_pending_and_running(self):
        s = J.JobStore(self.root)
        self.assertEqual(s.request_cancel(_job(s, "job-a")["job_id"])["state"], J.CANCELLED)
        b = s.transition(_job(s, "job-b"), J.RUNNING)
        b = s.request_cancel(b["job_id"])
        self.assertEqual(b["state"], J.RUNNING)
        self.assertTrue(s.cancel_requested("job-b"))

    def test_job_file_is_complete_json(self):
        s = J.JobStore(self.root)
        j = _job(s)
        data = json.loads(s.path(j["job_id"]).read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], J.JOB_SCHEMA)
        self.assertFalse(list(s.dir.glob("*.tmp")))


class Heuristic(unittest.TestCase):
    def test_named_and_not_a_model(self):
        self.assertTrue(heuristic.MODEL_ID.startswith("heuristic:"))
        self.assertIn("not a trained model", heuristic.SCORE_SEMANTICS)
        self.assertIn("not a probability", heuristic.SCORE_SEMANTICS)

    def test_order_is_deterministic(self):
        def f(fid, impact, conf):
            return records.finding(finding_id=fid, source_id="sha256:0", build_id=None, location={},
                                   category="c", scanner={"name": "slither", "impact": impact, "confidence": conf})
        fs = [f("b", "Low", "High"), f("a", "Low", "High"), f("c", "High", "Medium")]
        self.assertEqual([x["finding_id"] for x, _ in heuristic.order(fs)], ["c", "a", "b"])


class Records(unittest.TestCase):
    def test_exact_field_sets(self):
        fd = records.finding(source_id="sha256:0", build_id=None, location={}, category="c", scanner={})
        self.assertEqual(tuple(fd), records.FINDING_FIELDS)
        self.assertTrue(fd["finding_id"].startswith("fd-"))
        rc = records.ranked(finding_id="x", model_id="m", score=0.1, score_semantics="s", rank=1, budget={})
        self.assertEqual(tuple(rc), records.RANKED_FIELDS)
        ur = records.untested_result(attempt_id="u", finding_id="x", reason_code="UNSUPPORTED_TARGET")
        self.assertEqual(tuple(ur), records.ATTEMPT_RESULT_FIELDS)
        self.assertEqual(ur["execution_status"], "UNSUPPORTED")
        with self.assertRaises(ValueError):
            records.untested_result(attempt_id="u", finding_id="x", reason_code="NO_VIOLATION_ESTABLISHED")


class Planning(TempArtifacts):
    def _findings(self, targets):
        by = {t.case_id: t for t in targets}
        fs = [records.finding(finding_id=t.seed_finding_id, source_id=t.source_id, build_id=None,
                              location={}, category=t.category, scanner={"name": "fixture-seed"})
              for t in targets]
        # a scanner finding on the faulty vault in a category no property covers
        fs.append(records.finding(source_id=by["reentrancy-faulty"].source_id, build_id=None, location={},
                                  category="low-level-call",
                                  scanner={"name": "slither", "impact": "Informational", "confidence": "High"}))
        # a finding on bytes no recipe targets
        fs.append(records.finding(source_id="sha256:" + "0" * 64, build_id=None, location={},
                                  category="reentrancy",
                                  scanner={"name": "slither", "impact": "High", "confidence": "High"}))
        return fs

    def test_every_finding_stays_visible(self):
        targets = load_targets()
        fs = self._findings(targets)
        plan = plan_stage(self.root, "r", fs, targets, max_jobs=2, budget={})
        self.assertEqual(len(plan["entries"]), len(fs))
        decisions = [e["decision"] for e in plan["entries"]]
        self.assertEqual(decisions.count("job"), 2)
        self.assertEqual(decisions.count("unsupported"), 2)
        self.assertEqual(decisions.count("not_scheduled"), len(fs) - 4)
        cands = json.loads((self.root / "ranking" / "candidates.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cands), len(fs))
        self.assertTrue(all(c["model_id"] == heuristic.MODEL_ID for c in cands))

    def test_join_is_by_content_not_name(self):
        targets = load_targets()
        # same contract/function names as the faulty vault, different bytes: no recipe matches
        f = records.finding(source_id="sha256:" + "1" * 64, build_id=None,
                            location={"path": "verification/fixtures/Vault.sol", "contract": "Vault",
                                      "function": "withdraw"},
                            category="reentrancy", scanner={"name": "slither", "impact": "High", "confidence": "High"})
        plan = plan_stage(self.root, "r", [f], targets, max_jobs=4, budget={})
        self.assertEqual(plan["entries"][0]["decision"], "unsupported")


class PromptHygiene(unittest.TestCase):
    def test_no_reference_trigger_or_test_data_in_prompt(self):
        recipe = load_recipe(ROOT / "verification/recipes/reentrancy-faulty.json")
        finding = {"category": "reentrancy", "location": {"contract": "Vault", "function": "withdraw"},
                   "scanner": {"name": "slither", "check": "reentrancy-eth"}}
        system, user = build_prompt(recipe, finding, [])
        text = system + user
        ref_src = (ROOT / "verification/reference/ReentrancyAttacker.sol").read_text(encoding="utf-8")
        for needle in ("ReentrancyAttacker", "ref:reentrancy", "drain-v1", "takeover-v1", "collect()",
                       "verification/reference", "tests/"):
            self.assertNotIn(needle, text)
        self.assertNotIn(ref_src.strip()[:200], text)
        self.assertIn("VAULT-HONEST-SOLVENCY-01", text)
        self.assertIn("contract Vault", user)

    def test_case_reference_triggers_never_reach_a_prompt(self):
        """verification/reference/cases/ is evaluator-only, and benchmark labels are stripped."""
        ref_dir = ROOT / "verification/reference/cases"
        refs = sorted(ref_dir.glob("*.json"))
        self.assertGreater(len(refs), 0)
        needles = {"verification/reference", "ref:case:", "evaluator_only", "EVALUATOR-ONLY", "<yes> <report>"}
        for sol in ref_dir.glob("*.sol"):
            needles.add(sol.stem)
            body = sol.read_text(encoding="utf-8")
            needles.add(body[body.index("contract "):][:120])
        for path in refs:
            ref = json.loads(path.read_text(encoding="utf-8"))
            self.assertIs(ref.get("evaluator_only"), True, path.name)
            needles.add(ref["proposal_id"])
            needles.add(ref["description"][:60])
            for step in ref["steps"]:
                for arg in step.get("args", []):
                    if isinstance(arg, str) and arg.startswith("0x") and len(arg) > 10:
                        needles.add(arg)      # hand-computed calldata
        # benchmark header labels and the case's own review / patch text
        needles |= {"@vulnerable_at_lines", "@source:", "@author:", "<yes>", "<report>"}
        for case_path in (ROOT / "verification/cases").glob("*/case.json"):
            case = json.loads(case_path.read_text(encoding="utf-8"))
            for text in (case.get("description"), (case.get("patch") or {}).get("why"),
                         (case.get("review") or {}).get("note"), (case.get("review") or {}).get("reviewer")):
                if text:
                    needles.add(text[:60])
        n = 0
        case_recipes = sorted((ROOT / "verification/cases").glob("*/recipe.*.json"))
        # P6 paired variants: every variant recipe, accepted or excluded, goes through the same prompt check
        variant_recipes = sorted((ROOT / "verification/cases").glob("*/variants/*/recipe.*.json"))
        for vj in (ROOT / "verification/cases").glob("*/variants/*/variant.json"):
            rec = json.loads(vj.read_text(encoding="utf-8"))
            reason = (rec.get("validation") or {}).get("exclusion_reason")
            if reason:
                needles.add(reason[:60])
        for recipe_path in case_recipes + variant_recipes:
            recipe = load_recipe(recipe_path)
            cls = recipe["finding_id"].split(":")[1]
            finding = {"category": cls, "location": {"contract": recipe["target"]["contract"], "function": None},
                       "scanner": {"name": "slither", "check": None}}
            system, user = build_prompt(recipe, finding, [])
            text = system + user
            for needle in needles:
                self.assertNotIn(needle, text, f"{recipe_path.parent.name}: {needle[:60]}")
            self.assertIn(recipe["property_id"], text)
            # the target block carries no comment at all, and keeps the source's line count
            block = user.split("```solidity\n", 1)[1].split("\n```", 1)[0]
            self.assertNotIn("//", block.replace("://", ""), recipe_path.parent.name)
            self.assertNotIn("/*", block, recipe_path.parent.name)
            src = (ROOT / recipe["target"]["source"]).read_text(encoding="utf-8")
            self.assertEqual(block.count("\n"), src.count("\n"), recipe_path.parent.name)
            n += 1
        self.assertEqual(n, 56 + len(variant_recipes))   # 28 cases (23 + 5 P6.3 challenge) x (faulty, patched) + variants
        self.assertGreater(len(variant_recipes), 0)
        # and no agent module reads the reference directories
        for module in (ROOT / "agent").glob("*.py"):
            src = module.read_text(encoding="utf-8")
            self.assertNotIn("reference/cases", src, module.name)
            self.assertNotIn('"reference"', src, module.name)


class Parsing(unittest.TestCase):
    def test_json_and_named_solidity(self):
        text = ("blah\n" + fenced("json", '{"steps": [{"op": "deploy", "source": "A.sol", "contract": "A"}]}')
                + fenced("solidity", "// file: A.sol\ncontract A {}"))
        p, files, problem = parse_response(text)
        self.assertIsNone(problem)
        self.assertIn("A.sol", files)

    def test_unnamed_solidity_maps_to_only_deploy(self):
        text = (fenced("json", '{"steps": [{"op": "deploy", "source": "X.sol", "contract": "Y"}]}')
                + fenced("solidity", "contract Y {}"))
        _, files, _ = parse_response(text)
        self.assertEqual(list(files), ["X.sol"])

    def test_no_json(self):
        p, _, problem = parse_response("I could not do it.")
        self.assertIsNone(p)
        self.assertIsNotNone(problem)


if __name__ == "__main__":
    unittest.main()
