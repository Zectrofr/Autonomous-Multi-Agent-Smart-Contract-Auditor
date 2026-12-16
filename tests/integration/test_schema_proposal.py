import copy
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from schemas.proposal_validation import SCHEMA_DIR, validate_fixture_bundle, validate_proposal

REAL_RESULTS = Path(__file__).parent / "fixtures" / "verifier_attempt_results.json"
UNTESTED_RESOURCES = "Untested record cannot claim execution resources"
MANIFEST_REF = {"path": "fixture:attempt/manifest.json", "sha256": "ab" * 32, "hash_algorithm": "sha256",
                "valid": True, "errors": []}


class ProposalTests(unittest.TestCase):
    def setUp(self):
        self.bundle = json.loads((SCHEMA_DIR / "valid.fixtures.json").read_text())
        self.attempt = self.bundle[2]["record"]

    def test_valid_examples(self):
        validate_fixture_bundle(self.bundle)

    def test_invalid_examples(self):
        for case in json.loads((SCHEMA_DIR / "invalid.fixtures.json").read_text()):
            with self.assertRaisesRegex(ValueError, re.escape(case["expected_error"])):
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
                                      reason_code=reason, evidence_manifest_ref=dict(MANIFEST_REF))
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


class VerifierAttemptResultTests(unittest.TestCase):
    """evidence_manifest_ref is the verifier's object {path, sha256, hash_algorithm, valid, errors}."""

    def test_real_verifier_records(self):
        # Records copied unchanged from attempt_result.json files of real runs (one per status / reason).
        records = json.loads(REAL_RESULTS.read_text(encoding="utf-8"))["records"]
        self.assertEqual(len(records), 10)
        seen = set()
        for entry in records:
            rec = entry["record"]
            seen.add((rec["execution_status"], rec["verdict"], rec["reason_code"]))
            self.assertIsInstance(rec["evidence_manifest_ref"], dict)
            if rec["execution_status"] == "NOT_TESTED":
                # Known divergence (docs/interfaces.md, open items): verification.attempt.not_scheduled
                # records resources.attempts = 1 and a wall time for an untested finding.
                with self.assertRaisesRegex(ValueError, UNTESTED_RESOURCES):
                    validate_proposal("AttemptResult", rec)
                zeroed = dict(rec, resources={"wall_time_ms": 0, "tokens": 0, "attempts": 0})
                validate_proposal("AttemptResult", zeroed)
            else:
                validate_proposal("AttemptResult", rec)
        self.assertIn(("COMPLETED", "CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"), seen)
        self.assertEqual(len(seen), 9)

    def test_live_verifier_code_path(self):
        # verification.attempt.not_scheduled runs the verifier's own record writer (no chain, no compiler).
        try:
            from verification.attempt import not_scheduled
        except Exception as exc:  # pragma: no cover - verifier dependencies missing
            self.skipTest(f"verifier import failed: {exc}")
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        recipe = Path(__file__).resolve().parents[2] / "verification" / "recipes" / "reentrancy-faulty.json"
        rec = not_scheduled(recipe, "schema-probe", "schema check", artifacts_root=root)
        mpath = Path(rec["evidence_manifest_ref"]["path"])
        if not mpath.is_absolute():
            mpath = Path(__file__).resolve().parents[2] / mpath
        on_disk = json.loads(mpath.with_name("attempt_result.json").read_text(encoding="utf-8"))
        self.assertEqual(on_disk, rec)   # the record as written to disk by the verifier
        self.assertEqual(set(rec["evidence_manifest_ref"]), {"path", "sha256", "hash_algorithm", "valid", "errors"})
        with self.assertRaisesRegex(ValueError, UNTESTED_RESOURCES):
            validate_proposal("AttemptResult", rec)
        validate_proposal("AttemptResult", dict(rec, resources={"wall_time_ms": 0, "tokens": 0, "attempts": 0}))

    def test_string_reference_rejected(self):
        bundle = json.loads((SCHEMA_DIR / "valid.fixtures.json").read_text())
        rec = dict(bundle[2]["record"], execution_status="COMPLETED", verdict="UNCONFIRMED",
                   reason_code="NO_VIOLATION_ESTABLISHED")
        validate_proposal("AttemptResult", dict(rec, evidence_manifest_ref=dict(MANIFEST_REF)))
        with self.assertRaisesRegex(ValueError, "wrong type"):
            validate_proposal("AttemptResult", dict(rec, evidence_manifest_ref="fixture:manifest"))
