import unittest

from data.family_manifest import components, normalized, validate_assignments


def record(sid, h=None, resolved=True, project="project"):
    return {"source_id":sid,"normalized_sha256":h or sid,"lineage_status":"resolved" if resolved else "unresolved",
            "project_lineage":project if resolved else None,"resolution_evidence":["review.json"] if resolved else []}


def manifest(records,links=()):
    groups=components(records,links)
    return {"records":[dict(r,component_id=groups[r["source_id"]]) for r in records],"links":list(links)}


class FamilyTests(unittest.TestCase):
    def test_normalization_preserves_other_bytes(self):
        self.assertEqual(normalized(b"a\r\nb"),b"a\nb")
        self.assertNotEqual(normalized(b"a b"),normalized(b"ab"))

    def test_exact_duplicates_group_without_resolving_lineage(self):
        rows=[record("a","same",False),record("b","same",False)]
        groups=components(rows,[])
        self.assertEqual(groups["a"],groups["b"])
        with self.assertRaisesRegex(ValueError,"Unresolved"):
            validate_assignments(manifest(rows),[{"source_id":"a","split":"train"},{"source_id":"b","split":"train"}])

    def test_original_patch_variant_transitive(self):
        rows=[record(s,project=None,resolved=False) for s in "abcd"]
        links=[{"left":a,"right":b,"kind":k,"evidence":["change.patch"]} for a,b,k in [("a","b","original"),("b","c","patch"),("c","d","variant")]]
        self.assertEqual(len(set(components(rows,links).values())),1)
        self.assertEqual(components(rows,links),components(list(reversed(rows)),list(reversed(links))))

    def test_conflicting_project_assignments(self):
        rows=[record("a",project="one"),record("b",project="two")]
        with self.assertRaisesRegex(ValueError,"Contradictory"):
            components(rows,[{"left":"a","right":"b","kind":"patch","evidence":["diff"]}])

    def test_cross_split_project_leakage(self):
        m=manifest([record("a"),record("b")])
        with self.assertRaisesRegex(ValueError,"Cross-split"):
            validate_assignments(m,[{"source_id":"a","split":"train"},{"source_id":"b","split":"test"}])

    def test_cross_split_exact_duplicate_leakage(self):
        m=manifest([record("a","hash"),record("b","hash")])
        with self.assertRaisesRegex(ValueError,"Cross-split"):
            validate_assignments(m,[{"source_id":"a","split":"validation"},{"source_id":"b","split":"test"}])

    def test_unknown_duplicate_and_missing_assignments(self):
        m=manifest([record("a")])
        for rows,reason in [([],"Missing"),([{"source_id":"z","split":"test"}],"Unknown"),
                            ([{"source_id":"a","split":"train"}]*2,"Duplicate")]:
            with self.assertRaisesRegex(ValueError,reason): validate_assignments(m,rows)

    def test_excluded_unresolved_is_explicit_not_training(self):
        m=manifest([record("a",resolved=False)])
        result=validate_assignments(m,[{"source_id":"a","split":"excluded"}])
        self.assertEqual(result,{"source_count":1,"eligible_count":0,"excluded_count":1})

    def test_uncertainty_group_is_assignable_only_as_one_group(self):
        rows=[dict(record(x,resolved=False),split_policy="keep_uncertainty_group_together",
                   uncertainty_group="uncertain-projects",grouping_evidence=["review"],
                   grouping_reason="possible shared lineage") for x in ("a","b")]
        m=manifest(rows)
        result=validate_assignments(m,[{"source_id":"a","split":"train"},{"source_id":"b","split":"train"}])
        self.assertEqual(result["eligible_count"],2)
        with self.assertRaisesRegex(ValueError,"Cross-split"):
            validate_assignments(m,[{"source_id":"a","split":"train"},{"source_id":"b","split":"test"}])

    def test_links_require_evidence_and_known_ids(self):
        for link,reason in [({"left":"a","right":"b","kind":"patch","evidence":[]},"evidence"),
                            ({"left":"a","right":"z","kind":"patch","evidence":["diff"]},"Unknown")]:
            with self.assertRaisesRegex(ValueError,reason): components([record("a"),record("b")],[link])

    def test_resolved_requires_evidence(self):
        r=record("a");r["resolution_evidence"]=[]
        with self.assertRaisesRegex(ValueError,"requires"): components([r],[])


if __name__ == "__main__": unittest.main()
