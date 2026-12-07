"""P3.2 gate: bounded agent against the real P1 verifier (Anvil + forge), mock model.

Exercises success, unresolved, timeout, rejected and infra-retry paths, resume
without duplicate outcomes, cancellation, and a full pipeline run. Only the
verifier's independent replay can confirm; the model's text never does.

Run: AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/agents -v
"""

import json
import unittest

from support import (ROOT, TempArtifacts, drain_answer, gate, harmless_answer,  # noqa: F401
                     takeover_answer)

from agent import jobs as J
from agent.bounded import run_job
from agent.pipeline import run_pipeline
from agent.providers import MockProvider, ProviderUnavailable
from verification.attempt import load_manifest

FINDING = {"access-faulty": {"finding_id": "f-access", "category": "access-control",
                             "location": {"contract": "Wallet", "function": "setOwner"},
                             "scanner": {"name": "fixture-seed", "check": None}},
           "access-patched": {"finding_id": "f-access-p", "category": "access-control",
                              "location": {"contract": "WalletPatched", "function": "setOwner"},
                              "scanner": {"name": "fixture-seed", "check": None}},
           "reentrancy-faulty": {"finding_id": "f-reent", "category": "reentrancy",
                                 "location": {"contract": "Vault", "function": "withdraw"},
                                 "scanner": {"name": "slither", "check": "reentrancy-eth"}}}


class _Base(TempArtifacts):
    run_id = "p32"

    def make_job(self, case, job_id="job-001", **budget):
        store = J.JobStore(self.root / self.run_id)
        store.create(job_id=job_id, run_id=self.run_id, finding_id=FINDING[case]["finding_id"], case_id=case,
                     recipe=f"verification/recipes/{case}.json", rank=1,
                     budget={"max_tries": 2, "time_s": 600, **budget})
        return store

    def go(self, store, job_id, provider, case):
        return run_job(store, job_id, provider, FINDING[case], run_id=self.run_id, artifacts_root=self.root)

    def attempt_dirs(self):
        d = self.root / self.run_id / "verification"
        return sorted(p.name for p in d.iterdir()) if d.exists() else []

    def result(self, job, n):
        p = self.root / self.run_id / "verification" / job["tries"][n]["attempt_id"] / "attempt_result.json"
        return json.loads(p.read_text(encoding="utf-8"))


@gate
class Success(_Base):
    def test_confirmed_only_through_replay_and_recorded(self):
        store = self.make_job("access-faulty")
        job = self.go(store, "job-001", MockProvider([takeover_answer()]), "access-faulty")
        self.assertEqual(job["state"], J.DONE)
        self.assertEqual(job["outcome"]["verdict"], "CONFIRMED")
        self.assertEqual(len(job["tries"]), 1)
        res = self.result(job, 0)
        self.assertEqual(res["finding_id"], "f-access")
        self.assertGreater(res["resources"]["tokens"], 0)
        m = load_manifest(res)
        g = m["generator"]
        self.assertEqual(g["kind"], "model")
        for k in ("provider", "model_id", "model_version", "prompt_sha256", "prompt_template", "response_sha256"):
            self.assertTrue(g.get(k), k)
        self.assertEqual(len(m["routes"]["B"]), 2)         # two fresh replays behind the verdict
        self.assertTrue(all(b["violated"] for b in m["routes"]["B"]))
        tdir = self.root / self.run_id / "agent" / "job-001" / "t1"
        for f in ("prompt.json", "completion.json", "response.txt", "proposal/proposal.json"):
            self.assertTrue((tdir / f).is_file(), f)
        self.assertGreater(job["resources"]["wall_time_ms"], 0)
        self.assertEqual(job["resources"]["llm_calls"], 1)

    def test_deploying_helper_confirms_reentrancy(self):
        store = self.make_job("reentrancy-faulty")
        job = self.go(store, "job-001", MockProvider([drain_answer()]), "reentrancy-faulty")
        self.assertEqual(job["outcome"]["verdict"], "CONFIRMED")


@gate
class Unresolved(_Base):
    def test_model_claims_are_ignored_and_feedback_flows(self):
        store = self.make_job("access-faulty")
        prov = MockProvider([harmless_answer(), harmless_answer()])
        job = self.go(store, "job-001", prov, "access-faulty")
        self.assertEqual(job["state"], J.DONE)
        self.assertEqual([t["verdict"] for t in job["tries"]], ["UNCONFIRMED", "UNCONFIRMED"])
        self.assertEqual(job["outcome"]["reason_code"], "NO_VIOLATION_ESTABLISHED")
        self.assertIn("try 1: COMPLETED / UNCONFIRMED", prov.calls[1]["user"])
        self.assertNotIn("try 1", prov.calls[0]["user"])

    def test_patched_control_not_confirmed(self):
        store = self.make_job("access-patched", max_tries=1)
        job = self.go(store, "job-001", MockProvider([takeover_answer()]), "access-patched")
        self.assertEqual(job["outcome"]["verdict"], "UNCONFIRMED")


