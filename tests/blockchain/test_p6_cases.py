"""P6 case growth: new base cases (SWC, Solidity by Example, Ethernaut, the SmartBugs time-lock family).

Static checks run everywhere; the time-lock control needs the toolchain.
"""

import copy
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from support import ROOT, gate

from evidence.canonical import write_canonical
from verification.attempt import load_manifest, run_attempt
from verification.cases import CASES, REFERENCES, load_case, render
from verification.proposal import load_proposal

NEW = ("sb-x-wallet", "sbe-etherstore", "swc-simple-ether-drain", "sbe-delegatecall-1", "sbe-delegatecall-2",
       "eth-fallback", "eth-telephone")


class NewCasesAreWellFormed(unittest.TestCase):
    def test_case_files(self):
        families = set()
        for cid in NEW:
            d = CASES / cid
            case = load_case(d)
            # never a person's review here: unreviewed, or validated by the automated policy
            if case["review"]["status"] == "AUTO_VALIDATED":
                self.assertEqual(case["review"]["reviewer"], "automated-validation-v1", cid)
            else:
                self.assertEqual(case["review"]["status"], "UNREVIEWED", cid)
                self.assertIsNone(case["review"]["reviewer"], cid)
            self.assertTrue(case["family_id"].startswith("fam:"), cid)
            families.add(case["family_id"])
            prov = case["provenance"]
            for key in ("dataset", "license", "repository", "revision", "path", "sha256", "copy_sha256", "copy_note"):
                self.assertTrue(prov.get(key), f"{cid}: provenance.{key}")
            # the committed faulty source is the recorded copy
            self.assertEqual(hashlib.sha256((d / "faulty.sol").read_bytes()).hexdigest(), prov["copy_sha256"], cid)
            self.assertNotEqual((d / "faulty.sol").read_bytes(), (d / "patched.sol").read_bytes(), cid)
            for v in ("faulty", "patched"):
                on_disk = json.loads((d / f"recipe.{v}.json").read_text(encoding="utf-8"))
                self.assertEqual(on_disk, render(case, v), f"{cid}.{v} recipe is stale")
            ref = load_proposal(REFERENCES / f"{cid}.json")
            self.assertIs(ref.data["evaluator_only"], True, cid)
        self.assertEqual(len(families), len(NEW))        # one base case per new family

    def test_extracted_sources_drop_exploit_code(self):
        for cid in ("sbe-etherstore", "sbe-delegatecall-1", "sbe-delegatecall-2"):
            src = (CASES / cid / "faulty.sol").read_text(encoding="utf-8")
            self.assertNotIn("contract Attack", src, cid)

    def test_time_policy_only_where_declared(self):
        self.assertEqual(load_case(CASES / "sb-x-wallet")["time"], {"step_delay_s": 60})
        for cid in NEW[1:]:
            self.assertNotIn("time", load_case(CASES / cid), cid)


@gate
class TimeLockNeedsThePolicy(unittest.TestCase):
    """sb-x-wallet: Collect needs now > unlockTime, set at deposit. With the recipe's per-step
    policy the reference trigger's withdrawal lands in a later block and both routes violate.
    With the policy removed the routes disagree: route A runs the window at one timestamp (the
    lock holds), route B's default 1 s blocks unlock it. That disagreement is what the shared
    policy removes, and it is never reported as a replay-backed violation."""

    def _run(self, case, tag):
        tmp = Path(tempfile.mkdtemp(prefix="p6-time-", dir=ROOT))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        rp = tmp / "recipe.faulty.json"
        write_canonical(rp, render(case, "faulty"))
        return load_manifest(run_attempt(rp, REFERENCES / "sb-x-wallet.json", tag, artifacts_root=tmp))

    def test_with_and_without_policy(self):
        case = load_case(CASES / "sb-x-wallet")
        m = self._run(copy.deepcopy(case), "p6-time-on")
        self.assertTrue(m["routes"]["A"]["violated"])
        self.assertEqual(m["routes"]["A"]["time_policy"]["step_delay_s"], 60)
        self.assertTrue(all(b["violated"] for b in m["routes"]["B"]))
        no_time = copy.deepcopy(case)
        del no_time["time"]
        m2 = self._run(no_time, "p6-time-off")
        self.assertFalse(m2["routes"]["A"]["violated"])
        self.assertIsNone(m2["routes"]["A"]["time_policy"])
        self.assertTrue(all(b["violated"] for b in m2["routes"]["B"]))
        self.assertEqual(m2["decision"]["reason_code"], "EVIDENCE_CONTRADICTION")


if __name__ == "__main__":
    unittest.main()
