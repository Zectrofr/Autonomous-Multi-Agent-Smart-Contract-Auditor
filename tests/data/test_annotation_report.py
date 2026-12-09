import csv
import io
import unittest
from collections import Counter

from data.annotation_report import annotated_rows, classify, summarize


class AnnotationReportTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(contract="a", line="3", source="slither", detector_id="reentrancy-eth")
        self.index = {"a": [("Re-entrancy", {3})]}

    def test_coincident_line_is_insufficient(self):
        rows = [self.row, dict(self.row, detector_id="naming-convention"),
                dict(self.row, source="other"), dict(self.row, line="4")]
        report = summarize(rows, self.index)
        self.assertEqual(report["finding_rows"], 4)
        self.assertEqual(report["annotation_outcomes"], {
            "line_and_category_match": 1, "line_overlap_only": 2, "outside_annotated_lines": 1})

    def test_unresolvable_rows_remain_visible(self):
        self.assertEqual(classify(self.row, {"a": [None, None]}), "ambiguous_source")
        for index in ({}, {"a": [None]}):
            self.assertEqual(classify(self.row, index), "annotation_unavailable")
        for line in ("", "0", "-3", "bad"):
            self.assertEqual(classify(dict(self.row, line=line), self.index), "location_unavailable")

    def test_individual_rows_reconcile_with_summary(self):
        rows = [self.row, dict(self.row, detector_id="naming-convention"),
                dict(self.row, line="4"), dict(self.row, line=""),
                dict(self.row, contract="missing"), dict(self.row, contract="ambiguous")]
        index = dict(self.index, ambiguous=[None, None])
        records = list(annotated_rows(iter(rows), index))
        summary = summarize(iter(rows), index)
        self.assertEqual(len(records), summary["finding_rows"])
        self.assertEqual(dict(Counter(r["annotation_outcome"] for r in records)),
                         summary["annotation_outcomes"])
        self.assertEqual(len(summary["annotation_outcomes"]), 6)
        for number, (original, record) in enumerate(zip(rows, records), start=1):
            self.assertEqual(record, dict(original, csv_record_number=number,
                                          annotation_outcome=classify(original, index)))

    def test_identical_csv_records_have_separate_locators(self):
        payload = ("contract,line,source,detector_id\n"
                   "a,3,slither,reentrancy-eth\n"
                   "a,3,slither,reentrancy-eth\n")
        records = list(annotated_rows(csv.DictReader(io.StringIO(payload)), self.index))
        self.assertEqual(records, [dict(self.row, csv_record_number=number,
                                       annotation_outcome="line_and_category_match")
                                   for number in (1, 2)])

    def test_unavailable_locations_preserve_original_values(self):
        for line in ("", "0", "-3", "bad", None):
            with self.subTest(line=line):
                records = list(annotated_rows([dict(self.row, line=line)], self.index))
                self.assertEqual(records, [dict(self.row, line=line, csv_record_number=1,
                                               annotation_outcome="location_unavailable")])
