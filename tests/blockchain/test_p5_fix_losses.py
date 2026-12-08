"""P5 fixes: route A/B actor funding (B5-1) and attribution labelling without a violation."""

import json
import tempfile
import unittest
from pathlib import Path

from support import ROOT, gate

from verification.chain import ACTOR_GAS_PRICE_WEI
from verification.decide import decide
from verification.recipe import actor_funding, load_recipe

RECIPE = ROOT / "verification/recipes/reentrancy-faulty.json"


class FundingRule(unittest.TestCase):
    def test_allowance_comes_from_the_recipe(self):
        recipe = load_recipe(RECIPE)
        m = recipe.actor_model
        f = actor_funding(recipe)
        self.assertEqual(f["funding_wei"], m["funding_wei"])
        self.assertEqual(int(f["gas_allowance_wei"]), int(m["max_steps"]) * int(m["gas_per_tx"]) * ACTOR_GAS_PRICE_WEI)
        self.assertEqual(int(f["route_b_balance_wei"]), int(m["funding_wei"]) + int(f["gas_allowance_wei"]))


def _route_a_step_ok(attempt_dir: Path, i: int):
    logs = json.loads((attempt_dir / "route_a" / "route_a_result.json").read_text(encoding="utf-8"))["harness_logs"]
    vals = [l.split(":", 1)[1].strip() for l in logs if l.startswith(f"step.{i}.success")]
    return vals[0] if vals else None


@gate
class SameSpendableAmount(unittest.TestCase):
    """A proposal that spends exactly funding_wei behaves the same on both routes; one wei more
    fails on both routes."""

    def _run(self, value_wei: int, tag: str):
        from verification.attempt import run_attempt
        tmp = Path(tempfile.mkdtemp())
        pdir = tmp / "proposal"
        pdir.mkdir()
        prop = {"schema": "amasca.proposal/v1", "proposal_id": f"test:funding:{tag}",
                "property_id": load_recipe(RECIPE)["property_id"], "description": "deposit the whole funding",
                "steps": [{"op": "call", "to": "$victim", "function": "deposit()", "args": [],
                           "value_wei": str(value_wei)}]}
        (pdir / "proposal.json").write_text(json.dumps(prop), encoding="utf-8")
        r = run_attempt(RECIPE, pdir / "proposal.json", f"fund-{tag}", artifacts_root=tmp)
        adir = next((tmp / f"fund-{tag}" / "verification").iterdir())
        runs = sorted(adir.glob("route_b/run-*"))
        steps = [json.loads((d / "transactions.json").read_text(encoding="utf-8"))["steps"][0] for d in runs]
        setup = json.loads((runs[0] / "setup.json").read_text(encoding="utf-8"))
        return r, adir, steps, setup

    def test_exact_funding_succeeds_on_both_routes(self):
        funding = int(load_recipe(RECIPE).actor_model["funding_wei"])
        r, adir, steps, setup = self._run(funding, "exact")
        self.assertEqual(r["execution_status"], "COMPLETED")
        self.assertEqual((r["verdict"], r["reason_code"]), ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"))
        self.assertEqual(_route_a_step_ok(adir, 0), "1")
        self.assertTrue(len(steps) >= 2 and all(s["status"] == "success" for s in steps))
        self.assertEqual(setup["actor_funding"]["funding_wei"], str(funding))   # rule recorded with the run

    def test_one_wei_more_fails_on_both_routes(self):
        funding = int(load_recipe(RECIPE).actor_model["funding_wei"])
        r, adir, steps, _ = self._run(funding + 1, "over")
        self.assertEqual(r["execution_status"], "COMPLETED")
        self.assertEqual((r["verdict"], r["reason_code"]), ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"))
        self.assertEqual(_route_a_step_ok(adir, 0), "0")
        self.assertTrue(len(steps) >= 2 and all(s["status"] == "insufficient_funds" for s in steps))


def _run(violated, touches=True, other_ok=True, digest="d"):
    checks = {"every_window_tx_from_actor": other_ok, "window_trace_touches_target": touches,
              "no_privileged_rpc_in_window": True}
    return {"violated": violated, "observation_digest": digest, "evidence_complete": True,
            "attribution_ok": all(checks.values()), "attribution_checks": checks}


class AttributionWithoutViolation(unittest.TestCase):
    def pair(self, d):
        return d["verdict"], d["reason_code"]

    def test_no_violation_untouched_target_is_no_violation_established(self):
        d = decide([_run(False, touches=False), _run(False, touches=False)], {"completed": True, "violated": False}, [])
        self.assertEqual(self.pair(d), ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"))
        self.assertEqual(d["checks"]["attribution_failed_checks"],
                         [["window_trace_touches_target"], ["window_trace_touches_target"]])
        self.assertFalse(d["checks"]["attribution_ok"])               # detail kept, not hidden
        self.assertIn("window_trace_touches_target", d["explanation"])

    def test_violation_still_needs_attribution(self):
        d = decide([_run(True, touches=False), _run(True, touches=False)], {"completed": True, "violated": True}, [])
        self.assertEqual(self.pair(d), ("UNCONFIRMED", "EVIDENCE_CONTRADICTION"))
        d = decide([_run(True), _run(True, touches=False)], None, [])
        self.assertEqual(self.pair(d), ("UNCONFIRMED", "EVIDENCE_CONTRADICTION"))
        self.assertEqual(self.pair(decide([_run(True), _run(True)], None, [])),
                         ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"))

    def test_other_attribution_failures_still_contradict(self):
        d = decide([_run(False, other_ok=False), _run(False, other_ok=False)], None, [])
        self.assertEqual(self.pair(d), ("UNCONFIRMED", "EVIDENCE_CONTRADICTION"))
        d = decide([_run(False, touches=False, other_ok=False), _run(False, touches=False)], None, [])
        self.assertEqual(self.pair(d), ("UNCONFIRMED", "EVIDENCE_CONTRADICTION"))

    def test_without_check_detail_failure_contradicts(self):
        runs = [{"violated": False, "observation_digest": "d", "evidence_complete": True, "attribution_ok": False}] * 2
        self.assertEqual(self.pair(decide(runs, None, [])), ("UNCONFIRMED", "EVIDENCE_CONTRADICTION"))


if __name__ == "__main__":
    unittest.main()
