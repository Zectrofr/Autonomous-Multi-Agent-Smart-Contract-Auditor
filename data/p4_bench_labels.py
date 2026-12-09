"""P4.3b: benchmark training labels from SolidiFI and SmartBugs Curated annotations.

    python -m data.p4_bench_labels scanset [--corpus C] [--main-results R] [--out FILE]
    python -m data.p4_bench_labels labels  [--corpus C] [--results R ...] [--out DIR]

Label sources (data/splits/p4-splits.json decides the split, by family):
  * SolidiFI (injected bugs, known type and line range from BugLog_N.csv) is a train / validation label source;
    its families go through the normal 70/15/15 assignment (data/p4_corpus.FORCED_TEST no longer holds it).
    SolidiFI labels that fall in a TEST family stay TEST (evaluation only).
  * SmartBugs Curated (vulnerabilities.json, category and lines) and the verification cases stay TEST only.
  * The verifier stays the only source of NEGATIVE_SCOPE; nothing here writes NEGATIVE_SCOPE.

Matching rule (per Finding of a scanned, annotated source):
  POSITIVE             the Finding's Slither detector (scanner rule_id) is mapped to the annotation's bug type
                       (BENCH_MAP below) and its inclusive line span [start_line, end_line] intersects the
                       annotated inclusive range (SolidiFI: loc .. loc + length - 1; Curated: each listed line).
                       Lines are on the original indexed text (the text the scan read, raw_paths[0]); when the
                       annotated file's text differs from it (same normalised hash, other comments or layout),
                       annotated lines are carried over through equal line blocks (difflib) and dropped otherwise.
  BENCHMARK_UNMATCHED  any other Finding with a line span on an annotated source. scope.property_id says whether
                       the Finding's detector maps to a bug type annotated on that source
                       ("<bench>:unmatched:<type>") or not ("<bench>:unmatched:outside-annotated-types"): a benchmark
                       is only complete for the bug types it annotates, so an unmatched Finding is not a negative.
  (no record)          Findings without a line span, and Findings on unannotated or unscanned sources.

Records are ReviewedLabel-shaped (schema 0.1.0-proposal fields only). BENCHMARK_UNMATCHED is not in the proposal
enum (schemas/proposal_validation.py, Member 2): validate_label() checks those records against the same schema
with that one value admitted; the schema extension is pending joint approval. Extra metadata (benchmark, bug
types, annotation refs, split, family) goes to labels-meta.jsonl, keyed by label_id.

Joins: annotated file -> source by normalised sha256 of its text (never by file or contract name);
source -> family -> split through the corpus index and data/splits/p4-splits.json; Finding -> source by source_id.
"""
from __future__ import annotations

import argparse
import copy
import csv
import datetime as _dt
import difflib
import gzip
import hashlib
import io
import json
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[1]
CORPUS = Path("C:/MajorProject/corpus")
BENCH_OUT = CORPUS / "scan-bench"
BENCH_DATASETS = ("solidifi", "smartbugs-curated")
REVIEWER = "benchmark-annotation-match-v1"
LABEL_VALUES = ("POSITIVE", "BENCHMARK_UNMATCHED")
POLICY = "amasca.p4-bench-labels/v1"

