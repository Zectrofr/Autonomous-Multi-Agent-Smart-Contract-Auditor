"""Prompt size against the model context: source excerpt, provider refusal, job outcome.

A backend that truncates an over-long prompt silently drops the format instructions; the job must
instead show the target excerpt, or record the try as unsupported (never a negative) without a call.
"""

import json
import unittest
from unittest import mock

from support import TempArtifacts, gate, takeover_answer  # noqa: F401

from agent import jobs as J
from agent.bounded import build_prompt, excerpt_source, run_job
from agent.providers import MockProvider, OllamaProvider, PromptTooLarge, estimate_tokens
from verification.recipe import load_recipe, REPO_ROOT

SRC = """pragma solidity ^0.8.0;
interface IUnused { function f() external; }
library SafeMath { function add(uint a, uint b) internal pure returns (uint) { return a + b; } }
library Unrelated { function g() internal pure returns (uint) { return 1; } }
contract Context { function _msgSender() internal view returns (address) { return msg.sender; } }
abstract contract Ownable is Context {
    address public owner;
    string constant NOTE = "brace } inside a string {";
}
contract Other { uint x; }
contract Target is Ownable {
    using SafeMath for uint;
    mapping(address => uint) public balances;
    function deposit() external payable { balances[msg.sender] = balances[msg.sender].add(msg.value); }
}
"""

FINDING = {"finding_id": "f-access", "category": "access-control",
           "location": {"contract": "Wallet", "function": "setOwner"},
           "scanner": {"name": "fixture-seed", "check": None}}


class Excerpt(unittest.TestCase):
    def test_keeps_target_bases_and_used_libraries(self):
        text, omitted = excerpt_source(SRC, "Target")
        for kept in ("contract Target", "abstract contract Ownable", "contract Context", "library SafeMath",
                     "pragma solidity"):
            self.assertIn(kept, text)
        self.assertEqual(omitted, ["IUnused", "Other", "Unrelated"])
        self.assertNotIn("contract Other", text)

    def test_brace_in_string_does_not_end_the_declaration(self):
        text, _ = excerpt_source(SRC, "Target")
        self.assertIn("address public owner;", text)
        self.assertTrue(text.rstrip().endswith("}"))
        self.assertIn('NOTE = "brace } inside a string {";\n}', text)

    def test_unknown_target(self):
        self.assertIsNone(excerpt_source(SRC, "Missing"))


class BuildPrompt(unittest.TestCase):
    recipe = load_recipe(REPO_ROOT / "verification/recipes/access-faulty.json")

    def test_unchanged_without_limit_or_when_it_fits(self):
        a = build_prompt(self.recipe, FINDING, [])
        self.assertEqual(a, build_prompt(self.recipe, FINDING, [], max_chars=10 ** 6))
        self.assertIn("line numbers are kept", a[1])

    def test_excerpt_when_too_long(self):
        full = build_prompt(self.recipe, FINDING, [])
        cut = build_prompt(self.recipe, FINDING, [], max_chars=len(full[0]) + len(full[1]) - 1)
        self.assertIn("Excerpt: the target contract", cut[1])
        self.assertIn("line numbers are NOT kept", cut[1])
        self.assertIn(f"contract {self.recipe['target']['contract']}", cut[1])


class OllamaRefusesOverlongPrompt(unittest.TestCase):
    def test_no_request_when_prompt_plus_answer_exceed_context(self):
        p = OllamaProvider("m", seed=1)
        p.num_ctx = 1000
        with mock.patch.object(OllamaProvider, "identity", return_value={"model_version": "x"}), \
                mock.patch.object(OllamaProvider, "_requests") as rq:
            with self.assertRaises(PromptTooLarge):
                p.complete("s" * 300, "u" * 2400, max_tokens=500, timeout_s=10)
            rq.return_value.post.assert_not_called()

    def test_estimate_is_conservative(self):
        self.assertEqual(estimate_tokens("abcdef"), 2)
        self.assertEqual(estimate_tokens("abcdefg"), 3)

    def test_num_ctx_from_environment(self):
        with mock.patch.dict("os.environ", {"AMASCA_OLLAMA_NUM_CTX": "12288"}):
            self.assertEqual(OllamaProvider("m").context_tokens, 12288)


class _TooSmall(MockProvider):
    """Context too small for any prompt: the call must not reach the model."""
    context_tokens = 2100

    def complete(self, system, user, *, max_tokens, timeout_s):
        raise PromptTooLarge("estimated prompt does not fit")


@gate
class JobOutcome(TempArtifacts):
    run_id = "pfit"

    def test_try_is_unsupported_and_job_stops(self):
        store = J.JobStore(self.root / self.run_id)
        store.create(job_id="job-001", run_id=self.run_id, finding_id="f-access", case_id="access-faulty",
                     recipe="verification/recipes/access-faulty.json", rank=1,
                     budget={"max_tries": 3, "time_s": 600})
        prov = _TooSmall([takeover_answer()])
        job = run_job(store, "job-001", prov, FINDING, run_id=self.run_id, artifacts_root=self.root)
        self.assertEqual(len(job["tries"]), 1, "same source, same size: no further tries")
        t = job["tries"][0]
        self.assertEqual((t["execution_status"], t["verdict"], t["reason_code"]),
                         ("UNSUPPORTED", None, "UNSUPPORTED_TARGET"))
        res = json.loads((self.root / self.run_id / "verification" / t["attempt_id"] / "attempt_result.json")
                         .read_text(encoding="utf-8"))
        self.assertIsNone(res["verdict"])
        self.assertIn("prompt does not fit the model context", job["history"][-1]["note"])
        self.assertEqual(prov.calls, [])


if __name__ == "__main__":
    unittest.main()
