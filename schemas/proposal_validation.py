"""Offline proposal checks only; not a production ingestion interface.

Structural checks implement only the keywords used by these four schemas,
rejecting unrecognized keywords. This is not a general JSON Schema validator.
"""
import json
import math
from datetime import datetime
from pathlib import Path

SCHEMA_DIR = Path(__file__).parent / "proposals" / "0.1.0"
KINDS = {"Finding", "RankedCandidate", "AttemptResult", "ReviewedLabel"}


def _structure(value, spec, path="$"):
    supported = {"$schema", "$id", "type", "properties", "required",
                 "additionalProperties", "enum", "const", "minLength",
                 "minimum", "items", "minItems", "uniqueItems"}
    if set(spec) - supported:
        raise ValueError("Unsupported schema keyword")
    if "const" in spec and value != spec["const"]:
        raise ValueError(f"{path}: wrong version")
    if "enum" in spec and value not in spec["enum"]:
        raise ValueError(f"{path}: invalid enum")
    types = spec.get("type", [])
    types = [types] if isinstance(types, str) else types
    matches = {"object": type(value) is dict, "array": type(value) is list,
               "string": type(value) is str, "null": value is None,
               "integer": type(value) is int, "boolean": type(value) is bool,
               "number": type(value) in (int, float) and math.isfinite(value)}
    if types and not any(matches[t] for t in types):
        raise ValueError(f"{path}: wrong type")
    if isinstance(value, str) and len(value.strip()) < spec.get("minLength", 0):
        raise ValueError(f"{path}: empty string")
    if type(value) in (int, float) and value < spec.get("minimum", -math.inf):
        raise ValueError(f"{path}: below minimum")
    if type(value) is dict:
        if set(spec.get("required", [])) - value.keys():
            raise ValueError(f"{path}: missing fields")
        props = spec.get("properties", {})
        if spec.get("additionalProperties") is False and value.keys() - props.keys():
            raise ValueError(f"{path}: extra fields")
        for key, item in value.items():
            _structure(item, props[key], f"{path}.{key}")
    if type(value) is list:
        if len(value) < spec.get("minItems", 0):
            raise ValueError(f"{path}: too few items")
        if spec.get("uniqueItems") and len({json.dumps(x, sort_keys=True) for x in value}) != len(value):
            raise ValueError(f"{path}: duplicate items")
        for item in value:
            _structure(item, spec["items"], path + "[]")


