"""B5-5: a job's outcome keeps its strongest verifier result, not just its last try.

- REVIEWED recipe: a CONFIRMED try ends the job (already true; still checked).
- UNREVIEWED recipe: a "replays violated, pending review" try ends the job and the outcome records it.
- report (per job / per try) and compare count with the same rule.

The pick/compare tests need no toolchain. The chain test uses the real verifier (Anvil + forge) on an
UNREVIEWED copy of the sb-unprotected0 case recipe (the committed one is AUTO_VALIDATED) and a scripted model.

Run: AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/agents -v
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from support import ROOT, TempArtifacts, fenced, gate, harmless_answer  # noqa: F401

from agent import jobs as J
from agent.bounded import run_job
from agent.compare import summarize
from agent.outcome import PENDING_REVIEW, ends_job, pick_outcome, try_label
from agent.providers import MockProvider
from verification.attempt import load_manifest

CONF = "CONFIRMED / PROPERTY_VIOLATION_REPLAYED"
NOVIO = "UNCONFIRMED / NO_VIOLATION_ESTABLISHED"
REJ = "no verdict (REJECTED / POLICY_REJECTED)"


def _t(aid, verdict, reason, status="COMPLETED"):
    return {"attempt_id": aid, "execution_status": status, "verdict": verdict, "reason_code": reason}


def _manifest(reviewed, replays):
    return {"decision": {"scope": {"recipe_reviewed": reviewed}, "reason_code": "EVIDENCE_CONTRADICTION"},
            "routes": {"B": [{"violated": v} for v in replays]}}


class Labels(unittest.TestCase):
    def test_pending_needs_unreviewed_and_every_replay(self):
        t = _t("a", "UNCONFIRMED", "EVIDENCE_INCOMPLETE")
        self.assertEqual(try_label(t, _manifest(False, [True, True])), PENDING_REVIEW)
        self.assertNotEqual(try_label(t, _manifest(False, [True, False])), PENDING_REVIEW)
        self.assertNotEqual(try_label(t, _manifest(True, [True, True])), PENDING_REVIEW)
        self.assertNotEqual(try_label(t, _manifest(False, [])), PENDING_REVIEW)
        # a contradiction is never pending review, even with violated replays
        c = _t("c", "UNCONFIRMED", "EVIDENCE_CONTRADICTION")
        self.assertNotEqual(try_label(c, _manifest(False, [True, True])), PENDING_REVIEW)

    def test_ends_job(self):
        self.assertTrue(ends_job(CONF))
        self.assertTrue(ends_job(PENDING_REVIEW))
        self.assertFalse(ends_job(NOVIO))
        self.assertFalse(ends_job(REJ))


class Pick(unittest.TestCase):
    def test_strongest_not_last(self):
        tries = [_t("t1", None, "POLICY_REJECTED", "REJECTED"), _t("t2", "UNCONFIRMED", "EVIDENCE_INCOMPLETE"),
                 _t("t3", "UNCONFIRMED", "NO_VIOLATION_ESTABLISHED")]
        self.assertEqual(pick_outcome(tries, [REJ, PENDING_REVIEW, NOVIO])["attempt_id"], "t2")

    def test_confirmed_beats_pending_and_first_pending_wins(self):
        tries = [_t(f"t{i}", None, None) for i in range(1, 5)]
        self.assertEqual(pick_outcome(tries, [PENDING_REVIEW, NOVIO, CONF, NOVIO])["attempt_id"], "t3")
        self.assertEqual(pick_outcome(tries, [NOVIO, PENDING_REVIEW, PENDING_REVIEW, NOVIO])["attempt_id"], "t2")

    def test_fallbacks_unchanged(self):
        tries = [_t("t1", "UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"), _t("t2", None, "COMPILATION_FAILED")]
        self.assertEqual(pick_outcome(tries, [NOVIO, "no verdict (BUILD_ERROR / COMPILATION_FAILED)"])["attempt_id"],
                         "t1")
        only_null = [_t("t1", None, "POLICY_REJECTED", "REJECTED"), _t("t2", None, "TIME_BUDGET_EXCEEDED")]
        self.assertEqual(pick_outcome(only_null, [REJ, REJ])["attempt_id"], "t2")
        self.assertIsNone(pick_outcome([]))


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj), encoding="utf-8")


class CompareRecompute(unittest.TestCase):
    """A pre-B5-5 run: job b's record kept its last try; compare recomputes from the records."""

    def test_per_job_and_per_try_from_records(self):
        with tempfile.TemporaryDirectory() as d:
            run = Path(d) / "r1"
            _write(run / "report" / "report.json", {"run_id": "r1", "provider": {"model_id": "m"},
                                                    "jobs": {"resources": {"prompt_tokens": 1}}})
            attempts = {
                "a.t1": (_t("a.t1", "CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"), _manifest(True, [True, True])),
                "b.t1": (_t("b.t1", "UNCONFIRMED", "EVIDENCE_INCOMPLETE"), _manifest(False, [True, True])),
                "b.t2": (_t("b.t2", "UNCONFIRMED", "EVIDENCE_INCOMPLETE"), _manifest(False, [True, True])),
                "b.t3": (_t("b.t3", "UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"), _manifest(False, [False, False])),
                "c.t1": (_t("c.t1", None, "POLICY_REJECTED", "REJECTED"), {}),
                "c.t2": (_t("c.t2", "UNCONFIRMED", "EVIDENCE_INCOMPLETE"), _manifest(True, [False, False])),
                "u.ns": (_t("u.ns", None, "NOT_SCHEDULED", "NOT_TESTED"), {}),   # not a job try
            }
            for aid, (res, man) in attempts.items():
                _write(run / "verification" / aid / "attempt_result.json", res)
                _write(run / "verification" / aid / "manifest.json", man)
            for jid, fid, tries, recorded in (("a", "fa", ["a.t1"], "a.t1"), ("b", "fb", ["b.t1", "b.t2", "b.t3"], "b.t3"),
                                              ("c", "fc", ["c.t1", "c.t2"], "c.t2")):
                # try entries carry a stale verdict on purpose: compare reads the canonical AttemptResult
                _write(run / "jobs" / f"{jid}.json", {"job_id": jid, "finding_id": fid, "state": "DONE",
                                                     "tries": [_t(a, "UNCONFIRMED", "X") for a in tries],
                                                     "outcome": {"attempt_id": recorded}})
            s = summarize(run)
        self.assertEqual(s["confirmed_jobs"], ["fa"])
        self.assertEqual(s["pending_review_jobs"], ["fb"])
        self.assertEqual(s["replays_violated_jobs"], 2)
        self.assertEqual(s["recorded_outcome_differs"], ["b"])
        self.assertEqual(s["tries"], 6)
        self.assertEqual(s["tries_confirmed"], 1)
        self.assertEqual(s["tries_pending_review"], 2)
        self.assertEqual(s["tries_replays_violated"], 3)
        self.assertEqual(s["attempts"], 7)
        self.assertEqual(s["rejected_proposals"], 1)
        # reason codes come from the canonical AttemptResult, not the manifest decision
        self.assertNotIn("EVIDENCE_CONTRADICTION", s["attempt_reasons"])
        self.assertEqual(s["attempt_reasons"]["EVIDENCE_INCOMPLETE"], 3)
        # a job with a replay-violated try is counted as such, and only once
        self.assertLessEqual(s["replays_violated_jobs"], s["tries_replays_violated"])


