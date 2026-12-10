"""Automated case validation (automated-validation-v1): status rules, qualification, apply, committed state.

apply() is exercised on a temporary copy of one committed case; the committed state checks read the repo.
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from verification import auto_validate as A
from verification import cases as C
from verification.lock import load_lock, reviewed_case_files
from verification.recipe import AUTO_VALIDATOR, RecipeError, review_accepted, validate_recipe

CASE = "sb-etherstore"     # not validated; copied into a temp tree


def _report(qualifies):
    crit = {k: {"pass": qualifies, "detail": "test"} for k in A.CRITERIA}
    return {"case_manifest_run": "test-run", "seed_runs": ["s1", "s2", "s3"],
            "cases": [{"case_id": CASE, "qualifies": qualifies, "criteria": crit}]}


class StatusRules(unittest.TestCase):
    def _recipe(self, review):
        r = json.loads((C.CASES / CASE / "recipe.faulty.json").read_text(encoding="utf-8"))
        r["review"] = review
        return r

    def test_review_accepted(self):
        self.assertTrue(review_accepted({"status": "REVIEWED", "reviewer": "someone"}))
        self.assertTrue(review_accepted({"status": "AUTO_VALIDATED", "reviewer": AUTO_VALIDATOR}))
        self.assertFalse(review_accepted({"status": "AUTO_VALIDATED", "reviewer": "someone"}))
        self.assertFalse(review_accepted({"status": "REVIEWED", "reviewer": AUTO_VALIDATOR}))
        self.assertFalse(review_accepted({"status": "REVIEWED", "reviewer": " "}))
        self.assertFalse(review_accepted({"status": "UNREVIEWED", "reviewer": None}))
        self.assertFalse(review_accepted(None))

    def test_recipe_validation(self):
        validate_recipe(self._recipe({"status": "AUTO_VALIDATED", "reviewer": AUTO_VALIDATOR, "date": "x"}))
        with self.assertRaises(RecipeError):
            validate_recipe(self._recipe({"status": "AUTO_VALIDATED", "reviewer": "a person"}))
        with self.assertRaises(RecipeError):     # the validator never poses as a person's review
            validate_recipe(self._recipe({"status": "REVIEWED", "reviewer": AUTO_VALIDATOR}))

    def test_manual_review_refuses_validator_name(self):
        with self.assertRaises(ValueError):
            C.review(CASE, AUTO_VALIDATOR, cases_dir=Path(tempfile.gettempdir()) / "nonexistent")


class Criteria(unittest.TestCase):
    def test_patch_size(self):
        self.assertEqual(A.patch_changed_lines(C.CASES / "sb-unprotected0"), 1)
        self.assertEqual(A.patch_changed_lines(C.CASES / "sb-privatebank"), 6)

    def test_covers_needs_matching_sha(self):
        m = {"trusted_set": {"entries": [{"path": "a.sol", "sha256": "11"}]}}
        self.assertIsNone(A._covers(m, {"a.sol": "11"}))
        self.assertIsNotNone(A._covers(m, {"a.sol": "22"}))
        self.assertIsNotNone(A._covers(m, {"b.sol": "11"}))     # unknown is never a pass

    def test_missing_seed_run_fails(self):
        case = C.load_case(C.CASES / "sb-unprotected0")
        with tempfile.TemporaryDirectory() as tmp:
            r = A._seed_check(case, C.CASES / "sb-unprotected0", ["nope-1", "nope-2", "nope-3"], Path(tmp))
        self.assertFalse(r["pass"])
        self.assertFalse(A._seed_check(case, C.CASES / "sb-unprotected0", [], Path("."))["pass"])

    def test_job_joined_by_manifest_sha(self):
        # a scanner finding can take the case's job under its own finding_id: join by sha256 coverage
        files = A._case_files(C.CASES / CASE, "faulty")
        entries = [{"path": k, "sha256": v} for k, v in files.items()]
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "verification" / "a1").mkdir(parents=True)
            (run / "verification" / "a1" / "manifest.json").write_text(
                json.dumps({"trusted_set": {"entries": entries}}), encoding="utf-8")
            job = {"finding_id": "fd-0000", "tries": [{"attempt_id": "a1"}]}
            self.assertTrue(A._job_covers(job, run, files))
            other = A._case_files(C.CASES / CASE, "patched")
            self.assertFalse(A._job_covers(job, run, other))
            self.assertFalse(A._job_covers({"tries": [{"attempt_id": "missing"}]}, run, files))

    def test_no_case_manifest_entry_fails(self):
        r = A._reference_checks({}, C.CASES / CASE, None)
        self.assertFalse(any(v["pass"] for v in r.values()))


class Apply(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amasca-autoval-"))
        self.cases = self.tmp / "verification" / "cases"
        shutil.copytree(C.CASES / CASE, self.cases / CASE)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _snap(self):
        return {p: p.read_bytes() for p in (self.cases / CASE).rglob("*") if p.is_file()}

    def test_non_qualifying_untouched(self):
        snap = self._snap()
        self.assertEqual(A.apply(_report(False), cases_dir=self.cases), {})
        self.assertEqual(self._snap(), snap)

    def test_qualifying_marked_and_variants_pinned(self):
        out = A.apply(_report(True), cases_dir=self.cases)
        self.assertEqual(out[CASE]["pinned"], ["v1", "v2"])
        case = C.load_case(self.cases / CASE)
        self.assertEqual(case["review"]["status"], "AUTO_VALIDATED")
        self.assertEqual(case["review"]["reviewer"], AUTO_VALIDATOR)
        self.assertIn("not a manual review", case["review"]["note"])
        for side in C.VARIANTS:
            r = json.loads((self.cases / CASE / f"recipe.{side}.json").read_text(encoding="utf-8"))
            self.assertEqual(r["review"], case["review"])
        for vj in sorted((self.cases / CASE / "variants").glob("*/variant.json")):
            via = json.loads(vj.read_text(encoding="utf-8"))["pinned_via"]
            self.assertEqual((via["status"], via["reviewer"]), ("AUTO_VALIDATED", AUTO_VALIDATOR))
        members = reviewed_case_files(root=self.tmp)
        self.assertIn(f"verification/cases/{CASE}/recipe.faulty.json", members)
        self.assertIn(f"verification/cases/{CASE}/variants/v1/recipe.faulty.json", members)

    def test_never_overwrites_a_person_review(self):
        C.review(CASE, "a person", cases_dir=self.cases)
        snap = self._snap()
        self.assertEqual(A.apply(_report(True), cases_dir=self.cases), {})
        self.assertEqual(self._snap(), snap)


class CommittedState(unittest.TestCase):
    def test_validated_cases_match_the_record(self):
        rec = json.loads(A.RESULT.read_text(encoding="utf-8"))
        self.assertEqual(rec["policy"], AUTO_VALIDATOR)
        self.assertIn("not a manual review", rec["note"])
        lock = load_lock()
        validated = []
        for d in C.case_dirs():
            review = C.load_case(d)["review"]
            if review["status"] == "AUTO_VALIDATED":
                validated.append(d.name)
                self.assertEqual(review["reviewer"], AUTO_VALIDATOR)
                for side in C.VARIANTS:
                    self.assertIn(f"verification/cases/{d.name}/recipe.{side}.json", lock)
                    self.assertIn(f"verification/cases/{d.name}/{side}.sol", lock)
            if review["status"] == "REVIEWED":
                self.assertNotEqual(review["reviewer"], AUTO_VALIDATOR)
        self.assertEqual(sorted(validated), sorted(rec.get("validated", rec["qualifying"])))
        self.assertTrue(set(rec["qualifying"]) <= set(validated))
        for c in rec["cases"]:
            self.assertEqual(c["qualifies"], not c["failed"], c["case_id"])
            self.assertEqual(c["qualifies"], all(c["criteria"][k]["pass"] for k in A.CRITERIA), c["case_id"])


if __name__ == "__main__":
    unittest.main()