_RE = ("reentrancy-eth", "reentrancy-no-eth", "reentrancy-benign", "reentrancy-events", "reentrancy-unlimited-gas")
_UNCHECKED = ("unchecked-lowlevel", "unchecked-send", "unchecked-transfer")
# benchmark bug type -> (SWC id, Slither detectors). Types with no Slither detector can never be POSITIVE here.
BENCH_MAP: Dict[str, Dict[str, Tuple[str, Tuple[str, ...]]]] = {
    "solidifi": {
        "Re-entrancy": ("SWC-107", _RE),
        "Timestamp-Dependency": ("SWC-116", ("timestamp",)),
        "Unchecked-Send": ("SWC-105", ("arbitrary-send-eth", "arbitrary-send")),   # unprotected ether transfer
        "Unhandled-Exceptions": ("SWC-104", _UNCHECKED),                             # unchecked send / call result
        "tx.origin": ("SWC-115", ("tx-origin",)),
        "TOD": ("SWC-114", ()),
        "Overflow-Underflow": ("SWC-101", ()),
    },
    "smartbugs-curated": {
        "reentrancy": ("SWC-107", _RE),
        "access_control": ("SWC-105/106/112/115", ("tx-origin", "suicidal", "arbitrary-send-eth", "arbitrary-send",
                                                   "controlled-delegatecall", "unprotected-upgrade")),
        "unchecked_low_level_calls": ("SWC-104", _UNCHECKED),
        "bad_randomness": ("SWC-120", ("weak-prng",)),
        "time_manipulation": ("SWC-116", ("timestamp",)),
        "denial_of_service": ("SWC-113/128", ("calls-loop", "msg-value-loop")),
        "arithmetic": ("SWC-101", ()),
        "front_running": ("SWC-114", ()),
        "short_addresses": ("SWC-130", ()),
        "other": ("-", ()),
    },
}


# ------------------------------------------------------------------ helpers
def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", "replace")      # as data/p4_scan._read and data/p4_corpus._zip_sources


def read_index(corpus: Path, datasets: Iterable[str] = BENCH_DATASETS) -> Dict[str, Dict]:
    """normalised_sha256 -> index record, for records holding any of `datasets`."""
    want = set(datasets)
    out = {}
    with open(corpus / "index.jsonl", encoding="utf-8") as fh:
        for line in fh:
            if not any(f'"{d}"' in line for d in want):
                continue
            r = json.loads(line)
            if want & set(r["datasets"]):
                out[r["normalised_sha256"]] = r
    return out


def family_splits(path: Path = REPO / "data" / "splits" / "p4-splits.json") -> Dict[str, str]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return {f: s for s, fams in doc["families"].items() for f in fams}


_SID = re.compile(r'"source_id":\s*"([^"]+)"')


def read_results(paths: Iterable[Path], want: Optional[set] = None) -> Dict[str, Dict]:
    """source_id -> result line (read-only; a torn last line is ignored; later files win)."""
    out: Dict[str, Dict] = {}
    for p in paths:
        if not Path(p).is_file():
            continue
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                if want is not None:
                    m = _SID.search(line[:60])
                    if not m or m.group(1) not in want:
                        continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if want is None or r.get("source_id") in want:
                    out[r["source_id"]] = r
    return out


# ------------------------------------------------------------------ annotations
def parse_buglog(text: str) -> List[Tuple[int, int]]:
    """SolidiFI BugLog rows -> inclusive (first, last) line ranges; malformed rows skipped."""
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        loc, length = (row.get("loc") or "").strip(), (row.get("length") or "").strip()
        if not loc.isdigit():
            continue
        n = int(length) if length.isdigit() and int(length) > 0 else 1
        out.append((int(loc), int(loc) + n - 1))
    return out


def solidifi_annotations(corpus: Path) -> List[Dict]:
    """One entry per buggy_contracts/<type>/buggy_N.sol with its BugLog_N.csv (same directory, same N)."""
    out = []
    for zpath in sorted((corpus / "raw" / "solidifi").glob("*.zip")):
        rev = zpath.stem
        with zipfile.ZipFile(zpath) as zf:
            names = set(zf.namelist())
            for name in sorted(names):
                m = re.search(r"/buggy_contracts/([^/]+)/buggy_(\d+)\.sol$", name)
                if not m:
                    continue
                log = name.rsplit("/", 1)[0] + f"/BugLog_{m.group(2)}.csv"
                if log not in names:
                    continue
                btype = m.group(1)
                ranges = parse_buglog(_decode(zf.read(log)))
                out.append({"benchmark": "solidifi", "revision": rev, "text": _decode(zf.read(name)),
                            "annotations": [{"type": btype, "first": a, "last": b,
                                             "ref": f"solidifi@{rev}:{log.split('/', 1)[1]}#row={i + 1}"}
                                            for i, (a, b) in enumerate(ranges)],
                            "types": [btype]})
    return out


