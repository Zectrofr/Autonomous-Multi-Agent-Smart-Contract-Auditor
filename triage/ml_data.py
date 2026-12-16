"""Shared data plumbing for the C1 (XGBoost) and C2 (slice GNN) rankers.

Both models read the same inputs, apply the same label policy, use the same frozen
family splits and report the same metrics, so their numbers are comparable.

Label policy (integrity rules):
  * only ReviewedLabel records with review_status APPROVED and label_value POSITIVE (1)
    or NEGATIVE_SCOPE (0) are verified labels;
  * UNLABELED, PENDING or any other status is unknown, never a negative;
  * a finding with conflicting verified labels is excluded and counted;
  * label sources are explicit (P4.3b): by default only verifier labels (label_source.kind EXECUTION_REVIEW or
    PATCH_REVIEW) are read; benchmark labels (BENCHMARK_ADJUDICATION: SolidiFI / SmartBugs Curated annotation
    matches, data/p4_bench_labels.py) only with label_sources including "benchmark". Their BENCHMARK_UNMATCHED
    records (a finding on an annotated benchmark source that matches no annotation) are excluded unless
    benchmark_unmatched is "annotated-types" (only findings whose detector maps to a bug type annotated on that
    source) or "all"; included ones count as 0. NEGATIVE_SCOPE stays verifier-only by construction;
  * the fit uses the train split only (validation for selection); a row whose family is TEST in the split
    manifest can never be in train or validation (checked in assemble), so TEST labels never enter training.

Joins: Finding.source_id -> family_id through an explicit identity map, family_id ->
split through the frozen split manifest. Nothing is joined by filename or contract name.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

from schemas.proposal_validation import validate_proposal

SPLITS = ("train", "validation", "test")
LABEL_VALUE = {"POSITIVE": 1, "NEGATIVE_SCOPE": 0}
LABEL_SOURCE_KINDS = {"verifier": ("EXECUTION_REVIEW", "PATCH_REVIEW"), "benchmark": ("BENCHMARK_ADJUDICATION",)}
DEFAULT_LABEL_SOURCES = ("verifier",)
UNMATCHED_MODES = ("exclude", "annotated-types", "all")
UNMATCHED_OUTSIDE = ":unmatched:outside-annotated-types"
DEFAULT_MIN_LABELS = 50
DEFAULT_KS = (10, 20, 50)
SCORE_SEMANTICS = "RANKING_SCORE"  # uncalibrated; never a probability of triggerability


class InsufficientLabels(ValueError):
    """Raised when there are too few verified labels to train."""


def _open_text(path):
    """Text handle for a .json / .jsonl file, or its gzip form (.gz)."""
    if str(path).endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    return open(path, encoding="utf-8")


def read_json(path):
    with _open_text(path) as handle:
        return json.load(handle)


def read_jsonl(path) -> List[dict]:
    with _open_text(path) as handle:
        return [json.loads(line) for line in handle if line.strip()]


def file_sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_findings(records: Iterable[dict]) -> Dict[str, dict]:
    findings = {}
    for record in records:
        validate_proposal("Finding", record)
        if record["finding_id"] in findings:
            raise ValueError(f"Duplicate Finding {record['finding_id']}")
        findings[record["finding_id"]] = record
    return findings


def load_family_splits(doc: dict) -> Dict[str, str]:
    """family_id -> split from the frozen manifest (data/splits/p4-splits.json)."""
    if doc.get("schema") != "amasca.p4-splits/v1":
        raise ValueError("Unsupported split manifest; expected amasca.p4-splits/v1")
    out: Dict[str, str] = {}
    for split in SPLITS:
        for family in doc["families"].get(split, []):
            if family in out:
                raise ValueError(f"Family {family} appears in two splits")
            out[family] = split
    return out


def load_source_families(doc: dict) -> Dict[str, str]:
    """source_id -> family_id. Accepts {"source_families": {...}} or a scan-set doc (fields/rows)."""
    if "source_families" in doc:
        mapping = dict(doc["source_families"])
    elif "fields" in doc and "rows" in doc:
        fields = doc["fields"]
        sid, fam = fields.index("source_id"), fields.index("family_id")
        mapping = {}
        for row in doc["rows"]:
            if mapping.get(row[sid], row[fam]) != row[fam]:
                raise ValueError(f"Source {row[sid]} maps to two families")
            mapping[row[sid]] = row[fam]
    else:
        raise ValueError("Unsupported source-family map")
    return mapping


def parse_label_sources(value) -> tuple:
    """"verifier,benchmark" or an iterable -> a checked tuple of source names."""
    names = [v.strip() for v in (value.split(",") if isinstance(value, str) else value) if v.strip()]
    unknown = set(names) - set(LABEL_SOURCE_KINDS)
    if unknown or not names:
        raise ValueError(f"Unknown label source(s) {sorted(unknown)}; choose from {sorted(LABEL_SOURCE_KINDS)}")
    return tuple(dict.fromkeys(names))


def _label_value(record: dict, benchmark_unmatched: str):
    """0/1, or None when the record is not used under this policy."""
    value = record["label_value"]
    if value == "BENCHMARK_UNMATCHED":
        if benchmark_unmatched == "all":
            return 0
        if benchmark_unmatched == "annotated-types" and not record["scope"]["property_id"].endswith(UNMATCHED_OUTSIDE):
            return 0
        return None
    return LABEL_VALUE.get(value)


def load_labels(records: Iterable[dict], label_sources: Sequence[str] = DEFAULT_LABEL_SOURCES,
                benchmark_unmatched: str = "exclude"):
    """Return ({finding_id: 0/1}, report). Unknowns are counted, never turned into negatives. Only records from
    `label_sources` are read (default: verifier labels only); BENCHMARK_UNMATCHED per `benchmark_unmatched`."""
    from data.p4_bench_labels import validate_label
    label_sources = parse_label_sources(label_sources)
    if benchmark_unmatched not in UNMATCHED_MODES:
        raise ValueError(f"benchmark_unmatched must be one of {UNMATCHED_MODES}")
    kinds = {k: name for name, ks in LABEL_SOURCE_KINDS.items() for k in ks}
    report = Counter()
    seen: Dict[str, set] = {}
    for record in records:
        validate_label(record)   # validate_proposal, plus BENCHMARK_UNMATCHED for benchmark records
        report["label_records"] += 1
        source = kinds.get(record["label_source"]["kind"])
        if source not in label_sources:
            report[f"source_not_selected:{source}"] += 1
            continue
        value = _label_value(record, benchmark_unmatched) if record["review_status"] == "APPROVED" else None
        if value is None:
            report["not_verified" if record["label_value"] != "BENCHMARK_UNMATCHED" else
                   "benchmark_unmatched_excluded"] += 1
            continue
        report[f"used:{source}:{record['label_value']}"] += 1
        seen.setdefault(record["finding_id"], set()).add(value)
    labels = {}
    for fid, values in seen.items():
        if len(values) > 1:
            report["conflicting_findings_excluded"] += 1
        else:
            labels[fid] = values.pop()
    report["verified_findings"] = len(labels)
    return labels, dict(report)


def assemble(findings: Dict[str, dict], labels: Dict[str, int], source_families: Dict[str, str],
             family_splits: Dict[str, str]):
    """Place every finding in its family's split. Returns ({split: [row]}, report)."""
    data = {split: [] for split in SPLITS}
    report = Counter()
    for fid in sorted(findings):
        family = source_families.get(findings[fid]["source_id"])
        if family is None:
            report["no_family"] += 1
            report["no_family_labeled"] += fid in labels
            continue
        split = family_splits.get(family)
        if split is None:
            report["family_not_in_splits"] += 1
            report["family_not_in_splits_labeled"] += fid in labels
            continue
        data[split].append({"finding_id": fid, "family_id": family, "label": labels.get(fid)})
    report["labels_without_finding"] = sum(fid not in findings for fid in labels)
    check_no_test_leak(data, family_splits)
    return data, dict(report)