def changeowner_answer() -> str:
    p = {"schema": "amasca.proposal/v1", "property_id": "ACCESS-INTEGRITY-02", "description": "t",
         "steps": [{"op": "call", "to": "$victim", "function": "changeOwner(address)", "args": ["$actor"],
                    "value_wei": "0"}]}
    return fenced("json", json.dumps(p))


@gate
class PendingStopsJob(TempArtifacts):
    run_id = "p5jo"

    def _unreviewed_copy(self, recipe):
        """An UNREVIEWED, unpinned copy of a committed case recipe, inside the (gitignored) artifacts tree."""
        tmp = Path(tempfile.mkdtemp(prefix="p5jo-recipe-", dir=ROOT / "artifacts"))
        self.addCleanup(shutil.rmtree, tmp, True)
        data = json.loads((ROOT / recipe).read_text(encoding="utf-8"))
        data["review"] = {"status": "UNREVIEWED", "reviewer": None, "date": None}
        (tmp / "recipe.faulty.json").write_text(json.dumps(data), encoding="utf-8")
        return (tmp / "recipe.faulty.json").relative_to(ROOT).as_posix()

    def _store(self, case, recipe, max_tries=3):
        recipe = self._unreviewed_copy(recipe)
        store = J.JobStore(self.root / self.run_id)
        store.create(job_id="job-001", run_id=self.run_id, finding_id="f-" + case, case_id=case,
                     recipe=recipe, rank=1, budget={"max_tries": max_tries, "time_s": 600})
        return store

    def test_unreviewed_replay_violation_ends_job_and_is_the_outcome(self):
        store = self._store("sb-unprotected0.faulty", "verification/cases/sb-unprotected0/recipe.faulty.json")
        provider = MockProvider([changeowner_answer(), harmless_answer("ACCESS-INTEGRITY-02"),
                                 harmless_answer("ACCESS-INTEGRITY-02")])
        finding = {"finding_id": "f-sb-unprotected0.faulty", "category": "access-control",
                   "location": {"contract": "Unprotected", "function": "changeOwner"},
                   "scanner": {"name": "fixture-seed", "check": None}}
        job = run_job(store, "job-001", provider, finding, run_id=self.run_id, artifacts_root=self.root)
        self.assertEqual(job["state"], J.DONE)
        self.assertEqual(len(job["tries"]), 1, "no further tries after a pending-review try")
        self.assertEqual(len(provider.calls), 1)
        self.assertEqual(job["tries"][0]["label"], PENDING_REVIEW)
        self.assertEqual(job["outcome"]["attempt_id"], job["tries"][0]["attempt_id"])
        self.assertEqual(job["outcome"]["label"], PENDING_REVIEW)
        # never upgraded: the AttemptResult stays UNCONFIRMED / EVIDENCE_INCOMPLETE
        self.assertEqual((job["outcome"]["verdict"], job["outcome"]["reason_code"]),
                         ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))
        res = json.loads((self.root / self.run_id / "verification" / job["tries"][0]["attempt_id"]
                          / "attempt_result.json").read_text(encoding="utf-8"))
        self.assertEqual(res["verdict"], "UNCONFIRMED")
        self.assertFalse(load_manifest(res)["decision"]["scope"]["recipe_reviewed"])
        self.assertIn("pending review", job["history"][-1]["note"])

    def test_no_violation_keeps_trying(self):
        store = self._store("sb-unprotected0.faulty", "verification/cases/sb-unprotected0/recipe.faulty.json",
                            max_tries=2)
        provider = MockProvider([harmless_answer("ACCESS-INTEGRITY-02"), changeowner_answer()])
        finding = {"finding_id": "f-sb-unprotected0.faulty", "category": "access-control",
                   "location": {"contract": "Unprotected", "function": "changeOwner"},
                   "scanner": {"name": "fixture-seed", "check": None}}
        job = run_job(store, "job-001", provider, finding, run_id=self.run_id, artifacts_root=self.root)
        self.assertEqual(len(job["tries"]), 2)
        self.assertEqual([t["label"] for t in job["tries"]][1], PENDING_REVIEW)
        self.assertEqual(job["outcome"]["attempt_id"], job["tries"][1]["attempt_id"])


if __name__ == "__main__":
    unittest.main()