def validate_proposal(kind, record):
    if kind not in KINDS:
        raise ValueError("Unknown record type")
    schema = json.loads((SCHEMA_DIR / f"{kind}.schema.json").read_text(encoding="utf-8"))
    _structure(record, schema)
    if kind == "Finding":
        start, end = record["location"]["start_line"], record["location"]["end_line"]
        if (start is None) != (end is None) or (start is not None and end < start):
            raise ValueError("Invalid inclusive source span")
    if kind == "RankedCandidate":
        if record["score_semantics"] == "CALIBRATED_PROBABILITY" and not 0 <= record["score"] <= 1:
            raise ValueError("Probability outside [0,1]")
    if kind == "AttemptResult":
        status, verdict, reason = (record[k] for k in ("execution_status", "verdict", "reason_code"))
        reasons = {"NOT_TESTED": "NOT_SCHEDULED", "TIMEOUT": "TIME_BUDGET_EXCEEDED",
                   "BUILD_ERROR": "COMPILATION_FAILED", "INFRA_ERROR": "ENVIRONMENT_FAILURE",
                   "UNSUPPORTED": "UNSUPPORTED_TARGET", "REJECTED": "POLICY_REJECTED"}
        if status != "COMPLETED":
            if verdict is not None or reason != reasons[status]:
                raise ValueError("Non-completed execution cannot confirm or carry a security verdict")
        else:
            allowed = {
                "CONFIRMED": {"PROPERTY_VIOLATION_REPLAYED"},
                "VERIFIED_NEGATIVE_SCOPE": {"SCOPED_NEGATIVE_REVIEWED"},
                "UNCONFIRMED": {"NO_VIOLATION_ESTABLISHED", "EVIDENCE_INCOMPLETE", "EVIDENCE_CONTRADICTION"},
                None: {"EVIDENCE_INCOMPLETE"},
            }
            if reason not in allowed[verdict]:
                raise ValueError("Verdict/reason mismatch")
        if verdict in ("CONFIRMED", "VERIFIED_NEGATIVE_SCOPE") and any(
            record[k] is None for k in ("oracle_id", "environment_id", "evidence_manifest_ref")
        ):
            raise ValueError("Security verdict requires oracle, environment and evidence")
        ref = record["evidence_manifest_ref"]
        if ref is not None:
            # The verifier's reference object: {path, sha256, hash_algorithm, valid, errors}.
            if len(ref["sha256"]) != 64 or set(ref["sha256"]) - set("0123456789abcdef"):
                raise ValueError("Manifest sha256 must be 64 lowercase hex characters")
            if ref["valid"] != (not ref["errors"]):
                raise ValueError("Manifest validity and validation errors disagree")
        if verdict in ("CONFIRMED", "VERIFIED_NEGATIVE_SCOPE") and not (ref or {}).get("valid"):
            raise ValueError("Security verdict requires a valid evidence manifest")
        if status == "NOT_TESTED" and any(record["resources"].values()):
            raise ValueError("Untested record cannot claim execution resources")
    if kind == "ReviewedLabel":
        source = record["label_source"]
        if record["label_value"] != "UNLABELED" and record["review_status"] != "APPROVED":
            raise ValueError("Unreviewed labels must remain unlabeled")
        if record["review_status"] == "APPROVED":
            if not source["reviewer_id"] or not source["reviewed_at"] or not source["evidence_refs"]:
                raise ValueError("Approval requires reviewer, time and evidence")
            try:
                timestamp = datetime.fromisoformat(source["reviewed_at"].replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("Invalid review timestamp") from exc
            if timestamp.utcoffset() is None:
                raise ValueError("Review timestamp requires timezone")
        if source["kind"] == "EXECUTION_REVIEW" and record["label_value"] != "UNLABELED" and not record["attempt_ids"]:
            raise ValueError("Execution label requires attempt references")
        if source["supersedes_label_id"] == record["label_id"]:
            raise ValueError("Label cannot supersede itself")


def validate_fixture_bundle(envelopes):
    """Check examples and exact IDs; never ingest fixtures into measured data."""
    by_kind = {kind: {} for kind in KINDS}
    id_keys = {"Finding": "finding_id", "RankedCandidate": "finding_id",
               "AttemptResult": "attempt_id", "ReviewedLabel": "label_id"}
    for envelope in envelopes:
        if envelope.get("fixture") is not True:
            raise ValueError("Proposal bundle must be explicitly marked fixture")
        kind, record = envelope["record_type"], envelope["record"]
        validate_proposal(kind, record)
        key = record[id_keys[kind]]
        if key in by_kind[kind]:
            raise ValueError("Duplicate record ID")
        by_kind[kind][key] = record
    for kind in ("RankedCandidate", "AttemptResult", "ReviewedLabel"):
        for record in by_kind[kind].values():
            if record["finding_id"] not in by_kind["Finding"]:
                raise ValueError("Unknown finding ID")
    for label in by_kind["ReviewedLabel"].values():
        finding = by_kind["Finding"][label["finding_id"]]
        if any(label["scope"][key] != finding[key] for key in ("source_id", "build_id")):
            raise ValueError("Label scope does not match source/build")
        attempts = []
        for key in label["attempt_ids"]:
            attempt = by_kind["AttemptResult"].get(key)
            if attempt is None or attempt["finding_id"] != label["finding_id"]:
                raise ValueError("Attempt reference does not match finding")
            if attempt["environment_id"] != label["scope"]["environment_id"]:
                raise ValueError("Attempt scope differs from label scope")
            attempts.append(attempt)
        if label["label_source"]["kind"] == "EXECUTION_REVIEW" and label["label_value"] != "UNLABELED":
            needed = {"POSITIVE": "CONFIRMED", "NEGATIVE_SCOPE": "VERIFIED_NEGATIVE_SCOPE"}[label["label_value"]]
            if not any(a["verdict"] == needed for a in attempts):
                raise ValueError("Failed or unresolved attempts cannot supply a training label")
            opposite = "VERIFIED_NEGATIVE_SCOPE" if needed == "CONFIRMED" else "CONFIRMED"
            if any(a["verdict"] == opposite for a in attempts):
                raise ValueError("Conflicting verdicts require adjudication")