def check_no_test_leak(data, family_splits: Dict[str, str]) -> None:
    """No train / validation row may belong to a family that the manifest puts in TEST (or in another split)."""
    for split in ("train", "validation"):
        bad = [r["finding_id"] for r in data.get(split, []) if family_splits.get(r["family_id"]) != split]
        if bad:
            raise ValueError(f"{len(bad)} {split} rows belong to families outside {split} (e.g. {bad[0]})")


def label_counts(data) -> Dict[str, Dict[str, int]]:
    out = {}
    for split, rows in data.items():
        pos = sum(r["label"] == 1 for r in rows)
        neg = sum(r["label"] == 0 for r in rows)
        out[split] = {"findings": len(rows), "positive": pos, "negative": neg,
                      "unknown": len(rows) - pos - neg,
                      "labeled_families": len({r["family_id"] for r in rows if r["label"] is not None})}
    return out


def check_label_sufficiency(data, min_labels: int = DEFAULT_MIN_LABELS) -> Dict[str, Dict[str, int]]:
    counts = label_counts(data)
    total = sum(c["positive"] + c["negative"] for c in counts.values())
    problems = []
    if total < min_labels:
        problems.append(f"at least {min_labels} verified labels are required")
    if counts["train"]["positive"] == 0 or counts["train"]["negative"] == 0:
        problems.append("the train split needs both POSITIVE and NEGATIVE_SCOPE labels")
    if counts["validation"]["positive"] == 0:
        problems.append("the validation split needs at least one POSITIVE label")
    if problems:
        per = "; ".join(f"{s}: {c['positive']} positive / {c['negative']} negative / {c['unknown']} unknown"
                        for s, c in counts.items())
        raise InsufficientLabels(f"Training refused: found {total} verified labels ({per}); "
                                 + "; ".join(problems) + ".")
    return counts


