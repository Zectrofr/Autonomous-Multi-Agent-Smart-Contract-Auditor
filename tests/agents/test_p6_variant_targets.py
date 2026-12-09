"""P6 paired variants as agent targets: opt-in, accepted only, same family as the base case.

Run: python -m unittest discover -s tests/agents -v
"""

import json
import unittest

from support import ROOT  # noqa: F401  (sets sys.path)

from agent.targets import index, load_targets


class VariantTargets(unittest.TestCase):
    def test_variants_are_opt_in(self):
        self.assertFalse([t for t in load_targets() if t.kind == "variant"])

    def test_accepted_variants_join_by_content_and_keep_the_family(self):
        targets = load_targets(include_variants=True)
        variants = [t for t in targets if t.kind == "variant"]
        accepted = [vj for vj in (ROOT / "verification/cases").glob("*/variants/*/variant.json")
                    if json.loads(vj.read_text(encoding="utf-8"))["status"] == "accepted"]
        self.assertEqual(len(variants), 2 * len(accepted))
        self.assertGreater(len(variants), 0)
        base = {t.case_id: t for t in targets if t.kind == "case"}
        for t in variants:
            cid, rest = t.case_id.split("~", 1)
            side = rest.rsplit(".", 1)[1]
            b = base[f"{cid}.{side}"]
            self.assertEqual(t.family_id, b.family_id)
            self.assertEqual(t.category, b.category)
            self.assertEqual(t.contract, b.contract)
            self.assertNotEqual(t.source_id, b.source_id)       # a different source: no join by name
            # a variant is confirm-eligible only when pinned through its accepted base review
            self.assertEqual(t.reviewed, b.reviewed and t.review_status == b.review_status, t.case_id)
            if not b.reviewed:
                self.assertFalse(t.reviewed)
        self.assertEqual(len(index(targets)), len(targets))      # still one recipe per (source, category)


if __name__ == "__main__":
    unittest.main()