@gate
class Rejected(_Base):
    def test_sender_field_and_garbage_rejected(self):
        bad = takeover_answer().replace('"op": "call"', '"from": "0x0000000000000000000000000000000000000001", "op": "call"', 1)
        store = self.make_job("access-faulty")
        job = self.go(store, "job-001", MockProvider([bad, "no idea, sorry"]), "access-faulty")
        self.assertEqual([t["reason_code"] for t in job["tries"]], ["POLICY_REJECTED", "POLICY_REJECTED"])
        self.assertEqual([t["execution_status"] for t in job["tries"]], ["REJECTED", "REJECTED"])
        self.assertIsNone(job["outcome"]["verdict"])


@gate
class Timeout(_Base):
    def test_model_slower_than_budget(self):
        store = self.make_job("access-faulty", time_s=1)
        job = self.go(store, "job-001", MockProvider([takeover_answer()], delay_s=5), "access-faulty")
        self.assertEqual(job["state"], J.DONE)
        self.assertEqual(job["outcome"]["execution_status"], "TIMEOUT")
        self.assertEqual(job["outcome"]["reason_code"], "TIME_BUDGET_EXCEEDED")
        self.assertIsNone(job["outcome"]["verdict"])


@gate
class RetryAndResume(_Base):
    def test_infra_failure_retries_without_duplicate_outcome(self):
        store = self.make_job("access-faulty")
        prov = MockProvider([ProviderUnavailable("connection refused"), takeover_answer()])
        job = self.go(store, "job-001", prov, "access-faulty")
        self.assertEqual(job["state"], J.PENDING)           # sent back for retry
        self.assertEqual(job["retries"], 1)
        self.assertEqual(job["tries"][0]["execution_status"], "INFRA_ERROR")
        job = self.go(store, "job-001", prov, "access-faulty")
        self.assertEqual(job["state"], J.DONE)
        self.assertEqual(job["outcome"]["verdict"], "CONFIRMED")
        self.assertEqual(len({t["attempt_id"] for t in job["tries"]}), 2)
        before = self.attempt_dirs()
        job = self.go(store, "job-001", MockProvider([]), "access-faulty")   # DONE: nothing re-runs
        self.assertEqual(self.attempt_dirs(), before)
        self.assertEqual(job["outcome"]["verdict"], "CONFIRMED")

    def test_crash_after_verification_adopts_result(self):
        store = self.make_job("access-faulty")
        job = self.go(store, "job-001", MockProvider([takeover_answer()]), "access-faulty")
        before = self.attempt_dirs()
        # Simulate a crash after the verifier wrote its result but before the job was updated.
        job["tries"], job["outcome"], job["state"] = [], None, J.RUNNING
        job["resources"].update(tries=0, llm_calls=0, prompt_tokens=0, completion_tokens=0, verifier_ms=0)
        store.save(job)
        store.recover()
        job = self.go(store, "job-001", MockProvider([AssertionError("model must not be called again")]),
                       "access-faulty")
        self.assertEqual(job["state"], J.DONE)
        self.assertEqual(job["outcome"]["verdict"], "CONFIRMED")
        self.assertEqual(len(job["tries"]), 1)
        self.assertEqual(self.attempt_dirs(), before)       # no second verification

    def test_cancel_between_tries(self):
        store = self.make_job("access-faulty", max_tries=3)

        def answer_then_cancel(system, user):
            store.request_cancel("job-001")
            return harmless_answer()
        job = self.go(store, "job-001", MockProvider([answer_then_cancel, harmless_answer()]), "access-faulty")
        self.assertEqual(job["state"], J.CANCELLED)
        self.assertEqual(len(job["tries"]), 1)
        self.assertEqual(job["outcome"]["verdict"], "UNCONFIRMED")


@gate
class Pipeline(_Base):
    def test_seed_pipeline_keeps_untested_visible(self):
        def by_property(system, user):
            return takeover_answer() if "OWNER-INTEGRITY-01" in user else harmless_answer("VAULT-HONEST-SOLVENCY-01")
        s = run_pipeline("pipe", MockProvider([by_property] * 4), artifacts_root=self.root, max_jobs=1,
                         budget={"max_tries": 1}, use_scanner=False, use_cases=False)
        self.assertEqual(s["findings"], 4)
        self.assertEqual(len(s["rows"]), 4)
        jobs = [r for r in s["rows"] if r["decision"] == "job"]
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["case_id"], "access-faulty")      # ties break by finding id
        self.assertEqual(jobs[0]["outcome"]["verdict"], "CONFIRMED")
        rest = [r for r in s["rows"] if r["decision"] != "job"]
        self.assertTrue(all(r["outcome"]["execution_status"] == "NOT_TESTED" for r in rest))
        self.assertTrue(all(r["outcome"]["reason_code"] == "NOT_SCHEDULED" for r in rest))
        again = run_pipeline("pipe", MockProvider([]), artifacts_root=self.root, max_jobs=1,
                             budget={"max_tries": 1}, use_scanner=False, use_cases=False)
        self.assertEqual(again["rows"], s["rows"])                 # resume: nothing duplicated


if __name__ == "__main__":
    unittest.main()