def average_precision(labels: Sequence[int], scores: Sequence[float]) -> Optional[float]:
    """PR-AUC as average precision over the labeled subset; None without both classes."""
    if not labels or len(set(labels)) < 2:
        return None
    order = sorted(range(len(labels)), key=lambda i: -scores[i])
    total_pos, hits, ap = sum(labels), 0, 0.0
    i = 0
    while i < len(order):  # ties share one threshold, as in sklearn
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        group = order[i:j + 1]
        hits_before = hits
        hits += sum(labels[g] for g in group)
        if hits > hits_before:
            ap += (hits - hits_before) / total_pos * hits / (j + 1)
        i = j + 1
    return ap


def ranking_metrics(rows: List[dict], scores: Dict[str, float], ks: Sequence[int] = DEFAULT_KS) -> dict:
    """Metrics over one split's full candidate pool (labeled + unknown).

    precision@k is reported over labeled items in the top k, with the unknown count disclosed,
    plus a lower bound that treats unknowns as not positive (it does not call them negative).
    """
    order = sorted(rows, key=lambda r: (-scores[r["finding_id"]], r["finding_id"]))
    labeled = [r for r in rows if r["label"] is not None]
    total_pos = sum(r["label"] == 1 for r in rows)
    out = {"pool": len(rows), "labeled": len(labeled), "positive": total_pos,
           "label_coverage": len(labeled) / len(rows) if rows else None,
           "pr_auc_labeled": average_precision([r["label"] for r in labeled],
                                               [scores[r["finding_id"]] for r in labeled]),
           "at_k": {}}
    for k in ks:
        top = order[:k]
        pos = sum(r["label"] == 1 for r in top)
        neg = sum(r["label"] == 0 for r in top)
        out["at_k"][str(k)] = {
            "k_effective": len(top), "positive": pos, "negative": neg, "unknown": len(top) - pos - neg,
            "precision_labeled": pos / (pos + neg) if pos + neg else None,
            "precision_lower_bound": pos / len(top) if top else None,
            "recall": pos / total_pos if total_pos else None}
    return out


def baseline_scores(rows: List[dict], meta: Dict[str, dict], policy: str, seed: int) -> Dict[str, float]:
    """Random and scanner-severity orderings on the same pool, for the comparison table."""
    import random
    from triage.features import IMPACT_RANK, CONFIDENCE_RANK
    if policy == "random":
        rng = random.Random(seed)
        return {r["finding_id"]: rng.random() for r in sorted(rows, key=lambda r: r["finding_id"])}
    if policy == "scanner-severity":
        out = {}
        for r in rows:
            m = meta.get(r["finding_id"], {})
            impact = IMPACT_RANK.get(str(m.get("impact", "")).lower(), -1)
            conf = CONFIDENCE_RANK.get(str(m.get("confidence", "")).lower(), -1)
            out[r["finding_id"]] = impact * 10 + conf
        return out
    raise ValueError(f"Unknown baseline policy {policy}")


