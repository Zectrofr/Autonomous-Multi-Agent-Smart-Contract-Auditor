"""Summarize benchmark annotation overlap for the existing scanner CSV.

Run from the repository root with python -B -m data.annotation_report.
Add --rows for one JSON object per CSV data record, in input order.
csv_record_number is a one-based locator within this CSV snapshot, not a
permanent finding ID. Outcomes are benchmark observations, never training
labels or security verdicts.
The legacy CSV identifies a source by stem. Only unique corpus stems may
be matched, and matches describe the current checkout, not build identity.
"""
import argparse
import csv
import io
import json
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

from data.corpus_inventory import fingerprint, inventory
from triage.features import REENTRANCY_DETECTORS


PACKAGE_VERSION = 1
POLICY_VERSION = 1
LIMITATIONS = [
    "The legacy CSV does not identify the source revision originally scanned. "
    "This manifest binds the report to the currently inspected corpus, not a historical build identity.",
    "CSV record numbers identify positions within this CSV snapshot, not permanent finding IDs.",
    "Benchmark matches are observations requiring independent review, not training labels or security verdicts.",
    "Hashes check package integrity, not authenticity. Input files are read once each; "
    "this is not an atomic filesystem-wide snapshot. Verification does not require or recheck live inputs.",
]
OUTCOMES = {"ambiguous_source", "annotation_unavailable", "location_unavailable",
            "outside_annotated_lines", "line_and_category_match", "line_overlap_only"}


def annotation_snapshot(corpus):
    snapshots = {}

    def read_once(path):
        if path not in snapshots:
            snapshots[path] = path.read_bytes()
        return snapshots[path]

    report = inventory(corpus, read_bytes=read_once)
    index = defaultdict(list)
    for entry in report["records"]:
        path = corpus / entry["path"]
        annotation = None
        if entry["annotation_status"] == "available":
            doc = json.loads(snapshots[path.with_suffix(".labels.json")])
            annotation = (entry["benchmark_category"], set(doc["bug_lines"]))
        index[path.stem].append(annotation)
    return index, report


def annotation_index(corpus):
    return annotation_snapshot(corpus)[0]


def classify(row, index):
    matches = index.get(row["contract"], [])
    if len(matches) > 1:
        return "ambiguous_source"
    if not matches or matches[0] is None:
        return "annotation_unavailable"
    try:
        line = int(row["line"])
    except (TypeError, ValueError):
        return "location_unavailable"
    if line <= 0:
        return "location_unavailable"
    category, lines = matches[0]
    if line not in lines:
        return "outside_annotated_lines"
    if (row["source"] == "slither" and category == "Re-entrancy"
            and row["detector_id"] in REENTRANCY_DETECTORS):
        return "line_and_category_match"
    return "line_overlap_only"


def summarize(rows, index):
    counts = Counter(classify(row, index) for row in rows)
    return {"finding_rows": sum(counts.values()), "annotation_outcomes": dict(sorted(counts.items())),
            "interpretation": "Exact source-line overlap. Category matching covers the five mapped "
                              "Slither reentrancy rules only. Counts are scanner rows, not "
                              "distinct vulnerabilities or reviewed labels."}


def annotated_rows(rows, index):
    """Preserve every scanner record with its snapshot-local locator and outcome."""
    for record_number, row in enumerate(rows, start=1):
        yield {"csv_record_number": record_number,
               "contract": row["contract"], "line": row["line"],
               "source": row["source"], "detector_id": row["detector_id"],
               "annotation_outcome": classify(row, index)}


def json_bytes(value):
    return (json.dumps(value, indent=2) + "\n").encode("utf-8")


def repository_path(root, value):
    root = root.resolve()
    path = Path(value)
    path = (path if path.is_absolute() else root / path).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Package path must resolve within the repository")
    return path


