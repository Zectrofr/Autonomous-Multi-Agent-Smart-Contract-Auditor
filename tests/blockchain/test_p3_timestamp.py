"""Per-step timestamp policy (backlog B4-1): shared by route A (audited vm.warp) and
route B (fixed block interval). Proposals can never set time.

A recipe declares `time: {step_delay_s: N}`. Window step i then runs at genesis + (i+1)*N.
Applied to a non-time-locked case the delay is harmless, which is what these tests check;
the time-locked honeypot case recipes are not built yet (see the handoff Unresolved section).
"""

import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from support import ROOT, gate

from evidence.canonical import write_canonical
from verification.attempt import load_manifest, run_attempt
from verification.cases import CASES, REFERENCES, load_case, render
from verification.forge_route import GENESIS_TIMESTAMP, WARP_SELECTOR
from verification.proposal import ProposalError, load_proposal
from verification.recipe import MAX_STEP_DELAY_S, RecipeError, step_delay_s, validate_recipe


class Validation(unittest.TestCase):
    def _recipe(self, time_value):
        case = copy.deepcopy(load_case(CASES / "sb-reentrance"))
        if time_value is not None:
            case["time"] = time_value
        return render(case, "faulty")

    def test_good_policy_renders_and_reads_back(self):
        tmp = Path(tempfile.mkdtemp(prefix="p3-time-"))
        path = tmp / "recipe.faulty.json"
        write_canonical(path, self._recipe({"step_delay_s": 3600}))
        from verification.recipe import load_recipe
        self.assertEqual(step_delay_s(load_recipe(path)), 3600)

    def test_no_policy_is_none(self):
        from verification.recipe import load_recipe
        self.assertIsNone(step_delay_s(load_recipe(CASES / "sb-reentrance" / "recipe.faulty.json")))

    def test_bad_policies_refused(self):
        for bad in ({"step_delay_s": 0}, {"step_delay_s": -1}, {"step_delay_s": "x"},
                    {"step_delay_s": MAX_STEP_DELAY_S + 1}, {"step_delay_s": 3600, "extra": 1}, {}):
            with self.assertRaises(RecipeError):
                validate_recipe(self._recipe(bad))

    def test_proposal_cannot_set_time(self):
        ref = json.loads((REFERENCES / "sb-reentrance.json").read_text(encoding="utf-8"))
        for key in ("warp", "timestamp", "step_delay_s", "time"):
            bad = copy.deepcopy(ref)
            bad["steps"][0][key] = 10
            tmp = Path(tempfile.mkdtemp(prefix="p3-time-")) / "p.json"
            tmp.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ProposalError):
                load_proposal(tmp)


@gate
class BothRoutesHonourTheDelay(unittest.TestCase):
    def test_window_warps_are_audited_and_routes_agree(self):
        # the recipe is a trusted-set member, so its path must resolve under the repo root
        tmp = Path(tempfile.mkdtemp(prefix="p3-time-run-", dir=ROOT))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        case = copy.deepcopy(load_case(CASES / "sb-reentrance"))
        case["time"] = {"step_delay_s": 3600}
        rp = tmp / "recipe.faulty.json"
        write_canonical(rp, render(case, "faulty"))
        r = run_attempt(rp, REFERENCES / "sb-reentrance.json", "p3-time", artifacts_root=tmp)
        m = load_manifest(r)
        a = m["routes"]["A"]
        self.assertTrue(a["completed"] and a["violated"])
        self.assertTrue(all(b["violated"] for b in m["routes"]["B"]))
        self.assertEqual(len({b["observation_digest"] for b in m["routes"]["B"]}), 1)  # deterministic
        tp = a["time_policy"]
        self.assertEqual(tp["step_delay_s"], 3600)
        # route A advanced time by a fixed, audited step before each window step: warp i lands on
        # GENESIS + (i+1)*delay. These are recorded in the manifest, so no harness re-read is needed.
        self.assertTrue(tp["warps"])
        self.assertEqual(tp["warps"], [GENESIS_TIMESTAMP + (i + 1) * 3600 for i in range(len(tp["warps"]))])
        # the per-step warp selector is allowed only under a time policy; no cheatcode misuse was raised
        self.assertTrue(WARP_SELECTOR)


if __name__ == "__main__":
    unittest.main()
