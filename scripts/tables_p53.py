"""P5.3 tables (single attempt vs bounded revision) from records/attempts.jsonl; deterministic output."""

from __future__ import annotations

import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

from scripts.regenerate_tables import read_jsonl, sha, table, wilson


def _binom_two_sided(b: int, c: int) -> str:
    n = b + c
    if n == 0:
        return "n/a (no discordant pairs)"
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return f"{min(1.0, 2 * p):.3f}"


def p53_tables(rec: Path) -> str:
    meta = json.loads((rec / "meta.json").read_text(encoding="utf-8"))
    rows = read_jsonl(rec / "attempts.jsonl")
    arms = sorted(meta["arms"], key=lambda a: meta["arms"][a])
    seeds = meta["seeds"]
    out = ["# P5.3 results: bounded single attempt vs bounded revision (regenerated from raw records)", "",
           f"Freeze record sha256 `{meta['freeze_sha256']}`; runner `{meta['runner']}`; arms "
           + ", ".join(f"{a} (max tries {meta['arms'][a]})" for a in arms) + f"; seeds {seeds}. Same tasks (faulty "
           "frozen targets, recipe-declared finding), same per-task cap (180 s, 24,000 tokens). "
           f"Records `attempts.jsonl` sha256 `{sha(rec / 'attempts.jsonl')[:16]}`.", "",
           "Success = CONFIRMED (independent oracle + two fresh replays). Unknown (crash, timeout, missing output) is "
           "its own column and is never a failure of either arm.", ""]
    t = []
    for a in arms:
        rs = [r for r in rows if r["arm"] == a]
        c = Counter(r["class"] for r in rs)
        known = [r for r in rs if r["class"] != "exec_unknown"]
        t.append([a, meta["arms"][a], len(rs), c["confirmed"], wilson(c["confirmed"], len(known)),
                  c["generation_failure"], c["verifier_failure"], c["exec_unknown"],
                  sum(r["tries"] or 0 for r in rs), sum(r["rejected_tries"] or 0 for r in rs),
                  sum(r["tokens"] or 0 for r in rs), f"{sum(r['wall_time_ms'] or 0 for r in rs) / 1000:.0f}"])
    out += ["## T1. Outcomes per arm (task x seed)", "",
            table(["arm", "max tries", "runs", "confirmed", "success rate over known [95 % Wilson]",
                   "generation failure", "verifier failure", "unknown", "tries used", "rejected tries",
                   "tokens", "wall s"], t), ""]
    t = []
    for s in seeds:
        row = [s]
        for a in arms:
            rs = [r for r in rows if r["arm"] == a and r["seed"] == s]
            row.append(f"{sum(1 for r in rs if r['class'] == 'confirmed')}/{len(rs)}")
        t.append(row)
    out += ["## T2. Confirmed per seed", "", table(["seed"] + arms, t), ""]
    if len(arms) == 2:
        a1, a2 = arms
        by = {(r["arm"], r["target"], r["seed"]): r for r in rows}
        pairs = sorted({(r["target"], r["seed"]) for r in rows})
        cnt, unknown, per_target = Counter(), 0, defaultdict(list)
        for tg, s in pairs:
            x, y = by.get((a1, tg, s)), by.get((a2, tg, s))
            if not x or not y or "exec_unknown" in (x["class"], y["class"]):
                unknown += 1
                continue
            k = (x["class"] == "confirmed", y["class"] == "confirmed")
            cnt[k] += 1
            per_target[tg].append(int(k[1]) - int(k[0]))
        n = sum(cnt.values())
        diff = (cnt[(False, True)] - cnt[(True, False)]) / n if n else 0.0
        rng = random.Random(20261218)
        tg = sorted(per_target)
        boots = []
        for _ in range(2000):
            sample = [rng.choice(tg) for _ in tg] if tg else []
            vals = [v for t_ in sample for v in per_target[t_]]
            boots.append(sum(vals) / len(vals) if vals else 0.0)
        boots.sort()
        ci = f"[{boots[49]:.2f}, {boots[1949]:.2f}]" if tg else "n/a"
        out += ["## T3. Paired comparison (same task, same seed)", "",
                table(["pairs (both known)", f"both confirmed", f"{a1} only", f"{a2} only", "neither",
                       "pairs with an unknown", f"{a2} minus {a1} success rate", "95 % interval (task bootstrap, 2,000)",
                       "exact McNemar p (two-sided)"],
                      [[n, cnt[(True, True)], cnt[(True, False)], cnt[(False, True)], cnt[(False, False)], unknown,
                        f"{diff:+.2f}", ci, _binom_two_sided(cnt[(True, False)], cnt[(False, True)])]]), ""]
    t = []
    for tg in sorted({r["target"] for r in rows}):
        row = [tg]
        for a in arms:
            rs = [r for r in rows if r["arm"] == a and r["target"] == tg]
            row.append(" ".join(f"s{r['seed']}:{ {'confirmed': 'C', 'generation_failure': 'g', 'verifier_failure': 'v'}.get(r['class'], '?') }"
                                for r in sorted(rs, key=lambda r: r["seed"])))
        t.append(row)
    out += ["## T4. Per task (C confirmed, g generation failure, v verifier failure, ? unknown)", "",
            table(["task"] + arms, t), ""]
    return "\n".join(out)