def validate_manifest(manifest):
    """Validate recorded metadata only; no input paths are opened or resolved."""
    def fields(value, required, location):
        if not isinstance(value, dict):
            raise ValueError(f"Manifest {location} must be an object")
        missing = set(required) - value.keys()
        if missing:
            raise ValueError(f"Manifest {location} missing fields: {', '.join(sorted(missing))}")

    def sha256(value, location):
        if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{64}", value) is None:
            raise ValueError(f"Manifest {location} must be a 64-character hexadecimal SHA-256")

    def relative_path(value, location):
        # Export uses canonical POSIX paths. Reject Windows forms on every host,
        # too, including drive-relative paths and alternate data streams.
        if (not isinstance(value, str) or not value or "\\" in value or ":" in value or
                any(ord(char) < 32 for char in value) or
                any(part in ("", ".", "..") for part in value.split("/"))):
            raise ValueError(f"Manifest {location} must be a safe relative POSIX path")
        return PurePosixPath(value)

    fields(manifest, ("package_format_version", "input_csv", "corpus",
                      "classification_policy", "outputs", "limitations"), "root")
    if type(manifest["package_format_version"]) is not int or manifest["package_format_version"] != PACKAGE_VERSION:
        raise ValueError("Unsupported package format version")
    csv_input = manifest["input_csv"]
    fields(csv_input, ("path", "sha256"), "input_csv")
    relative_path(csv_input["path"], "input_csv.path")
    sha256(csv_input["sha256"], "input_csv.sha256")
    corpus = manifest["corpus"]
    fields(corpus, ("path", "files"), "corpus")
    relative_path(corpus["path"], "corpus.path")
    if not isinstance(corpus["files"], list):
        raise ValueError("Manifest corpus.files must be a list")
    sources = set()
    for number, entry in enumerate(corpus["files"]):
        location = f"corpus.files[{number}]"
        fields(entry, ("source_path", "source_sha256", "annotation_path",
                       "annotation_sha256", "annotation_status"), location)
        source = relative_path(entry["source_path"], f"{location}.source_path")
        if source.suffix != ".sol":
            raise ValueError(f"Manifest {location}.source_path must identify a .sol file")
        if source in sources:
            raise ValueError(f"Manifest duplicate source path: {source}")
        sources.add(source)
        sha256(entry["source_sha256"], f"{location}.source_sha256")
        annotation = relative_path(entry["annotation_path"], f"{location}.annotation_path")
        if annotation != source.with_suffix(".labels.json"):
            raise ValueError(f"Manifest {location}.annotation_path must match the source sidecar path")
        status = entry["annotation_status"]
        if status not in ("available", "invalid", "missing"):
            raise ValueError(f"Manifest {location}.annotation_status is unsupported")
        if status == "missing":
            if entry["annotation_sha256"] is not None:
                raise ValueError(f"Manifest {location}: missing annotation requires a null hash")
        else:
            sha256(entry["annotation_sha256"], f"{location}.annotation_sha256")
    policy = manifest["classification_policy"]
    fields(policy, ("version", "slither_reentrancy_detectors"), "classification_policy")
    if type(policy["version"]) is not int or policy["version"] != POLICY_VERSION:
        raise ValueError("Unsupported classification policy version")
    detectors = policy["slither_reentrancy_detectors"]
    if (not isinstance(detectors, list) or any(not isinstance(item, str) for item in detectors) or
            sorted(detectors) != sorted(REENTRANCY_DETECTORS)):
        raise ValueError("Manifest detector list does not match classification policy version")
    fields(manifest["outputs"], ("findings.jsonl", "summary.json"), "outputs")
    for name in ("findings.jsonl", "summary.json"):
        sha256(manifest["outputs"][name], f"outputs.{name}")
    limitations = manifest["limitations"]
    if (not isinstance(limitations, list) or not limitations or
            any(not isinstance(item, str) or not item.strip() for item in limitations)):
        raise ValueError("Manifest limitations must be a nonempty list of nonempty strings")


def verify_package(directory):
    """Check structure, fingerprint formats, output integrity, order and counts.

    Recorded input fingerprints are not compared with source bytes. That check
    requires the original input bytes; this verifier never opens live inputs.
    """
    directory = Path(directory)
    try:
        manifest = json.loads((directory / "manifest.json").read_bytes())
        validate_manifest(manifest)
        payloads = {}
        for name in ("findings.jsonl", "summary.json"):
            payloads[name] = (directory / name).read_bytes()
            if fingerprint(payloads[name]) != manifest["outputs"][name].lower():
                raise ValueError(f"Output hash mismatch: {name}")
        summary = json.loads(payloads["summary.json"])
        counts = Counter()
        for number, line in enumerate(payloads["findings.jsonl"].decode("utf-8").splitlines(), 1):
            row = json.loads(line)
            if type(row["csv_record_number"]) is not int or row["csv_record_number"] != number:
                raise ValueError(f"Invalid CSV record number/order at record {number}")
            for field in ("contract", "line", "source", "detector_id"):
                if row[field] is not None and not isinstance(row[field], str):
                    raise ValueError(f"Invalid {field} at record {number}")
            if row["annotation_outcome"] not in OUTCOMES:
                raise ValueError(f"Unknown annotation outcome at record {number}")
            counts[row["annotation_outcome"]] += 1
        if (type(summary["finding_rows"]) is not int or
                summary["finding_rows"] != sum(counts.values()) or
                not isinstance(summary["annotation_outcomes"], dict) or
                any(type(n) is not int for n in summary["annotation_outcomes"].values()) or
                summary["annotation_outcomes"] != dict(counts)):
            raise ValueError("Summary counts do not reconcile with findings.jsonl")
        return summary
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"Invalid review package: {exc}") from exc


