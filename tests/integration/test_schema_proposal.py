import copy
import json
import unittest
from schemas.proposal_validation import SCHEMA_DIR, validate_fixture_bundle, validate_proposal


class ProposalTests(unittest.TestCase):
    def setUp(self):
        self.bundle = json.loads((SCHEMA_DIR / "valid.fixtures.json").read_text())
        self.attempt = self.bundle[2]["record"]

    def test_valid_examples(self):
        validate_fixture_bundle(self.bundle)

    def test_invalid_examples(self):
        for case in json.loads((SCHEMA_DIR / "invalid.fixtures.json").read_text()):
            with self.assertRaises(ValueError):
                validate_proposal(case["record_type"], case["record"])

    def test_every_failure_status_cannot_confirm(self):
        for status in ("NOT_TESTED", "TIMEOUT", "BUILD_ERROR", "INFRA_ERROR", "UNSUPPORTED", "REJECTED"):
            attempt = dict(self.attempt, execution_status=status, verdict="CONFIRMED")
            with self.assertRaises(ValueError):
                validate_proposal("AttemptResult", attempt)

    def test_malformed_version_fields_units(self):
        for changes in ({"schema_version": "1.0"}, {"unexpected": 1},
                        {"resources": {"wall_time_ms": -1, "tokens": 2, "attempts": 1}},
                        {"resources": {"wall_time_ms": 1, "tokens": True, "attempts": 1}}):
            with self.assertRaises(ValueError):
                validate_proposal("AttemptResult", dict(self.attempt, **changes))

    def test_confirmation_requires_evidence(self):
        a = dict(self.attempt, execution_status="COMPLETED", verdict="CONFIRMED",
                 reason_code="PROPERTY_VIOLATION_REPLAYED")
        with self.assertRaises(ValueError):
            validate_proposal("AttemptResult", a)

    def test_reference_join_and_duplicate_id_rejected(self):
        for mutate in ("wrong_id", "duplicate", "fixture"):
            bundle = copy.deepcopy(self.bundle)
            if mutate == "wrong_id":
                bundle[2]["record"]["finding_id"] = "unrelated"
            elif mutate == "duplicate":
                bundle.append(copy.deepcopy(bundle[2]))
            else:
                bundle[0]["fixture"] = False
            with self.assertRaises(ValueError):
                validate_fixture_bundle(bundle)

    def test_failed_attempt_cannot_create_reviewed_negative(self):
        label = self.bundle[3]["record"]
        label["review_status"] = "APPROVED"
        label["label_value"] = "NEGATIVE_SCOPE"
        label["label_source"].update(reviewer_id="fixture:reviewer",
                                    reviewed_at="2026-12-03T10:00:00Z",
                                    evidence_refs=["fixture:evidence"])
        with self.assertRaisesRegex(ValueError, "Failed or unresolved"):
            validate_fixture_bundle(self.bundle)

    def test_multiple_attempts_preserved(self):
        retry = copy.deepcopy(self.bundle[2])
        retry["record"]["attempt_id"] = "fixture:a2"
        self.bundle.append(retry)
        self.bundle[3]["record"]["attempt_ids"].append("fixture:a2")
        validate_fixture_bundle(self.bundle)

    def test_reviewed_positive_and_scoped_negative_examples(self):
        for verdict, reason, value in (
            ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED", "POSITIVE"),
            ("VERIFIED_NEGATIVE_SCOPE", "SCOPED_NEGATIVE_REVIEWED", "NEGATIVE_SCOPE"),
        ):
            bundle = copy.deepcopy(self.bundle)
            bundle[2]["record"].update(execution_status="COMPLETED", verdict=verdict,
                                      reason_code=reason, evidence_manifest_ref="fixture:manifest")
            label = bundle[3]["record"]
            label.update(review_status="APPROVED", label_value=value)
            label["label_source"].update(reviewer_id="fixture:reviewer",
                                        reviewed_at="2026-12-03T10:00:00Z",
                                        evidence_refs=["fixture:manifest"])
            validate_fixture_bundle(bundle)

    def test_scope_mismatch_rejected(self):
        for field in ("environment_id", "source_id", "build_id"):
            bundle = copy.deepcopy(self.bundle)
            bundle[3]["record"]["scope"][field] = "fixture:other"
            with self.assertRaises(ValueError):
                validate_fixture_bundle(bundle)

    def test_location_and_probability_validation(self):
        finding = copy.deepcopy(self.bundle[0]["record"])
        finding["location"]["end_line"] = 1
        with self.assertRaises(ValueError):
            validate_proposal("Finding", finding)
        rank = dict(self.bundle[1]["record"], score_semantics="CALIBRATED_PROBABILITY", score=2)
        with self.assertRaises(ValueError):
            validate_proposal("RankedCandidate", rank)
        rank["score"] = float("nan")
        with self.assertRaises(ValueError):
            validate_proposal("RankedCandidate", rank)
