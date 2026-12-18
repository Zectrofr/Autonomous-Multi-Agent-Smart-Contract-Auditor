"""Extra result tables for scripts/regenerate_tables.py (--p53, --p63). Built from records/*.jsonl only.

p63_tables(records_dir): P6.3 challenge stratum (pipeline.challenge). Success = "violation replayed" (the
strongest try's evidence manifest is valid and every fresh route B replay violated; the cases are UNREVIEWED, so
the verdict stays UNCONFIRMED, pending review; never called CONFIRMED). Unknowns (timeout, crash, missing output,
null verdict other than POLICY_REJECTED) are their own column and never counted as failures. Output is
deterministic: sorted rows, no timestamps.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

Z95 = 1.959963984540054


def p53_tables(records_dir: Path) -> str:
    raise NotImplementedError("p53_tables is not written yet")


def wilson(k: int, n: int, z: float = Z95) -> Optional[Tuple[float, float]]:
    """Wilson score interval for k successes in n trials; None when n == 0."""
    if n <= 0:
        return None
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def _fmt_ci(k: int, n: int) -> Tuple[str, str]:
    ci = wilson(k, n)
    if ci is None:
        return "n/a", "n/a"
    return f"{k / n:.2f}", f"[{ci[0]:.2f}, {ci[1]:.2f}]"


def _axis_table(rows: List[Dict[str, Any]], axis: str) -> List[str]:
    """axis 'depth' (tx count 1) or 'tx_count' (depth 1)."""
    fixed = "tx_count" if axis == "depth" else "depth"
    sel = [r for r in rows if r[fixed] == 1]
    out = [f"| side | {'depth' if axis == 'depth' else 'tx count'} | cell | targets | seeds | runs | "
           "violation replayed | not replayed | unknown | rate (decided) | Wilson 95 % (decided) |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for side in ("faulty", "patched"):
        for level in sorted({r[axis] for r in sel}):
            rs = [r for r in sel if r["side"] == side and r[axis] == level]
            if not rs:
                continue
            c = Counter(r["class"] for r in rs)
            k, no, unk = c["violation_replayed"], c["not_replayed"], c["unknown"]
            rate, ci = _fmt_ci(k, k + no)
            cells = sorted({r["base_case"] for r in rs})
            out.append(f"| {side} | {level} | {', '.join(cells)} | {len({r['target'] for r in rs})} | "
                       f"{len({r['seed'] for r in rs})} | {len(rs)} | {k} | {no} | {unk} | {rate} | {ci} |")
    return out


def p63_tables(records_dir: Path) -> str:
    rows = _read_jsonl(Path(records_dir) / "attempts.jsonl")
    rows.sort(key=lambda r: (r["depth"], r["tx_count"], r["target"], r["seed"]))
    seeds = sorted({r["seed"] for r in rows})
    lines = [
        "# P6.3 challenge stratum: success versus call depth and transaction count",
        "",
        "One defect family (`fam:p63:unguarded-owner-change`), property ACCESS-INTEGRITY-02, frozen per-job budget "
        "(max_tries 3, time_s 180, max_tokens 24000), seeds " + ", ".join(str(s) for s in seeds) + ". Design: "
        "`docs/member1/p6.3-challenge.md`.",
        "",
        "Success = **violation replayed**: the strongest try has a valid evidence manifest and every fresh route B "
        "replay violated the property. The cases are UNREVIEWED (pending review), so these runs are UNCONFIRMED by "
        "policy; none is CONFIRMED. Runs = targets x seeds. Unknown (timeout, crash, missing output, null verdict "
        "other than POLICY_REJECTED) is its own column and is not a failure; the rate and its Wilson 95 % interval "
        "are over decided runs (violation replayed + not replayed).",
        "",
        "## Success versus call depth (one transaction)",
        "",
        *_axis_table(rows, "depth"),
        "",
        "## Success versus transaction count (depth 1)",
        "",
        *_axis_table(rows, "tx_count"),
        "",
        "## Failure profile (reason_code of the strongest try, per cell and side)",
        "",
        "| cell | depth | tx count | side | class | execution_status | verdict | reason_code | runs |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    prof = Counter((r["base_case"], r["depth"], r["tx_count"], r["side"], r["class"], str(r.get("execution_status")),
                    str(r.get("verdict")), str(r.get("reason_code"))) for r in rows)
    for key in sorted(prof):
        lines.append("| " + " | ".join(str(x) for x in key) + f" | {prof[key]} |")
    tok = [r["tokens"] for r in rows if isinstance(r.get("tokens"), int)]
    wall = [r["wall_ms"] for r in rows if isinstance(r.get("wall_ms"), int)]
    lines += [
        "",
        "## Resources",
        "",
        "| runs | runs with resources | tokens (sum) | wall time (sum, s) |",
        "|---|---|---|---|",
        f"| {len(rows)} | {len(tok)} | {sum(tok)} | {sum(wall) / 1000:.1f} |",
        "",
        "Scope: one family, one target per cell, " + str(len(seeds)) + " seeds; an empirical failure profile for this "
        "family, model and budget, not a general triggerability horizon. Depth hops are delegatecall frames; "
        "transaction stages are time-gated. A patched-side \"violation replayed\" would be a verifier problem and is "
        "reported, not dropped.",
        "",
    ]
    return "\n".join(lines)