def curated_annotations(corpus: Path) -> List[Dict]:
    """One entry per vulnerabilities.json item; the annotated file is read from the same archive."""
    out = []
    for zpath in sorted((corpus / "raw" / "smartbugs-curated").glob("*.zip")):
        rev = zpath.stem
        with zipfile.ZipFile(zpath) as zf:
            vj = [n for n in zf.namelist() if n.endswith("/vulnerabilities.json")]
            if not vj:
                continue
            root = vj[0].rsplit("/", 1)[0]
            for k, item in enumerate(json.loads(zf.read(vj[0]))):
                member = f"{root}/{item['path']}"
                try:
                    text = _decode(zf.read(member))
                except KeyError:
                    continue
                anns = [{"type": v.get("category"), "first": int(n), "last": int(n),
                         "ref": f"smartbugs-curated@{rev}:vulnerabilities.json#/{k}/vulnerabilities/{j}"}
                        for j, v in enumerate(item.get("vulnerabilities") or []) for n in (v.get("lines") or [])]
                out.append({"benchmark": "smartbugs-curated", "revision": rev, "text": text, "annotations": anns,
                            "types": sorted({v.get("category") for v in item.get("vulnerabilities") or []})})
    return out


def line_map(annotated: str, scanned: str) -> Dict[int, int]:
    """Annotated line -> scanned line through equal line blocks (identity when the texts are equal)."""
    a, b = annotated.splitlines(), scanned.splitlines()
    if a == b:
        return {i: i for i in range(1, len(a) + 1)}
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = {}
    for i, j, n in sm.get_matching_blocks():
        for k in range(n):
            out[i + k + 1] = j + k + 1
    return out


def map_annotations(entry: Dict, scanned: str) -> Tuple[List[Dict], int]:
    """Annotations with ranges on the scanned text; returns (annotations, lines dropped)."""
    lm = line_map(entry["text"], scanned)
    out, dropped = [], 0
    for a in entry["annotations"]:
        lines = [lm[n] for n in range(a["first"], a["last"] + 1) if n in lm]
        dropped += (a["last"] - a["first"] + 1) - len(lines)
        if lines:
            out.append({**a, "first": min(lines), "last": max(lines)})
    return out, dropped


# ------------------------------------------------------------------ matching
def detectors_for(benchmark: str, btype: str) -> Tuple[str, ...]:
    return BENCH_MAP.get(benchmark, {}).get(btype, ("", ()))[1]


def rule_of(finding: Dict) -> str:
    sc = finding.get("scanner") or []
    return str(sc[0].get("rule_id")) if sc else ""


def match_finding(finding: Dict, benchmark: str, annotations: List[Dict], types: Iterable[str]) -> Optional[Dict]:
    """None when the finding has no line span; else {"label_value", "type", "refs", "property"}."""
    loc = finding.get("location") or {}
    s, e = loc.get("start_line"), loc.get("end_line")
    if s is None or e is None:
        return None
    rule = rule_of(finding)
    hits = [a for a in annotations
            if rule in detectors_for(benchmark, a["type"]) and s <= a["last"] and a["first"] <= e]
    if hits:
        t = sorted({a["type"] for a in hits})[0]
        return {"label_value": "POSITIVE", "type": t, "refs": sorted({a["ref"] for a in hits}),
                "property": f"{benchmark}:{t}"}
    in_types = sorted(t for t in types if rule in detectors_for(benchmark, t))
    prop = f"{benchmark}:unmatched:{in_types[0]}" if in_types else f"{benchmark}:unmatched:outside-annotated-types"
    return {"label_value": "BENCHMARK_UNMATCHED", "type": in_types[0] if in_types else None,
            "refs": sorted({a["ref"] for a in annotations}) or [f"{benchmark}:no-annotated-lines"],
            "property": prop}


def label_id(finding_id: str, benchmark: str, revision: str) -> str:
    body = json.dumps({"policy": POLICY, "finding_id": finding_id, "benchmark": benchmark, "revision": revision},
                      sort_keys=True, separators=(",", ":"))
    return "sha256:label:v1:" + hashlib.sha256(body.encode()).hexdigest()