def export_package(root, destination):
    root = Path(root).resolve()
    destination = repository_path(root, destination)
    csv_path = root / "data/findings.csv"
    corpus = root / "auditor/corpus"
    # Keep outputs out of the corpus, even when the destination does not exist.
    for input_path in (csv_path.resolve(), corpus.resolve()):
        if (destination == input_path or destination in input_path.parents or
                destination.is_relative_to(input_path)):
            raise ValueError("Input/output path collision")
    if destination.exists():
        raise ValueError(f"Destination already exists: {destination}")
    raw = csv_path.read_bytes()
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8"), newline="")))
    index, corpus_report = annotation_snapshot(corpus)
    findings = b"".join((json.dumps(row) + "\n").encode("utf-8")
                        for row in annotated_rows(rows, index))
    summary = json_bytes(summarize(rows, index))
    manifest = {
        "package_format_version": PACKAGE_VERSION,
        "input_csv": {"path": "data/findings.csv", "sha256": fingerprint(raw)},
        "corpus": {"path": "auditor/corpus", "files": [
            {"source_path": entry["path"], "source_sha256": entry["raw_sha256"],
             "annotation_path": Path(entry["path"]).with_suffix(".labels.json").as_posix(),
             "annotation_sha256": entry["annotation_sha256"],
             "annotation_status": entry["annotation_status"]}
            for entry in corpus_report["records"]]},
        "classification_policy": {"version": POLICY_VERSION,
                                  "slither_reentrancy_detectors": sorted(REENTRANCY_DETECTORS)},
        "outputs": {"findings.jsonl": fingerprint(findings), "summary.json": fingerprint(summary)},
        "limitations": LIMITATIONS,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{destination.name}-", dir=destination.parent) as tmp:
        staged = Path(tmp) / "package"
        staged.mkdir()
        for name, payload in (("findings.jsonl", findings), ("summary.json", summary),
                              ("manifest.json", json_bytes(manifest))):
            (staged / name).write_bytes(payload)
        verify_package(staged)
        if destination.exists():
            raise ValueError(f"Destination already exists: {destination}")
        staged.rename(destination)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Verify an exported package: python -B -m data.annotation_report --verify DIRECTORY. "
        "Export/verification paths resolve within the repository. " + " ".join(LIMITATIONS)))
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--rows", action="store_true",
                        help="emit JSON Lines with snapshot-local CSV record locators")
    modes.add_argument("--export", metavar="DIRECTORY", help="export a new reproducible review package")
    modes.add_argument("--verify", metavar="DIRECTORY", help=(
        "check package structure, recorded fingerprint formats, output integrity, row order and counts; "
        "comparing input fingerprints with source bytes requires those bytes and is not performed"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        if args.export is not None:
            print(f"Exported {export_package(root, args.export).relative_to(root).as_posix()}")
            return
        if args.verify is not None:
            summary = verify_package(repository_path(root, args.verify))
            print(f"Verified {summary['finding_rows']} scanner records: package structure, manifest metadata, "
                  "recorded fingerprint formats, output integrity, row ordering and count reconciliation. "
                  "Recorded input hashes were not compared with source bytes; those bytes are required "
                  "for that separate check.")
            return
    except (OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")
    with (root / "data/findings.csv").open(encoding="utf-8", newline="") as handle:
        rows = csv.DictReader(handle)
        index = annotation_index(root / "auditor/corpus")
        if args.rows:
            for row in annotated_rows(rows, index):
                print(json.dumps(row))
        else:
            print(json.dumps(summarize(rows, index), indent=2))


if __name__ == "__main__":
    main()
