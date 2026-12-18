"""P2.2: stratified, seeded adjudication sample of ambiguous benchmark label matches.

    python -m data.p2_adjudication [--corpus C] [--results R ...] [--per-cell 15] [--seed 20261218] [--out-dir D]

Reads the same inputs as data/p4_bench_labels.build_labels (annotated SolidiFI / SmartBugs Curated files, the corpus
index, the scan results) and re-applies the same matcher (p4_bench_labels.match_finding, map_annotations), so every
automatic decision in the sheet is the one the label build made. Nothing here writes a label.

Strata (all derived from the matcher's own branches; a unit belongs to exactly one stratum):

  finding units (a Finding with a line span on a scanned, annotated source)
    F_POS_MULTI_ANNOTATION      auto POSITIVE whose line span intersects two or more distinct annotated locations
    F_UNMATCHED_SAME_TYPE       auto BENCHMARK_UNMATCHED; the detector maps to a bug type annotated on the source,
                                but its lines intersect no annotation row of that type (the matcher has no line
                                tolerance: "outside" means no intersection; the distance is recorded)
    F_UNMATCHED_OVERLAP_OTHER   auto BENCHMARK_UNMATCHED; the detector maps to no annotated type, but its lines
                                intersect an annotation row (line match, category mismatch)
  annotation units (one annotated location (type, first, last) on a scanned source; rows repeated by identical
  annotated files are one location)
    A_MULTI_FINDING             two or more auto-POSITIVE Findings hit the same annotated location
    A_NO_MATCH                  the location's bug type has Slither detectors, yet no Finding was matched to it
    A_LINES_DROPPED             annotated lines with no counterpart in the scanned text (difflib line map)
  source units (one annotated source)
    S_NOT_SCANNED               scan status other than scanned (compile_failed, compile_blocked, scan_failed,
                                scan_timeout, compile_timeout, ...): unknown, never a negative

Counted but not sampled (not ambiguous under the matcher): POSITIVE on one annotated location (also when identical
annotated files repeat that location), BENCHMARK_UNMATCHED outside annotated types without line overlap, annotated
locations whose type has no Slither detector (TOD, overflow, ...), repeated annotation rows, Findings without a
line span.

Sample size: per (stratum, benchmark) cell min(n, per_cell), default per_cell 15, seed 20261218. Rationale: if a
reviewer finds 0 disagreements in 15 rows, the exact one-sided 95 % upper bound on that cell's disagreement rate is
1 - 0.05 ** (1 / 15) = 18.1 %; 15 keeps the whole sheet reviewable in one sitting. Cells with fewer units are taken
whole. Draw: units sorted by unit_id, random.Random(f"{seed}|{stratum}|{benchmark}").sample.

Licence: SolidiFI host contracts have an unclear licence (backlog B4-6); SolidiFI rows carry path, sha256 and line
numbers only, never source text. Curated rows carry a short snippet of the scanned text.

Every row is UNREVIEWED. negative_eligible says only whether a reviewer decision on that row could ever place the
unit in the negative universe (docs/negative-universe.md); it is never a negative by itself.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from data import p4_bench_labels as B

REPO = Path(__file__).resolve().parents[1]
SEED = 20261218
PER_CELL = 15
OUT_DIR = REPO / "docs" / "member1"
SHEET = "p2-adjudication-sheet.md"
CSV_NAME = "p2-adjudication-sample.csv"
JSONL_NAME = "p2-adjudication-sample.jsonl"

STRATA = ("F_POS_MULTI_ANNOTATION", "F_UNMATCHED_SAME_TYPE", "F_UNMATCHED_OVERLAP_OTHER",
          "A_MULTI_FINDING", "A_NO_MATCH", "A_LINES_DROPPED", "S_NOT_SCANNED")
# A reviewer decision on these strata can place a (source, category, location) unit in the negative universe.
# Everything else never can (duplicates, misses, unknown builds).
NEGATIVE_ELIGIBLE = {"F_POS_MULTI_ANNOTATION", "F_UNMATCHED_SAME_TYPE"}
TEXT_BENCHMARKS = {"smartbugs-curated"}          # SolidiFI: no source text in committed files
DECISIONS = ("CONFIRM_AUTO", "REJECT_AUTO", "NOT_A_VIOLATION_IN_SCOPE", "VIOLATION_NOT_ANNOTATED", "UNCLEAR")
CSV_FIELDS = ("row", "unit_id", "stratum", "benchmark", "split", "source_id", "raw_path", "raw_sha256",
              "scan_status", "annotations", "findings", "auto_decision", "negative_eligible", "review_status",
              "reviewer_decision", "reviewer_note")


# ------------------------------------------------------------------ core (pure)
def _uid(*parts) -> str:
    return "p2u:" + hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:20]


def _f(finding: Dict) -> Dict:
    loc = finding.get("location") or {}
    return {"finding_id": finding["finding_id"], "rule_id": B.rule_of(finding), "category": finding.get("category"),
            "start_line": loc.get("start_line"), "end_line": loc.get("end_line"), "function": loc.get("function")}


def _a(ann: Dict) -> Dict:
    return {"type": ann["type"], "first": ann["first"], "last": ann["last"], "ref": ann["ref"]}


def _akey(a: Dict) -> tuple:
    """An annotated location on the scanned text: (type, first, last). Two annotated files with the same
    normalised text map to one source, so SolidiFI rows can repeat the same location under two refs; those
    count as one location here (the refs are all kept)."""
    return (a["type"], a["first"], a["last"])


def _dist(s: int, e: int, a: Dict) -> int:
    return 0 if (s <= a["last"] and a["first"] <= e) else min(abs(s - a["last"]), abs(a["first"] - e))


def classify_source(src: Dict) -> Dict:
    """Units and count-only tallies for one (source, benchmark).

    src keys: source_id, benchmark, split, raw_path, raw_sha256, status, findings (Finding records),
    annotations (mapped to scanned lines: type, first, last, ref), dropped (annotation rows with lines that
    did not map: type, first, last, ref, dropped_lines), types (annotated bug types).
    """
    b = src["benchmark"]
    base = {k: src.get(k) for k in ("benchmark", "split", "source_id", "raw_path", "raw_sha256")}
    base["scan_status"] = src["status"]
    units: List[Dict] = []
    tally: Counter = Counter()

    def unit(stratum, key, anns, fnds, auto):
        units.append({**base, "unit_id": _uid(stratum, b, src["source_id"], key), "stratum": stratum,
                      "annotations": anns, "findings": fnds, "auto_decision": auto,
                      "negative_eligible": stratum in NEGATIVE_ELIGIBLE, "review_status": "UNREVIEWED",
                      "reviewer_decision": "", "reviewer_note": ""})

    if src["status"] != "scanned":
        anns = [_a(a) for a in src["annotations"]] + [_a(a) for a in src.get("dropped", [])]
        unit("S_NOT_SCANNED", src["status"], anns, [],
             f"no label: source status {src['status']} (unknown, never a negative)")
        return {"units": units, "tally": tally}

    anns = src["annotations"]
    hits_by_ref: Dict[tuple, List[Dict]] = defaultdict(list)
    for f in src["findings"]:
        m = B.match_finding(f, b, anns, src["types"])
        if m is None:
            tally["count_only:finding_no_line_span"] += 1
            continue
        loc = f["location"]
        s, e = loc["start_line"], loc["end_line"]
        rule = B.rule_of(f)
        if m["label_value"] == "POSITIVE":
            hit = [a for a in anns if rule in B.detectors_for(b, a["type"]) and s <= a["last"] and a["first"] <= e]
            for a in hit:
                if f not in hits_by_ref[_akey(a)]:
                    hits_by_ref[_akey(a)].append(f)
            locs = {_akey(a) for a in hit}
            if len(locs) >= 2:
                unit("F_POS_MULTI_ANNOTATION", f["finding_id"], [_a(a) for a in hit], [_f(f)],
                     f"POSITIVE ({m['property']}; lines intersect {len(locs)} distinct annotated locations)")
            elif len(hit) >= 2:
                tally["count_only:positive_one_location_annotated_by_identical_files"] += 1
            else:
                tally["count_only:positive_single_annotation"] += 1
        elif m["type"]:
            same = [a for a in anns if a["type"] == m["type"]]
            near = sorted(same, key=lambda a: (_dist(s, e, a), a["first"]))[:2]
            d = _dist(s, e, near[0]) if near else None
            unit("F_UNMATCHED_SAME_TYPE", f["finding_id"], [_a(a) for a in near], [_f(f)],
                 f"BENCHMARK_UNMATCHED ({m['property']}; nearest annotated row of that type {d} lines away)"
                 if d is not None else f"BENCHMARK_UNMATCHED ({m['property']}; type annotated, no mapped rows)")
        else:
            over = [a for a in anns if s <= a["last"] and a["first"] <= e]
            if over:
                unit("F_UNMATCHED_OVERLAP_OTHER", f["finding_id"], [_a(a) for a in over], [_f(f)],
                     f"BENCHMARK_UNMATCHED ({m['property']}; lines intersect {len(over)} annotation row(s) "
                     f"of type {', '.join(sorted({a['type'] for a in over}))})")
            else:
                tally["count_only:unmatched_outside_types_no_overlap"] += 1
    seen: Dict[tuple, List[Dict]] = {}
    for a in anns:
        seen.setdefault(_akey(a), []).append(a)
    for key, rows in seen.items():
        a = rows[0]
        if len(rows) > 1:
            tally["count_only:annotation_location_repeated_by_identical_files"] += len(rows) - 1
        fs = hits_by_ref.get(key, [])
        if len(fs) >= 2:
            unit("A_MULTI_FINDING", key, [_a(r) for r in rows], [_f(f) for f in fs],
                 f"POSITIVE x{len(fs)} (each Finding labelled separately)")
        elif not B.detectors_for(b, a["type"]):
            tally["count_only:annotation_no_slither_detector"] += 1
        elif not fs:
            unit("A_NO_MATCH", key, [_a(r) for r in rows], [],
                 "no POSITIVE for this row (no Finding of a mapped detector on its lines)")
    for a in src.get("dropped", []):
        unit("A_LINES_DROPPED", (a["ref"], a["first"], a["last"]), [{**_a(a), "dropped_lines": a["dropped_lines"]}], [],
             f"annotated line(s) {a['dropped_lines']} have no counterpart in the scanned text; not used")
    return {"units": units, "tally": tally}


def classify(sources: Iterable[Dict]) -> Dict:
    units, tally = [], Counter()
    for s in sources:
        r = classify_source(s)
        units += r["units"]
        for k, v in r["tally"].items():
            tally[f"{k}|{s['benchmark']}"] += v
    units.sort(key=lambda u: u["unit_id"])
    return {"units": units, "tally": tally}


def draw(units: List[Dict], per_cell: int = PER_CELL, seed: int = SEED) -> List[Dict]:
    cells: Dict[tuple, List[Dict]] = defaultdict(list)
    for u in units:
        cells[(u["stratum"], u["benchmark"])].append(u)
    out = []
    for (st, b) in sorted(cells, key=lambda c: (STRATA.index(c[0]), c[1])):
        pool = sorted(cells[(st, b)], key=lambda u: u["unit_id"])
        k = min(len(pool), per_cell)
        pick = random.Random(f"{seed}|{st}|{b}").sample(pool, k)
        out += sorted(pick, key=lambda u: u["unit_id"])
    for i, u in enumerate(out, 1):
        u["row"] = i
    return out


def snippet(lines: List[str], u: Dict, ctx: int = 2, span_cap: int = 5, total_cap: int = 30) -> List[str]:
    """Numbered lines around each finding span and annotation row (on the scanned text)."""
    want = set()
    for f in u["findings"]:
        if f["start_line"] is None:
            continue
        for n in range(f["start_line"] - ctx, min(f["end_line"], f["start_line"] + span_cap) + ctx + 1):
            want.add(n)
    for a in u["annotations"]:
        for n in range(a["first"] - ctx, min(a["last"], a["first"] + span_cap) + ctx + 1):
            want.add(n)
    out, prev = [], None
    for n in sorted(x for x in want if 1 <= x <= len(lines))[:total_cap]:
        if prev is not None and n != prev + 1:
            out.append("...")
        out.append(f"{n:>5}: {lines[n - 1].rstrip()[:160]}")
        prev = n
    return out


# ------------------------------------------------------------------ inputs (same joins as p4_bench_labels)
def load_sources(corpus: Path, results: List[Path]) -> Dict:
    from data.p4_corpus import normalise, read_text, sha256_text
    idx = B.read_index(corpus)
    fs = B.family_splits()
    entries = B.solidifi_annotations(corpus) + B.curated_annotations(corpus)
    by_source: Dict[str, List[Dict]] = defaultdict(list)
    for e in entries:
        r = idx.get(sha256_text(normalise(e["text"])))
        if r is not None:
            by_source[r["source_id"]].append(e)
    src = {r["source_id"]: r for r in idx.values()}
    res = B.read_results(results, set(by_source))
    out, texts = [], {}
    for sid in sorted(by_source):
        r = src[sid]
        line = res.get(sid)
        status = line.get("status") if line else "not_scanned"
        scanned = read_text(corpus, r["raw_paths"][0])
        if sha256_text(normalise(scanned)) != r["normalised_sha256"]:
            status = "scanned_text_hash_mismatch"
        texts[sid] = scanned.splitlines()
        for b in sorted({e["benchmark"] for e in by_source[sid]}):
            es = [e for e in by_source[sid] if e["benchmark"] == b]
            anns, dropped = [], []
            for e in es:
                lm = B.line_map(e["text"], scanned)
                for a in e["annotations"]:
                    rng = range(a["first"], a["last"] + 1)
                    mapped = [lm[n] for n in rng if n in lm]
                    miss = [n for n in rng if n not in lm]
                    if mapped:
                        anns.append({**a, "first": min(mapped), "last": max(mapped)})
                    if miss:
                        dropped.append({**a, "dropped_lines": miss})
            out.append({"source_id": sid, "benchmark": b, "split": fs[r["family_id"]], "family_id": r["family_id"],
                        "raw_path": r["raw_paths"][0], "raw_sha256": r["raw_sha256"][0], "status": status,
                        "findings": (line.get("findings") or []) if status == "scanned" else [],
                        "annotations": anns, "dropped": dropped,
                        "types": sorted({t for e in es for t in e["types"] if t})})
    return {"sources": out, "texts": texts}


# ------------------------------------------------------------------ outputs
def _fmt_anns(anns: List[Dict]) -> str:
    return "; ".join(f"{a['type']} L{a['first']}" + (f"-{a['last']}" if a["last"] != a["first"] else "")
                     + (f" (dropped {a['dropped_lines']})" if a.get("dropped_lines") else "") for a in anns)


def _fmt_fnds(fnds: List[Dict]) -> str:
    return "; ".join(f"{f['rule_id']} [{f['category']}] L{f['start_line']}-{f['end_line']}" for f in fnds)


def render(sample: List[Dict], units: List[Dict], tally: Counter, sources: List[Dict], seed: int, per_cell: int,
           command: str) -> Dict[str, str]:
    pop = Counter((u["stratum"], u["benchmark"]) for u in units)
    got = Counter((u["stratum"], u["benchmark"]) for u in sample)
    benches = sorted({s["benchmark"] for s in sources})
    st_counts = Counter((s["benchmark"], s["status"]) for s in sources)
    md = io.StringIO()
    w = md.write
    w("# P2.2 adjudication sheet (UNREVIEWED)\n\n")
    w("Written by `data/p2_adjudication.py`; do not edit the generated parts by hand, fill only the reviewer "
      "columns (here or in the CSV).\n\n")
    w(f"Command: `{command}`\n\n")
    w(f"Seed {seed}; per (stratum, benchmark) cell min(n, {per_cell}). With 0 disagreements in {per_cell} rows "
      f"the exact one-sided 95 % upper bound on a cell's disagreement rate is "
      f"{100 * (1 - 0.05 ** (1 / per_cell)):.1f} %. Strata come from the branches of "
      "`data/p4_bench_labels.match_finding` (see the module docstring of `data/p2_adjudication.py`).\n\n")
    w("Machine-readable copies: `docs/member1/p2-adjudication-sample.csv` (review columns) and "
      "`docs/member1/p2-adjudication-sample.jsonl` (full rows, with snippets).\n\n")
    w("**Status: every row is UNREVIEWED. No reviewer decision is filled. No FPR or precision is computed from "
      "this sheet until it is reviewed** (see `docs/negative-universe.md`).\n\n")
    w("## Annotated sources by scan status\n\n| benchmark | status | annotated sources |\n|---|---|---|\n")
    for (b, s), n in sorted(st_counts.items()):
        w(f"| {b} | {s} | {n:,} |\n")
    w("\n## Strata: population and sample\n\n| stratum | benchmark | units | sampled | negative-eligible |\n"
      "|---|---|---|---|---|\n")
    for st in STRATA:
        for b in benches:
            w(f"| {st} | {b} | {pop[(st, b)]:,} | {got[(st, b)]} | {'yes' if st in NEGATIVE_ELIGIBLE else 'no'} |\n")
    w(f"| **total** | | {sum(pop.values()):,} | {len(sample)} | |\n")
    w("\nCounted, not sampled (unambiguous under the matcher):\n\n| count | benchmark | n |\n|---|---|---|\n")
    for k in sorted(tally):
        name, b = k.split("|")
        w(f"| {name.split(':', 1)[1]} | {b} | {tally[k]:,} |\n")
    w("\n## Reviewer decisions\n\nOne of: " + ", ".join(f"`{d}`" for d in DECISIONS) + ".\n\n"
      "- `CONFIRM_AUTO` / `REJECT_AUTO`: the automatic decision is right / wrong.\n"
      "- `NOT_A_VIOLATION_IN_SCOPE`: the Finding is not a violation of the annotated category at that location. "
      "Allowed only on rows with negative-eligible = yes; it is the only decision that can put a unit in the "
      "negative universe.\n"
      "- `VIOLATION_NOT_ANNOTATED`: a real violation the benchmark does not annotate (never a negative).\n"
      "- `UNCLEAR`: stays unlabeled.\n\n"
      "Rows with negative-eligible = no can never become negatives, whatever the decision.\n\n")
    w("## Rows\n\n| row | stratum | benchmark | split | source | status | annotation(s) | finding(s) | "
      "automatic decision | neg.-eligible | reviewer decision | note |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n")
    for u in sample:
        w(f"| {u['row']} | {u['stratum']} | {u['benchmark']} | {u['split']} | `{u['source_id']}` | {u['scan_status']} "
          f"| {_fmt_anns(u['annotations']) or '-'} | {_fmt_fnds(u['findings']) or '-'} | {u['auto_decision']} | "
          f"{'yes' if u['negative_eligible'] else 'no'} | | |\n")
    w("\n## Evidence per row\n\n")
    for u in sample:
        w(f"### Row {u['row']} `{u['unit_id']}`\n\n")
        w(f"- source: `{u['source_id']}`, path `{u['raw_path']}`, raw sha256 `{u['raw_sha256']}`\n")
        for a in u["annotations"]:
            w(f"- annotation: {a['type']} lines {a['first']}-{a['last']} ({a['ref']})"
              + (f", dropped lines {a['dropped_lines']}" if a.get("dropped_lines") else "") + "\n")
        for f in u["findings"]:
            w(f"- finding: `{f['rule_id']}` {f['category']} lines {f['start_line']}-{f['end_line']} "
              f"in `{f['function']}` (`{f['finding_id']}`)\n")
        w(f"- automatic decision: {u['auto_decision']}\n")
        if u.get("snippet"):
            w("\n```solidity\n" + "\n".join(u["snippet"]) + "\n```\n\n")
        elif u["benchmark"] not in TEXT_BENCHMARKS:
            w("- source text not reproduced (SolidiFI licence unclear, backlog B4-6); open the path above at the "
              "listed lines.\n\n")
        else:
            w("\n")
    cs = io.StringIO()
    cw = csv.DictWriter(cs, fieldnames=CSV_FIELDS, lineterminator="\n")
    cw.writeheader()
    for u in sample:
        cw.writerow({k: (_fmt_anns(u[k]) if k == "annotations" else _fmt_fnds(u[k]) if k == "findings"
                         else u.get(k)) for k in CSV_FIELDS})
    js = "".join(json.dumps({k: u.get(k) for k in ("row",) + tuple(k for k in u if k != "row")}, sort_keys=False)
                 + "\n" for u in sample)
    return {SHEET: md.getvalue(), CSV_NAME: cs.getvalue(), JSONL_NAME: js}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m data.p2_adjudication")
    ap.add_argument("--corpus", type=Path, default=B.CORPUS)
    ap.add_argument("--results", type=Path, nargs="+",
                    default=[B.CORPUS / "scan" / "results.jsonl", B.BENCH_OUT / "results.jsonl"])
    ap.add_argument("--per-cell", type=int, default=PER_CELL)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    a = ap.parse_args(argv)
    loaded = load_sources(a.corpus, a.results)
    c = classify(loaded["sources"])
    sample = draw(c["units"], a.per_cell, a.seed)
    for u in sample:
        if u["benchmark"] in TEXT_BENCHMARKS:
            u["snippet"] = snippet(loaded["texts"][u["source_id"]], u)
    cmd = "python -m data.p2_adjudication" + ("" if a.per_cell == PER_CELL else f" --per-cell {a.per_cell}") + \
          ("" if a.seed == SEED else f" --seed {a.seed}")
    files = render(sample, c["units"], c["tally"], loaded["sources"], a.seed, a.per_cell, cmd)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        with open(a.out_dir / name, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    pop = Counter(f"{u['stratum']}|{u['benchmark']}" for u in c["units"])
    print(json.dumps({"units": len(c["units"]), "sampled": len(sample), "strata": dict(sorted(pop.items())),
                      "count_only": dict(sorted(c["tally"].items()))}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