def mean_std(values: List[Optional[float]]):
    vals = [v for v in values if v is not None]
    if not vals:
        return {"mean": None, "std": None, "n": 0}
    mean = sum(vals) / len(vals)
    std = math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals)) if len(vals) > 1 else 0.0
    return {"mean": mean, "std": std, "n": len(vals)}


def load_inputs(findings_path, labels_path, splits_path, source_families_path, meta_path=None,
                label_sources: Sequence[str] = DEFAULT_LABEL_SOURCES, benchmark_unmatched: str = "exclude",
                label_merge=None, extra=None):
    """Read every input once and return (findings, data, meta, report, input_hashes).

    label_merge: optional callable (labels, findings, source_families, family_splits) -> (labels, report), applied
    to the {finding_id: 0/1} map before the split assembly (P5 verifier-label merge); its report is returned under
    "merge". Splits and the leak check are unchanged.
    extra: optional {"findings_path", "source_families", "meta_path"} (P5 verifier corpus rows): Finding records
    added to the table (a finding_id already in it, or a source mapped to another family, is refused), placed in
    their family's split by the same assembly, so check_no_test_leak covers them."""
    findings = load_findings(read_jsonl(findings_path))
    extra_findings = {}
    if extra is not None:
        extra_findings = load_findings(read_jsonl(extra["findings_path"]))
        clash = set(extra_findings) & set(findings)
        if clash:
            raise ValueError(f"extra finding {sorted(clash)[0]} is already in the findings table")
        findings.update(extra_findings)
    labels, label_report = load_labels(read_jsonl(labels_path), label_sources, benchmark_unmatched)
    label_report["label_sources"] = list(parse_label_sources(label_sources))
    label_report["benchmark_unmatched"] = benchmark_unmatched
    family_splits = load_family_splits(read_json(splits_path))
    source_families = load_source_families(read_json(source_families_path))
    if extra is not None:
        for sid, fam in extra["source_families"].items():
            if source_families.get(sid, fam) != fam:
                raise ValueError(f"Source {sid} maps to two families")
            source_families[sid] = fam
    from triage.features import load_meta
    meta = load_meta(read_jsonl(meta_path)) if meta_path else {}
    if extra is not None and extra.get("meta_path"):
        meta.update(load_meta(read_jsonl(extra["meta_path"])))
    report = {"labels": label_report}
    if label_merge is not None:
        labels, report["merge"] = label_merge(labels, findings, source_families, family_splits)
    data, join_report = assemble(findings, labels, source_families, family_splits)
    report["join"] = join_report
    hashes = {name: file_sha256(p) for name, p in (("findings", findings_path), ("labels", labels_path),
              ("splits", splits_path), ("source_families", source_families_path), ("meta", meta_path),
              ("verifier_findings", (extra or {}).get("findings_path")), ("verifier_meta", (extra or {}).get("meta_path")))
              if p}
    return findings, data, meta, report, hashes, source_families


def add_label_arguments(parser) -> None:
    """--label-sources / --benchmark-unmatched for the training CLIs (defaults: verifier labels only)."""
    parser.add_argument("--label-sources", default=",".join(DEFAULT_LABEL_SOURCES),
                        help="comma list of label sources: verifier (default), benchmark")
    parser.add_argument("--benchmark-unmatched", choices=UNMATCHED_MODES, default="exclude",
                        help="BENCHMARK_UNMATCHED records: exclude (default), annotated-types or all (as 0)")


def fresh_output_dir(root: Path, run_id: str, component: str) -> Path:
    import re
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id):
        raise ValueError("Invalid run ID")
    out = Path(root) / "artifacts" / run_id / component
    if out.exists():
        raise ValueError(f"{out} already exists; use a fresh run ID")
    out.mkdir(parents=True)
    return out