def make_label(finding: Dict, m: Dict, benchmark: str, revision: str, reviewed_at: str) -> Dict:
    sc = (finding.get("scanner") or [{}])[0]
    return {"schema_version": "0.1.0-proposal",
            "label_id": label_id(finding["finding_id"], benchmark, revision),
            "finding_id": finding["finding_id"],
            "attempt_ids": [],
            "label_value": m["label_value"],
            "label_source": {"kind": "BENCHMARK_ADJUDICATION", "evidence_refs": m["refs"], "reviewer_id": REVIEWER,
                             "reviewed_at": reviewed_at, "supersedes_label_id": None},
            "scope": {"property_id": m["property"],
                      "environment_id": f"static:{sc.get('name', 'slither')}-{sc.get('version', 'unknown')}",
                      "source_id": finding["source_id"], "build_id": finding["build_id"],
                      "attacker_model_ref": f"benchmark-annotation:{benchmark}@{revision}"},
            "review_status": "APPROVED"}


def validate_label(record: Dict) -> None:
    """validate_proposal for ReviewedLabel, with BENCHMARK_UNMATCHED admitted for BENCHMARK_ADJUDICATION
    records only (pending schema extension); everything else is checked by the proposal validator unchanged."""
    from schemas.proposal_validation import validate_proposal
    if record.get("label_value") == "BENCHMARK_UNMATCHED":
        if (record.get("label_source") or {}).get("kind") != "BENCHMARK_ADJUDICATION":
            raise ValueError("BENCHMARK_UNMATCHED requires label_source.kind BENCHMARK_ADJUDICATION")
        probe = copy.deepcopy(record)
        probe["label_value"] = "UNLABELED"       # same structure and review checks, one enum value swapped
        validate_proposal("ReviewedLabel", probe)
        if record.get("review_status") != "APPROVED":
            raise ValueError("BENCHMARK_UNMATCHED must be APPROVED")
        return
    validate_proposal("ReviewedLabel", record)


# ------------------------------------------------------------------ steps
def build_scanset(corpus: Path, main_results: Path, out: Path,
                  splits_path: Path = REPO / "data" / "splits" / "p4-splits.json") -> Dict:
    """Scan-set file (same fields as data/splits/p4-scan-set.json.gz) of every SolidiFI / Curated source that is
    not already in the main scan's results.jsonl (read-only)."""
    idx = read_index(corpus)
    fs = family_splits(splits_path)
    recs = sorted(idx.values(), key=lambda r: r["source_id"])
    done = set(read_results([main_results], {r["source_id"] for r in recs}))
    rows = [[r["source_id"], r["normalised_sha256"], r["raw_sha256"][0], r["family_id"], fs[r["family_id"]]]
            for r in recs if r["source_id"] not in done]
    doc = {"schema": "amasca.p4-scan-set/v1", "purpose": "P4.3b benchmark sources (solidifi, smartbugs-curated) "
           "not yet in the main scan results", "count": len(rows),
           "counts": {"split": dict(Counter(r[4] for r in rows)), "already_in_main_scan": len(done),
                      "benchmark_sources": len(recs)},
           "fields": ["source_id", "normalised_sha256", "raw_sha256", "family_id", "split"], "rows": rows}
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return {k: doc[k] for k in ("count", "counts")}


