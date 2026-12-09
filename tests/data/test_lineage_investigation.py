import unittest

from data.lineage_investigation import reverse_snippets, replay_edits
from data.family_manifest import components, validate_assignments


class ReconstructionTests(unittest.TestCase):
    def test_literal_insertion_reversal_preserves_original_indentation(self):
        original=b"contract X {\n    function f() public {\n        call();\n    }\n}\n"
        snippet=b"require(msg.sender != address(0));"
        buggy=original.replace(b"        call();",snippet+b"\n        call();")
        rebuilt,edits=reverse_snippets(buggy,{"snippets/1.txt":snippet})
        self.assertEqual(rebuilt,original)
        self.assertEqual(replay_edits(buggy,edits),original)
        self.assertEqual(edits[0]["removed_hex"],(b"\n"+snippet).hex())

    def test_earlier_insertion_changes_later_current_offsets(self):
        original=b"a();\nb();\nc();\n"
        a=b"first();";b=b"second();"
        buggy=b"a();\n"+a+b"\nb();\n"+b+b"\nc();\n"
        rebuilt,edits=reverse_snippets(buggy,{"snippets/a":a,"snippets/b":b})
        self.assertEqual(rebuilt,original)
        self.assertEqual(replay_edits(buggy,edits),original)
        self.assertNotEqual(edits[0]["offset_in_current_bytes"],edits[1]["offset_in_current_bytes"])

    def test_unknown_snippet_does_not_edit_source(self):
        raw=b"pragma solidity ^0.5.0;\ncontract X {}\n"
        rebuilt,edits=reverse_snippets(raw,{"snippets/absent":b"not present"})
        self.assertEqual(rebuilt,raw)
        self.assertEqual(edits,[])

    def test_multiple_identical_snippets_have_replayable_occurrences(self):
        snippet=b"check();"
        raw=b"start();\ncheck();\ncheck();\nend();\n"
        rebuilt,edits=reverse_snippets(raw,{"snippets/one":snippet})
        self.assertEqual(rebuilt,b"start();\nend();\n")
        self.assertEqual(len(edits),2)
        self.assertEqual(replay_edits(raw,edits),rebuilt)

    def test_whole_unresolved_cohort_can_be_assigned_together_only(self):
        records=[{"source_id":s,"normalized_sha256":s,"lineage_status":"unresolved",
                  "split_policy":"keep_uncertainty_group_together","uncertainty_group":"cohort",
                  "grouping_reason":"conservative cohort","grouping_evidence":["report"]} for s in ("a","b")]
        groups=components(records,[])
        m={"records":[dict(r,component_id=groups[r["source_id"]]) for r in records],"links":[]}
        with self.assertRaisesRegex(ValueError,"Cross-split"):
            validate_assignments(m,[{"source_id":"a","split":"train"},{"source_id":"b","split":"test"}])
        self.assertEqual(validate_assignments(m,[{"source_id":"a","split":"train"},{"source_id":"b","split":"train"}])["eligible_count"],2)


if __name__ == "__main__": unittest.main()
