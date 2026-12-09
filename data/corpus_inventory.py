"""Build a deterministic inventory of the local Solidity benchmark checkout."""
import hashlib
import json
from collections import Counter
from pathlib import Path


def fingerprint(raw):
    return hashlib.sha256(raw).hexdigest()


def injection_count(doc, annotated_lines, source_length):
    """Check the benchmark's two representations of the same locations."""
    if "injections" not in doc:
        return None
    spans = doc["injections"]
    if not isinstance(spans, list):
        raise ValueError("invalid injection list")
    expanded = set()
    for span in spans:
        start, length = span["loc"], span["length"]
        if (type(start) is not int or type(length) is not int or
                start < 1 or length < 1 or start + length - 1 > source_length):
            raise ValueError("invalid injection span")
        expanded.update(range(start, start + length))
    if expanded != annotated_lines:
        raise ValueError("injection spans disagree with annotated lines")
    return len(spans)


def inventory(corpus, *, read_bytes=None):
    """Inventory files using an optional snapshot reader shared with consumers."""
    if read_bytes is None:
        read_bytes = Path.read_bytes
    records = []
    if not corpus.is_dir():
        raise ValueError(f"Corpus directory missing: {corpus}")
    for source in sorted(corpus.rglob("*.sol")):
        relative = source.relative_to(corpus).as_posix()
        raw = read_bytes(source)
        # Windows checkouts can have CRLF. Preserve a raw hash for local audit
        # and use normalized newlines only for the duplicate-candidate key.
        row = {"path": relative, "raw_sha256": fingerprint(raw),
               "normalized_sha256": fingerprint(raw.replace(b"\r\n", b"\n")),
               "annotation_status": "missing", "annotation_sha256": None,
               "dataset_origin": None, "annotated_line_count": None,
               "benchmark_category": None, "injection_count": None}
        annotation = source.with_suffix(".labels.json")
        if annotation.is_file():
            payload = read_bytes(annotation)
            row["annotation_sha256"] = fingerprint(payload)
            try:
                doc = json.loads(payload)
                len_lines = len(raw.splitlines())
                lines = doc["bug_lines"]
                origin = doc["origin"]
                if (doc["contract"] != source.stem or not isinstance(origin, str)
                        or not origin.strip() or not isinstance(lines, list)
                        or any(type(n) is not int or not 1 <= n <= len_lines for n in lines)):
                    raise ValueError("invalid source annotation")
                unique_lines = set(lines)
                category = doc.get("bug_type")
                if category is not None and (not isinstance(category, str) or not category.strip()):
                    raise ValueError("invalid benchmark category")
                count = injection_count(doc, unique_lines, len_lines)
                row.update(annotation_status="available", dataset_origin=origin,
                           annotated_line_count=len(unique_lines),
                           benchmark_category=category, injection_count=count)
            except (ValueError, KeyError, TypeError):
                row["annotation_status"] = "invalid"
        records.append(row)
    paths_by_hash = {}
    for row in records:
        paths_by_hash.setdefault(row["normalized_sha256"], []).append(row["path"])

    return {"inventory_version": 2, "source_files": len(records),
            "distinct_normalized_sources": len(paths_by_hash),
            "annotation_counts": dict(Counter(r["annotation_status"] for r in records)),
            "duplicate_groups": [paths for paths in paths_by_hash.values() if len(paths) > 1],
            "records": records}


if __name__ == "__main__":
    corpus = Path(__file__).resolve().parents[1] / "auditor" / "corpus"
    print(json.dumps(inventory(corpus), ensure_ascii=True, indent=2))
