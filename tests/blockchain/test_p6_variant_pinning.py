"""B6-3: reviewing a base case pins its accepted variants whose validation evidence still matches.

Works on a copy of one committed case in a temporary tree; no real case is reviewed.
"""

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from verification import cases as C
from verification import variants as V
from verification.lock import reviewed_case_files

CASE = "sb-etherstore"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class VariantPinning(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amasca-pin-"))
        self.cases = self.tmp / "verification" / "cases"
        shutil.copytree(C.CASES / CASE, self.cases / CASE)
        self.vdirs = sorted(p.parent for p in (self.cases / CASE / "variants").glob("*/variant.json"))
        self.assertEqual([d.name for d in self.vdirs], ["v1", "v2"])
        for d in self.vdirs:
            self.assertEqual(json.loads((d / "variant.json").read_text(encoding="utf-8"))["status"], "accepted")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _rec(self, d: Path):
        return json.loads((d / "variant.json").read_text(encoding="utf-8"))

    def _recipe(self, d: Path, side: str):
        return json.loads((d / f"recipe.{side}.json").read_text(encoding="utf-8"))

    def test_review_pins_accepted_variants(self):
        out = C.review(CASE, "tester", cases_dir=self.cases)
        self.assertEqual(out["pinned"], ["v1", "v2"])
        self.assertEqual(out["unpinned"], {})
        for d in self.vdirs:
            rec = self._rec(d)
            self.assertEqual(rec["pinned_via"], {"base_case_id": CASE, "status": "REVIEWED", "reviewer": "tester",
                                                 "date": rec["pinned_via"]["date"]})
            for side in ("faulty", "patched"):
                r = self._recipe(d, side)
                self.assertEqual(r["review"]["status"], "REVIEWED")
                self.assertEqual(r["review"]["pinned_via"], rec["pinned_via"])
                entry = rec["files"][f"recipe.{side}"]
                self.assertEqual(entry["sha256"], _sha(d / f"recipe.{side}.json"))
                self.assertNotEqual(entry["validated_sha256"], entry["sha256"])
        # the pinned variant recipes and sources enter the lock member list (base recipes were not re-rendered)
        members = reviewed_case_files(root=self.tmp)
        for d in self.vdirs:
            rel = d.relative_to(self.tmp).as_posix()
            self.assertIn(f"{rel}/recipe.faulty.json", members)
            self.assertIn(f"{rel}/recipe.patched.json", members)
        # re-review is idempotent: the pinned recipe still matches its recorded sha256
        self.assertEqual(C.review(CASE, "tester", cases_dir=self.cases)["pinned"], ["v1", "v2"])

    def test_stale_variant_not_pinned(self):
        v2 = self.vdirs[1]
        before = {s: (v2 / f"recipe.{s}.json").read_bytes() for s in ("faulty", "patched")}
        with open(v2 / "faulty.sol", "ab") as fh:
            fh.write(b"\n// changed after validation\n")
        out = C.review(CASE, "tester", cases_dir=self.cases)
        self.assertEqual(out["pinned"], ["v1"])
        self.assertIn("faulty.sol does not match", out["unpinned"]["v2"])
        rec = self._rec(v2)
        self.assertNotIn("pinned_via", rec)
        for s in ("faulty", "patched"):
            self.assertEqual((v2 / f"recipe.{s}.json").read_bytes(), before[s])
            self.assertEqual(self._recipe(v2, s)["review"]["status"], "UNREVIEWED")
        members = reviewed_case_files(root=self.tmp)
        self.assertFalse(any("/variants/v2/" in m for m in members))

    def test_changed_recipe_or_unaccepted_not_pinned(self):
        v1, v2 = self.vdirs
        r = self._recipe(v1, "patched")
        r["description"] += " edited"
        (v1 / "recipe.patched.json").write_text(json.dumps(r), encoding="utf-8")
        rec = self._rec(v2)
        rec["status"] = "excluded"
        (v2 / "variant.json").write_text(json.dumps(rec), encoding="utf-8")
        out = C.review(CASE, "tester", cases_dir=self.cases)
        self.assertEqual(out["pinned"], [])
        self.assertIn("recipe.patched.json", out["unpinned"]["v1"])
        self.assertIn("not accepted", out["unpinned"]["v2"])

    def test_unreviewed_base_pins_nothing(self):
        snap = {p: p.read_bytes() for p in (self.cases / CASE).rglob("*") if p.is_file()}
        out = V.pin_variants(CASE, cases_dir=self.cases)
        self.assertEqual(out["pinned"], [])
        self.assertEqual({p: p.read_bytes() for p in (self.cases / CASE).rglob("*") if p.is_file()}, snap)
        self.assertEqual(reviewed_case_files(root=self.tmp), [])

    def test_committed_variants_pinned_only_via_accepted_base(self):
        # a committed variant carries pinned_via only if its base case review is accepted
        # (REVIEWED by a person or AUTO_VALIDATED); its lock membership follows the same rule
        from verification.recipe import review_accepted
        members = reviewed_case_files()
        for vj in C.CASES.glob("*/variants/*/variant.json"):
            rec = json.loads(vj.read_text(encoding="utf-8"))
            base = C.load_case(vj.parent.parent.parent)
            rel = vj.parent.relative_to(C.REPO_ROOT).as_posix()
            if review_accepted(base["review"]):
                self.assertEqual(rec["pinned_via"]["status"], base["review"]["status"], rel)
                self.assertEqual(rec["pinned_via"]["reviewer"], base["review"]["reviewer"], rel)
                self.assertIn(f"{rel}/recipe.faulty.json", members)
            else:
                self.assertNotIn("pinned_via", rec, rel)
                self.assertFalse(any(m.startswith(rel + "/") for m in members), rel)


if __name__ == "__main__":
    unittest.main()
