"""Recorded batch outcomes and label snapshot counts (inputs: batch summaries, run outputs, label manifest)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from scripts.regenerate_tables import sha, table


def case_batch(d: Path) -> str:
    s = json.loads((d / "batch-summary.json").read_text(encoding="utf-8"))
    agg = {}
    for e in s["entries"]:
        agg.setdefault(f"{e['kind']}/{e['side']}", Counter()).update(e.get("export_counts") or {"no export": 1})
    keys = sorted({k for c in agg.values() for k in c})
    rows = [[k] + [agg[k].get(x, 0) for x in keys] for k in sorted(agg)]
    st = s["settings"]
    return "\n".join([f"## Case batch `{s['run_id']}`", "",
                      f"Settings: model {st['model']}, seed {st['seed']}, max tries {st['max_tries']}, {st['time_s']} s, "
                      f"top-k {st['top_k']}; targets {s['targets']['total']}; batch-summary sha256 "
                      f"`{sha(d / 'batch-summary.json')[:16]}`. Cells: attempt records by execution status / verdict "
                      "(every finding of each target, incl. untested ones).", "",
                      table(["kind/side"] + keys, rows), ""])


def generated_batch(d: Path) -> str:
    s = json.loads((d / "generated-batch-summary.json").read_text(encoding="utf-8"))
    failed = Counter(f for e in s["entries"] for f in (e.get("accept") or {}).get("failed") or [])
    outcomes = Counter()
    for e in s["entries"]:
        for seed in sorted(e.get("seeds") or {}):
            sp = d / f"{e['gen_id']}-s{seed}" / "pipeline" / "summary.json"
            if not sp.is_file():
                outcomes[(int(seed), "no summary (unknown)")] += 1
                continue
            rows = [r for r in json.loads(sp.read_text(encoding="utf-8")).get("rows", []) if r.get("decision") == "job"]
            if not rows:
                outcomes[(int(seed), "no job (not tested)")] += 1
            for r in rows:
                o = r.get("outcome") or {}
                outcomes[(int(seed), f"{o.get('verdict')} / {o.get('reason_code')}")] += 1
    keys = sorted({k for _, k in outcomes})
    seeds = sorted({s_ for s_, _ in outcomes})
    acc = Counter((e.get("accept") or {}).get("qualifies") for e in s["entries"])
    return "\n".join([f"## Generated-recipe batch `{s['run_id']}`", "",
                      f"Generated recipes: {len(s['entries'])}; accepted: {acc.get(True, 0)}; not accepted: "
                      f"{acc.get(False, 0)}; seeds {s['seeds']}; summary sha256 "
                      f"`{sha(d / 'generated-batch-summary.json')[:16]}`.", "",
                      table(["acceptance criterion failed", "recipes"], [[k, v] for k, v in sorted(failed.items())]), "",
                      "Job outcome per seed (verdict / reason):", "",
                      table(["outcome"] + [f"seed {x}" for x in seeds], [[k] + [outcomes[(x, k)] for x in seeds] for k in keys]),
                      ""])


def labels(d: Path) -> str:
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    c = m["counts"]
    rows = [[sp] + [c["by_split"][sp].get(v, 0) for v in ("POSITIVE", "NEGATIVE_SCOPE", "UNLABELED")]
            for sp in sorted(c["by_split"])]
    tot = c["by_label_value"]
    return "\n".join([f"## Label snapshot `{m['version']}`", "",
                      f"Records {c['records']}, attempts {c['attempts']}, conflicts {c['conflicts']['total']}; manifest "
                      f"sha256 `{sha(d / 'manifest.json')[:16]}`.", "",
                      table(["split", "POSITIVE", "NEGATIVE_SCOPE", "UNLABELED"],
                            rows + [["total", tot.get("POSITIVE", 0), tot.get("NEGATIVE_SCOPE", 0), tot.get("UNLABELED", 0)]]),
                      ""])


def batches_tables(root: Path, case: str, gen: str, label_version: str) -> str:
    return "\n".join(["# Recorded batches and label snapshot (regenerated from run outputs)", "",
                      case_batch(root / case), generated_batch(root / gen), labels(root / "labels" / label_version)])