def build_labels(corpus: Path, results: List[Path], out: Path, reviewed_at: Optional[str] = None,
                 splits_path: Path = REPO / "data" / "splits" / "p4-splits.json") -> Dict:
    from data.p4_corpus import normalise, read_text, sha256_text
    reviewed_at = reviewed_at or _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()
    idx = read_index(corpus)
    fs = family_splits(splits_path)
    entries = solidifi_annotations(corpus) + curated_annotations(corpus)
    by_source: Dict[str, List[Dict]] = defaultdict(list)
    report: Counter = Counter()
    for e in entries:
        r = idx.get(sha256_text(normalise(e["text"])))
        if r is None:
            report[f"{e['benchmark']}:annotated_file_not_in_index"] += 1
            continue
        by_source[r["source_id"]].append(e)
    src = {r["source_id"]: r for r in idx.values()}
    res = read_results(results, set(by_source))
    out.mkdir(parents=True, exist_ok=True)
    labels, metas, findings, fam_map = [], [], [], {}
    counts: Dict[str, Counter] = defaultdict(Counter)
    for sid in sorted(by_source):
        r = src[sid]
        split = fs[r["family_id"]]
        for e in by_source[sid]:
            report[f"{e['benchmark']}:annotated_files"] += 1
        bench_of = sorted({e["benchmark"] for e in by_source[sid]})
        line = res.get(sid)
        status = line.get("status") if line else "not_scanned"
        for b in bench_of:
            counts[f"{b}|{split}"][f"sources_{status}"] += 1
        if status != "scanned":
            continue
        scanned = read_text(corpus, r["raw_paths"][0])
        if sha256_text(normalise(scanned)) != r["normalised_sha256"]:
            report["scanned_text_hash_mismatch"] += 1
            continue
        fam_map[sid] = r["family_id"]
        for b in bench_of:
            es = [e for e in by_source[sid] if e["benchmark"] == b]
            anns, dropped = [], 0
            for e in es:
                a, d = map_annotations(e, scanned)
                anns += a
                dropped += d
            report[f"{b}:annotated_lines_dropped_by_line_map"] += dropped
            report[f"{b}:texts_differ_from_scanned"] += sum(e["text"] != scanned for e in es)
            types = sorted({t for e in es for t in e["types"] if t})
            rev = es[0]["revision"]
            for f in line.get("findings") or []:
                m = match_finding(f, b, anns, types)
                key = f"{b}|{split}"
                counts[key]["findings"] += 1
                if m is None:
                    counts[key]["no_line_span"] += 1
                    continue
                lab = make_label(f, m, b, rev, reviewed_at)
                validate_label(lab)
                labels.append(lab)
                counts[key][m["label_value"]] += 1
                if m["label_value"] == "BENCHMARK_UNMATCHED":
                    counts[key]["BENCHMARK_UNMATCHED_in_annotated_type" if m["type"] else
                                "BENCHMARK_UNMATCHED_outside_annotated_types"] += 1
                metas.append({"label_id": lab["label_id"], "finding_id": f["finding_id"], "source_id": sid,
                              "family_id": r["family_id"], "split": split, "benchmark": b, "revision": rev,
                              "bug_type": m["type"], "rule_id": rule_of(f), "annotated_types": types,
                              "finding_lines": [f["location"]["start_line"], f["location"]["end_line"]]})
            findings += line.get("findings") or []
    seen, uniq = set(), []
    for f in findings:
        if f["finding_id"] not in seen:
            seen.add(f["finding_id"])
            uniq.append(f)
    for name, rows in (("labels.jsonl", labels), ("labels-meta.jsonl", metas), ("findings.jsonl", uniq)):
        with open(out / name, "w", encoding="utf-8") as fh:
            for x in rows:
                fh.write(json.dumps(x, sort_keys=True) + "\n")
    (out / "source-families.json").write_text(json.dumps({"source_families": fam_map}, indent=0, sort_keys=True),
                                              encoding="utf-8")
    summary = {"policy": POLICY, "reviewed_at": reviewed_at, "results": [str(p) for p in results],
               "counts": {k: dict(v) for k, v in sorted(counts.items())}, "report": dict(sorted(report.items())),
               "labels": len(labels), "findings": len(uniq)}
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m data.p4_bench_labels")
    ap.add_argument("step", choices=("scanset", "labels"))
    ap.add_argument("--corpus", type=Path, default=CORPUS)
    ap.add_argument("--main-results", type=Path, default=CORPUS / "scan" / "results.jsonl")
    ap.add_argument("--results", type=Path, nargs="+",
                    default=[CORPUS / "scan" / "results.jsonl", BENCH_OUT / "results.jsonl"])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--reviewed-at")
    a = ap.parse_args(argv)
    if a.step == "scanset":
        res = build_scanset(a.corpus, a.main_results, a.out or BENCH_OUT / "bench-scan-set.json.gz")
    else:
        res = build_labels(a.corpus, a.results, a.out or BENCH_OUT / "labels", a.reviewed_at)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
