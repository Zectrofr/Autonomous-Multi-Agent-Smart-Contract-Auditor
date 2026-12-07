"""Static checks on the trusted boundary: recipes, proposals and RPC policy.

No chain needed: the policy check runs before any network request.
"""

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from verification.chain import Chain, PolicyViolation  # noqa: E402
from verification.proposal import ProposalError, validate_proposal  # noqa: E402
from verification.recipe import RecipeError, all_recipes, validate_recipe  # noqa: E402

REF = ROOT / "verification" / "reference"


def ref(name):
    return json.loads((REF / name).read_text(encoding="utf-8"))


class RecipeChecks(unittest.TestCase):
    def test_four_recipes_validate(self):
        paths = all_recipes()
        self.assertEqual(len(paths), 4, paths)
        variants = set()
        for p in paths:
            data = json.loads(p.read_text(encoding="utf-8"))
            validate_recipe(data)
            self.assertTrue(data["fixture"])
            variants.add((data["property_id"], data["variant"]))
        self.assertEqual(len(variants), 4)

    def test_privileged_actor_model_rejected(self):
        base = json.loads(all_recipes()[0].read_text(encoding="utf-8"))
        for key, bad in [("impersonation", True), ("storage_edits", True), ("balance_edits", True),
                         ("node_management", True), ("privilege", "admin")]:
            data = copy.deepcopy(base)
            data["actor_model"][key] = bad
            with self.assertRaises(RecipeError, msg=key):
                validate_recipe(data)


class ProposalChecks(unittest.TestCase):
    def test_reference_proposals_validate(self):
        for name in ("reentrancy-drain.json", "access-takeover.json"):
            validate_proposal(ref(name))

    def test_sender_field_rejected(self):
        p = ref("access-takeover.json")
        p["steps"][0]["from"] = "0x" + "f3" * 20
        with self.assertRaises(ProposalError):
            validate_proposal(p)
        p = ref("access-takeover.json")
        p["sender"] = "$victim"
        with self.assertRaises(ProposalError):
            validate_proposal(p)

    def test_only_deploy_and_call(self):
        for op in ("set_balance", "anvil_setStorageAt", "impersonate", "warp", "raw"):
            p = ref("access-takeover.json")
            p["steps"][0]["op"] = op
            with self.assertRaises(ProposalError, msg=op):
                validate_proposal(p)

    def test_extra_step_keys_rejected(self):
        for key, value in [("gas", "1"), ("nonce", "0"), ("storage", {}), ("method", "anvil_mine")]:
            p = ref("access-takeover.json")
            p["steps"][0][key] = value
            with self.assertRaises(ProposalError, msg=key):
                validate_proposal(p)

    def test_placeholders(self):
        p = ref("access-takeover.json")
        p["steps"][0]["args"] = ["$deployer"]
        with self.assertRaises(ProposalError):
            validate_proposal(p)
        p = ref("reentrancy-drain.json")
        p["steps"][0]["args"] = ["$deployed:0"]  # not yet deployed
        with self.assertRaises(ProposalError):
            validate_proposal(p)
        p = ref("access-takeover.json")
        p["steps"][0]["to"] = "$actor"
        with self.assertRaises(ProposalError):
            validate_proposal(p)

    def test_source_must_be_bare_name(self):
        p = ref("reentrancy-drain.json")
        p["steps"][0]["source"] = "../fixtures/Vault.sol"
        with self.assertRaises(ProposalError):
            validate_proposal(p)


class RpcPolicy(unittest.TestCase):
    def test_window_blocks_node_management_and_other_senders(self):
        chain = Chain("http://127.0.0.1:1")   # never contacted: policy fails first
        chain.enter_window("0x" + "bb" * 20)
        for method in ("anvil_setBalance", "anvil_impersonateAccount", "anvil_setStorageAt",
                       "evm_increaseTime", "hardhat_setBalance", "debug_traceTransaction"):
            with self.assertRaises(PolicyViolation, msg=method):
                chain.rpc(method, [])
        with self.assertRaises(PolicyViolation):
            chain.rpc("eth_sendTransaction", [{"from": "0x" + "aa" * 20}])

    def test_observe_phase_is_read_only(self):
        chain = Chain("http://127.0.0.1:1")
        chain.enter_observe()
        with self.assertRaises(PolicyViolation):
            chain.rpc("eth_sendTransaction", [{"from": "0x" + "bb" * 20}])


if __name__ == "__main__":
    unittest.main()
