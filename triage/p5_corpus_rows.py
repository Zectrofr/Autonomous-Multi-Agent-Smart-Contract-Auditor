"""P5.1 / P5.2: verifier labels from generated recipes -> labelled corpus rows for the C1 / C2 retrain.

A generated recipe (verification/generate.py) is built for one scanned corpus contract; its verifier label carries the
recipe's own finding id (`gen:<category>:<gen_id>:original`), not a corpus finding id, so the benchmark-table join in
triage.p5_retrain cannot place it. This module resolves each such label to the exact corpus Finding the verifier
tested, and returns that Finding with its scan context so triage.p43_train featurises it with the benchmark code.

Resolution of one APPROVED verifier label (POSITIVE or NEGATIVE_SCOPE; UNLABELED / pending never reach this module)
whose finding_id starts with `gen:` (every step is a sha256 / id join, never a filename or contract name):
  1. decisions.jsonl of the snapshot: the label's attempt ids -> exactly one (recipe path, recipe sha256);
  2. the recipe: the sha-checked copy in the attempt evidence (manifest sha256 from the decision, recipe entry of its
     trusted set), else the recipe path under the recipe roots with the same sha256; it must be a generated, accepted
     (verification.recipe.review_accepted), non-control recipe whose finding_id equals the label's;
  3. source: the label's scope source_id equals sha256:<generation.inferences.source_sha256>, and the corpus scan
     record of generation.corpus.source_id is `scanned` with build_sha256 equal to that sha256 and the same family;
  4. split: generation.corpus.family_id is in the frozen split manifest with the split the recipe records; test-split
     labels are evaluation-only and never become rows (and every returned row passes check_no_test_leak);
  5. the tested finding: among generation.corpus.finding_ids, exactly one scan-record finding whose location is the
     recipe's (inferences.contract, inferences.flagged_function) and whose detector maps to the recipe's category
     (verification.generate.category_for). Zero or several: not joined (the tested finding is not identified);
  6. the raw Slither JSON of that finding exists under the corpus scan dir (and matches raw_slither_sha256 when the
     record has one): the features need its detector record.
Anything that fails is counted with its reason and contributes no row. A corpus finding that is already a row of the
benchmark table gets no extra row: the label joins it through the normal finding_id override.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

GEN_PREFIX = "gen:"
EXAMPLES = 10
VALUE_NAME = {1: "POSITIVE", 0: "NEGATIVE_SCOPE"}

R_NO_DECISIONS = "snapshot has no decisions.jsonl"
R_NO_DECISION_ROWS = "no decision row for the label's attempts"
R_RECIPE_AMBIGUOUS = "the label's attempts name more than one recipe"
R_RECIPE_MISSING = "recipe not found (evidence copy or recipe roots) at the recorded sha256"
R_NOT_GENERATED = "recipe is not a generated recipe"
R_CONTROL = "recipe is a control recipe"
R_NOT_ACCEPTED = "generated recipe not accepted (review_accepted is false)"
R_FINDING_ID = "label finding_id differs from the recipe's finding_id"
R_SOURCE_SHA = "label source sha256 differs from the recipe's source sha256"
R_SCAN_MISSING = "corpus scan record missing or not scanned"
R_BUILD_SHA = "corpus build sha256 differs from the recipe's source sha256"
R_FAMILY = "corpus family / split differs between the recipe and the scan record"
R_NO_FAMILY_SPLIT = "corpus family not in the split manifest"
R_SPLIT_MISMATCH = "recipe split differs from the split manifest"
R_TEST = "test split: evaluation only, never a training row"
R_TESTED_NONE = "tested finding not found among the recipe's corpus finding ids"
R_TESTED_MANY = "several corpus findings on the tested function and category (tested finding not identified)"
R_RAW_MISSING = "raw Slither JSON of the tested finding missing"
R_RAW_SHA = "raw Slither JSON differs from the scan record's raw_slither_sha256"
R_DETECTOR = "detector index outside the raw Slither JSON"
R_CONFLICT = "two generated labels with different values on one corpus finding (excluded)"


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _read_jsonl(path: Path) -> List[dict]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _qualified(location: dict):
    q = (location or {}).get("function") or ""
    if "." not in q:
        return None, None
    contract, rest = q.split(".", 1)
    return contract, rest.split("(")[0]


# ------------------------------------------------------------------ recipe

def _recipe_from_evidence(decision: dict, recipe_sha: str) -> Optional[dict]:
    m = decision.get("manifest") or {}
    mpath = Path(m.get("path") or "")
    if not m.get("path") or not mpath.is_file() or sha256_file(mpath) != m.get("sha256"):
        return None
    doc = json.loads(mpath.read_text(encoding="utf-8"))
    entries = [e for e in ((doc.get("trusted_set") or {}).get("entries") or []) if e.get("role") == "recipe"]
    if len(entries) != 1 or entries[0].get("sha256") != recipe_sha or not entries[0].get("artifact"):
        return None
    copy = mpath.parent / entries[0]["artifact"]
    if not copy.is_file() or sha256_file(copy) != recipe_sha:
        return None
    return json.loads(copy.read_text(encoding="utf-8"))


def _recipe_from_roots(path: str, recipe_sha: str, roots: Sequence[Path]) -> Optional[dict]:
    p = Path(path)
    for cand in ([p] if p.is_absolute() else [Path(r) / p for r in roots]):
        if cand.is_file() and sha256_file(cand) == recipe_sha:
            return json.loads(cand.read_text(encoding="utf-8"))
    return None


def load_recipe_for(decisions: List[dict], roots: Sequence[Path]):
    """(recipe dict, None) or (None, reason) for the decision rows of one label."""
    pairs = {((d.get("recipe") or {}).get("path"), (d.get("recipe") or {}).get("sha256")) for d in decisions}
    pairs.discard((None, None))
    if len(pairs) != 1:
        return None, (R_RECIPE_AMBIGUOUS if pairs else R_RECIPE_MISSING)
    path, sha = next(iter(pairs))
    for d in decisions:
        rec = _recipe_from_evidence(d, sha)
        if rec is not None:
            return rec, None
    rec = _recipe_from_roots(path, sha, roots) if path and sha else None
    return (rec, None) if rec is not None else (None, R_RECIPE_MISSING)


# ------------------------------------------------------------------ corpus scan

def scan_records(results_path: Path, wanted: Iterable[str]) -> Dict[str, dict]:
    """source_id -> scan record for the wanted ids (one pass over results.jsonl; parsed only on a prefix hit)."""
    wanted = set(wanted)
    out: Dict[str, dict] = {}
    if not wanted:
        return out
    with open(results_path, encoding="utf-8") as fh:
        for line in fh:
            i = line.find('"source_id"')
            if i < 0:
                continue
            j = line.find('"', line.index(":", i) + 1)
            sid = line[j + 1: line.find('"', j + 1)]
            if sid in wanted:
                rec = json.loads(line)
                out[rec["source_id"]] = rec
    return out


def line_counts(index_path: Path, wanted: Iterable[str]) -> Dict[str, Optional[int]]:
    """Same rule as triage.p43_train._line_counts (the corpus index line_count)."""
    wanted = set(wanted)
    out: Dict[str, Optional[int]] = {}
    if not wanted or not Path(index_path).is_file():
        return out
    with open(index_path, encoding="utf-8") as fh:
        for line in fh:
            i = line.find('"src-')
            if i < 0 or line[i + 1:i + 21] not in wanted:
                continue
            rec = json.loads(line)
            if rec.get("source_id") in wanted:
                out[rec["source_id"]] = rec.get("line_count")
    return out


def _raw_doc_bytes(path: Path) -> bytes:
    data = path.read_bytes()
    return gzip.decompress(data) if str(path).endswith(".gz") else data


# ------------------------------------------------------------------ resolve

def resolve(records: Sequence[dict], ver: Dict[str, int], snapshot_dir: Path, *, scan_dir: Path, index_path: Path,
            family_splits: Dict[str, str], bench_finding_ids: Iterable[str] = (),
            recipe_roots: Sequence[Path] = ()) -> dict:
    """Resolve the generated verifier labels of `ver` ({finding_id: 1/0}, from p5_retrain.verifier_labels) to corpus
    rows. Returns {"rows", "mapping" (label finding_id -> corpus finding_id), "finding_ids" (row / mapped targets),
    "not_joined" (label finding_id -> reason), "report"}."""
    from triage.ml_data import check_no_test_leak
    from verification.generate import category_for
    from verification.recipe import review_accepted
    bench = set(bench_finding_ids)
    gen = {fid: v for fid, v in ver.items() if fid.startswith(GEN_PREFIX)}
    rep = Counter(labels_considered=len(gen))
    for v in gen.values():
        rep[f"considered:{VALUE_NAME[v]}"] += 1
    not_joined: Dict[str, str] = {}
    out = {"rows": [], "mapping": {}, "finding_ids": [], "not_joined": not_joined}
    if not gen:
        out["report"] = _report(rep, not_joined, [], {})
        return out

    attempts: Dict[str, set] = defaultdict(set)
    scope_src: Dict[str, set] = defaultdict(set)
    for r in records:
        if r.get("finding_id") in gen and r.get("review_status") == "APPROVED":
            attempts[r["finding_id"]].update(r.get("attempt_ids") or [])
            scope_src[r["finding_id"]].add((r.get("scope") or {}).get("source_id"))
    dpath = Path(snapshot_dir) / "decisions.jsonl"
    decisions: Dict[str, dict] = {}
    if dpath.is_file():
        decisions = {d["attempt_ref"]: d for d in _read_jsonl(dpath)}

    stage1 = {}
    for fid in sorted(gen):
        if not dpath.is_file():
            not_joined[fid] = R_NO_DECISIONS
            continue
        ds = [decisions[a] for a in sorted(attempts[fid]) if a in decisions]
        if not ds:
            not_joined[fid] = R_NO_DECISION_ROWS
            continue
        recipe, why = load_recipe_for(ds, recipe_roots)
        if why:
            not_joined[fid] = why
            continue
        g = recipe.get("generation") or {}
        inf, corpus = g.get("inferences") or {}, g.get("corpus") or {}
        if g.get("kind") != "generated":
            not_joined[fid] = R_NOT_GENERATED
        elif (g.get("control") or {}).get("is_control"):
            not_joined[fid] = R_CONTROL
        elif not review_accepted(recipe.get("review"), g):
            not_joined[fid] = R_NOT_ACCEPTED
        elif recipe.get("finding_id") != fid:
            not_joined[fid] = R_FINDING_ID
        elif scope_src[fid] != {"sha256:" + str(inf.get("source_sha256"))}:
            not_joined[fid] = R_SOURCE_SHA
        else:
            fam = corpus.get("family_id")
            split = family_splits.get(fam)
            if split is None:
                not_joined[fid] = R_NO_FAMILY_SPLIT
            elif split != corpus.get("split"):
                not_joined[fid] = R_SPLIT_MISMATCH
            elif split == "test":
                not_joined[fid] = R_TEST
            else:
                stage1[fid] = recipe

    sids = {r["generation"]["corpus"]["source_id"] for r in stage1.values()}
    scans = scan_records(Path(scan_dir) / "results.jsonl", sids)
    lines = line_counts(index_path, sids)
    targets: Dict[str, dict] = {}
    for fid, recipe in sorted(stage1.items()):
        g = recipe["generation"]
        inf, corpus = g["inferences"], g["corpus"]
        rec = scans.get(corpus["source_id"])
        if not rec or rec.get("status") != "scanned":
            not_joined[fid] = R_SCAN_MISSING
            continue
        if rec.get("build_sha256") != inf.get("source_sha256"):
            not_joined[fid] = R_BUILD_SHA
            continue
        if rec.get("family_id") != corpus["family_id"] or rec.get("split") != corpus["split"]:
            not_joined[fid] = R_FAMILY
            continue
        ids = set(corpus.get("finding_ids") or [])
        tested = [f for f in rec.get("findings") or [] if f["finding_id"] in ids
                  and _qualified(f.get("location")) == (inf.get("contract"), inf.get("flagged_function"))
                  and corpus.get("category") in {category_for(s.get("rule_id"), f.get("category"))
                                                 for s in f.get("scanner") or []}]
        if len(tested) != 1:
            not_joined[fid] = R_TESTED_NONE if not tested else R_TESTED_MANY
            continue
        finding = tested[0]
        targets[fid] = {"finding": finding, "rec": rec, "corpus": corpus}

    # two labels on one corpus finding: same value -> one row; different values -> both excluded
    by_target: Dict[str, List[str]] = defaultdict(list)
    for fid, t in targets.items():
        by_target[t["finding"]["finding_id"]].append(fid)
    for cfid, fids in sorted(by_target.items()):
        if len({gen[f] for f in fids}) > 1:
            for f in fids:
                not_joined[f] = R_CONFLICT
                targets.pop(f)

    from triage.gnn.json_slice import detector_index
    seen_rows = set()
    for fid, t in sorted(targets.items()):
        finding, rec, corpus = t["finding"], t["rec"], t["corpus"]
        cfid = finding["finding_id"]
        if cfid in bench:
            out["mapping"][fid] = cfid
            rep["mapped_to_benchmark_row"] += 1
            continue
        raw_rel, idx = detector_index(finding["scanner"][0]["raw_record_ref"])
        raw = Path(scan_dir) / raw_rel
        if not raw.is_file():
            not_joined[fid] = R_RAW_MISSING
            continue
        body = _raw_doc_bytes(raw)
        if rec.get("raw_slither_sha256") and hashlib.sha256(body).hexdigest() != rec["raw_slither_sha256"]:
            not_joined[fid] = R_RAW_SHA
            continue
        dets = ((json.loads(body).get("results") or {}).get("detectors")) or []
        if idx >= len(dets):
            not_joined[fid] = R_DETECTOR
            continue
        out["mapping"][fid] = cfid
        if cfid in seen_rows:
            continue
        seen_rows.add(cfid)
        out["rows"].append({"finding": finding, "family_id": corpus["family_id"], "split": corpus["split"],
                            "label": gen[fid], "label_finding_id": fid, "raw_doc": str(raw),
                            "compiler": rec.get("compiler"), "source_lines": lines.get(finding["source_id"]),
                            "source_findings": len(rec.get("findings") or [])})
    out["finding_ids"] = sorted(set(out["mapping"].values()))
    # defence in depth: every row must sit in a train / validation family of the frozen manifest
    check_no_test_leak({s: [{"finding_id": r["finding"]["finding_id"], "family_id": r["family_id"]}
                            for r in out["rows"] if r["split"] == s] for s in ("train", "validation")},
                       family_splits)
    if any(r["split"] not in ("train", "validation") for r in out["rows"]):
        raise ValueError("a verifier corpus row outside train / validation")
    out["report"] = _report(rep, not_joined, out["rows"], gen)
    return out


def _report(rep: Counter, not_joined: Dict[str, str], rows: List[dict], gen: Dict[str, int]) -> dict:
    reasons = Counter(not_joined.values())
    by_split = {s: {"POSITIVE": 0, "NEGATIVE_SCOPE": 0} for s in ("train", "validation")}
    for r in rows:
        by_split[r["split"]][VALUE_NAME[r["label"]]] += 1
    return {"generated_labels": rep.get("labels_considered", 0),
            "generated_labels_by_value": {v: rep.get(f"considered:{v}", 0) for v in ("POSITIVE", "NEGATIVE_SCOPE")},
            "corpus_rows": len(rows), "corpus_rows_by_split": by_split,
            "mapped_to_benchmark_row": rep.get("mapped_to_benchmark_row", 0),
            "not_joined": len(not_joined), "not_joined_reasons": dict(sorted(reasons.items())),
            "not_joined_examples": {k: not_joined[k] for k in sorted(not_joined)[:EXAMPLES]},
            "rule": "generated label -> decisions -> sha-checked recipe -> corpus scan record (build sha256) -> "
                    "the one finding on the tested function and category; test split never a row"}
