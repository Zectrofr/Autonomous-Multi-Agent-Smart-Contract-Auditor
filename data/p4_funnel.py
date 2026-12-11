"""P4.2a funnel: inventory -> scan set -> compiled -> scanned -> findings.

Counts per split and per solc major from the corpus index, the scan set and the
P4.2 scan ``results.jsonl``. The split and solc major of a source come from the
corpus index (joined by source_id); the ``split`` field in results.jsonl is the
pre-P4.1d split and is not used. Every status other than ``scanned`` is an
unknown, never a negative.

    python -m data.p4_funnel --corpus C:/MajorProject/corpus --out <dir>
"""
from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, Tuple

# A compile succeeded for these statuses: the scanner ran (or was started) on a build.
COMPILED = {"scanned", "scan_failed", "scan_timeout"}
STAGES = ("inventory", "scan_set", "compiled", "scanned", "sources_with_findings", "findings")


def _major(row: Dict) -> str:
    return row.get("solc_major") or "unknown"


def funnel(index_rows: Iterable[Dict], scan_ids: Iterable[str], results: Iterable[Dict]) -> Dict:
    """Return {"total": stages, "split": {split: stages}, "solc_major": {major: stages}, "statuses": ...}."""
    meta: Dict[str, Tuple[str, str]] = {}
    by = {"split": defaultdict(Counter), "solc_major": defaultdict(Counter)}
    total = Counter()

    def add(sid_meta: Tuple[str, str], stage: str, n: int = 1) -> None:
        split, major = sid_meta
        total[stage] += n
        by["split"][split][stage] += n
        by["solc_major"][major][stage] += n

    for row in index_rows:
        m = (row.get("split") or "unknown", _major(row))
        meta[row["source_id"]] = m
        add(m, "inventory")
    scan = set()
    for sid in scan_ids:
        if sid in scan:
            raise ValueError("duplicate scan-set id %s" % sid)
        if sid not in meta:
            raise ValueError("scan-set id %s not in the index" % sid)
        scan.add(sid)
        add(meta[sid], "scan_set")
    statuses = Counter()
    seen = set()
    for r in results:
        sid = r["source_id"]
        if sid in seen:
            raise ValueError("duplicate result for %s" % sid)
        if sid not in scan:
            raise ValueError("result %s not in the scan set" % sid)
        seen.add(sid)
        status = r["status"]
        statuses[status] += 1
        m = meta[sid]
        if status in COMPILED:
            add(m, "compiled")
        if status == "scanned":
            add(m, "scanned")
            n = int(r.get("findings_count") or 0)
            if n:
                add(m, "sources_with_findings")
            add(m, "findings", n)
    out = {"total": {s: total[s] for s in STAGES}, "statuses": dict(sorted(statuses.items())),
           "results": len(seen), "scan_set_without_result": len(scan - seen)}
    for key, groups in by.items():
        out[key] = {g: {s: c[s] for s in STAGES} for g, c in sorted(groups.items())}
    return out


def _pct(a: int, b: int) -> str:
    return "n/a" if not b else "%.1f %%" % (100.0 * a / b)


def to_markdown(f: Dict) -> str:
    head = ("| {g} | inventory | scan set | compiled | scanned | sources with findings | findings | "
            "compiled / scan set | scanned / scan set | findings / scanned |")
    lines = []
    for key, title in (("split", "split"), ("solc_major", "solc major")):
        lines += [head.format(g=title), "|" + "---|" * 10]
        rows = list(f[key].items()) + [("**total**", f["total"])]
        for g, c in rows:
            if key == "solc_major" and not c["scan_set"] and g != "**total**":
                continue
            lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                g, *("{:,}".format(c[s]) for s in STAGES), _pct(c["compiled"], c["scan_set"]),
                _pct(c["scanned"], c["scan_set"]),
                "n/a" if not c["scanned"] else "%.1f" % (c["findings"] / c["scanned"])))
        lines.append("")
    return "\n".join(lines)


def _jsonl(path: Path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus", type=Path, required=True)
    p.add_argument("--scan-set", type=Path, default=Path("data/splits/p4-scan-set.json.gz"))
    p.add_argument("--results", type=Path, help="default <corpus>/scan/results.jsonl")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    with gzip.open(a.scan_set, "rt", encoding="utf-8") as fh:
        sset = json.load(fh)
    i = sset["fields"].index("source_id")
    res = a.results or a.corpus / "scan" / "results.jsonl"
    # Only the fields needed are kept from results (rows carry full Finding lists).
    slim = ({"source_id": r["source_id"], "status": r["status"], "findings_count": r.get("findings_count")}
            for r in _jsonl(res))
    f = funnel(_jsonl(a.corpus / "index.jsonl"), (row[i] for row in sset["rows"]), slim)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "funnel.json").write_text(json.dumps(f, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (a.out / "funnel.md").write_text(to_markdown(f), encoding="utf-8", newline="\n")
    print(json.dumps({"total": f["total"], "statuses": f["statuses"],
                      "scan_set_without_result": f["scan_set_without_result"]}))


if __name__ == "__main__":
    main()
