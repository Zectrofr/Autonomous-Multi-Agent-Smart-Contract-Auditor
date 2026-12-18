"""Static SVG plots for docs/evaluation-report.md, read ONLY from the regenerated tables in docs/results/.

    python scripts/make_plots.py [--results docs/results] [--out docs/results/plots]

No plotting dependency: plain SVG, deterministic bytes. Light surface, categorical slots in fixed order
(blue, orange, aqua), values as direct labels in text ink, intervals as whiskers. A plot whose table is missing is
skipped and reported.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
SLOTS = ["#257de0", "#f47230", "#00b894"]
INK, INK2, GRID, SURF = "#191919", "#666666", "#e6e6e6", "#ffffff"
FONT = "font-family='Inter, Segoe UI, Arial, sans-serif'"


def md_tables(text: str) -> List[Tuple[str, List[str], List[List[str]]]]:
    """(heading, header, rows) for every markdown table, heading = nearest preceding '#' line or text line."""
    out, lines, i, ctx = [], text.splitlines(), 0, ""
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("#") or (ln and not ln.startswith("|")):
            ctx = ln.lstrip("# ").strip() or ctx
        if ln.startswith("|") and i + 1 < len(lines) and lines[i + 1].startswith("|---"):
            head = [c.strip() for c in ln.strip("|").split("|")]
            rows, i = [], i + 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            out.append((ctx, head, rows))
            continue
        i += 1
    return out


def num(s: str) -> Optional[float]:
    m = re.match(r"^\s*(-?[0-9.]+)", s or "")
    return float(m.group(1)) if m else None


def interval(s: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    m = re.match(r"^\s*(-?[0-9.]+)\s*\[\s*(-?[0-9.]+),\s*(-?[0-9.]+)\]", s or "")
    return (float(m.group(1)), float(m.group(2)), float(m.group(3))) if m else (num(s), None, None)


def esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg(w: int, h: int, body: List[str], title: str) -> str:
    return (f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' viewBox='0 0 {w} {h}' role='img' "
            f"aria-label='{esc(title)}'>\n<rect width='{w}' height='{h}' fill='{SURF}'/>\n"
            f"<text x='16' y='24' {FONT} font-size='15' font-weight='600' fill='{INK}'>{esc(title)}</text>\n"
            + "\n".join(body) + "\n</svg>\n")


def legend(names: List[str], x: int, y: int) -> List[str]:
    out = []
    for i, n in enumerate(names):
        out.append(f"<rect x='{x}' y='{y - 9}' width='10' height='10' rx='2' fill='{SLOTS[i]}'/>"
                   f"<text x='{x + 15}' y='{y}' {FONT} font-size='12' fill='{INK}'>{esc(n)}</text>")
        x += 22 + 7 * len(n)
    return out


def dot_interval(title: str, cats: List[str], series: Dict[str, List[Tuple]], lo: float = 0.0, hi: float = 1.0,
                 axis: str = "") -> str:
    """Horizontal dot + whisker chart: one row group per category, one dot per series."""
    names = list(series)
    rowh, left, right, top = 22, 170, 70, 58
    h = top + len(cats) * (rowh * len(names) + 12) + 40
    w = 720
    pw = w - left - right
    X = lambda v: left + (v - lo) / (hi - lo) * pw  # noqa: E731
    b = legend(names, left, 44)
    for t in range(0, 6):
        v = lo + (hi - lo) * t / 5
        b.append(f"<line x1='{X(v):.1f}' y1='{top}' x2='{X(v):.1f}' y2='{h - 34}' stroke='{GRID}' stroke-width='1'/>"
                 f"<text x='{X(v):.1f}' y='{h - 18}' {FONT} font-size='11' fill='{INK2}' text-anchor='middle'>{v:.1f}</text>")
    if axis:
        b.append(f"<text x='{left + pw / 2:.1f}' y='{h - 4}' {FONT} font-size='11' fill='{INK2}' text-anchor='middle'>{esc(axis)}</text>")
    y = top
    for ci, c in enumerate(cats):
        b.append(f"<text x='{left - 10}' y='{y + rowh * len(names) / 2 + 4:.1f}' {FONT} font-size='12' fill='{INK}' text-anchor='end'>{esc(c)}</text>")
        for si, n in enumerate(names):
            m, l, u = series[n][ci]
            cy = y + si * rowh + rowh / 2
            if m is None:
                b.append(f"<text x='{left + 4}' y='{cy + 4:.1f}' {FONT} font-size='11' fill='{INK2}'>n/a</text>")
                continue
            if l is not None and u is not None:
                b.append(f"<line x1='{X(l):.1f}' y1='{cy:.1f}' x2='{X(u):.1f}' y2='{cy:.1f}' stroke='{SLOTS[si]}' stroke-width='2' stroke-linecap='round'/>")
            b.append(f"<circle cx='{X(m):.1f}' cy='{cy:.1f}' r='5' fill='{SLOTS[si]}' stroke='{SURF}' stroke-width='2'/>"
                     f"<text x='{w - right + 8}' y='{cy + 4:.1f}' {FONT} font-size='11' fill='{INK}'>{m:.2f}</text>")
        y += rowh * len(names) + 12
    return svg(w, h, b, title)


def lines(title: str, xs: List[float], series: Dict[str, List[float]], xlabel: str, ylabel: str) -> str:
    names = list(series)
    w, h, left, right, top, bot = 520, 300, 56, 120, 52, 46
    ymax = max([v for s in series.values() for v in s if v is not None] + [1.0])
    ymax = float(int(ymax) + 1) if ymax > int(ymax) else ymax
    X = lambda v: left + (v - xs[0]) / max(1e-9, xs[-1] - xs[0]) * (w - left - right) if len(xs) > 1 else left  # noqa: E731
    Y = lambda v: h - bot - v / ymax * (h - top - bot)  # noqa: E731
    b = []
    for t in range(0, int(ymax) + 1):
        b.append(f"<line x1='{left}' y1='{Y(t):.1f}' x2='{w - right}' y2='{Y(t):.1f}' stroke='{GRID}'/>"
                 f"<text x='{left - 8}' y='{Y(t) + 4:.1f}' {FONT} font-size='11' fill='{INK2}' text-anchor='end'>{t}</text>")
    for x in xs:
        b.append(f"<text x='{X(x):.1f}' y='{h - bot + 16}' {FONT} font-size='11' fill='{INK2}' text-anchor='middle'>{x:g}</text>")
    b.append(f"<text x='{(left + w - right) / 2:.1f}' y='{h - 8}' {FONT} font-size='11' fill='{INK2}' text-anchor='middle'>{esc(xlabel)}</text>")
    b.append(f"<text x='14' y='{(top + h - bot) / 2:.1f}' {FONT} font-size='11' fill='{INK2}' text-anchor='middle' transform='rotate(-90 14 {(top + h - bot) / 2:.1f})'>{esc(ylabel)}</text>")
    ends = []
    for si, n in enumerate(names):
        pts = [(X(x), Y(v)) for x, v in zip(xs, series[n]) if v is not None]
        if not pts:
            continue
        b.append(f"<polyline fill='none' stroke='{SLOTS[si]}' stroke-width='2' points='" +
                 " ".join(f"{a:.1f},{c:.1f}" for a, c in pts) + "'/>")
        b += [f"<circle cx='{a:.1f}' cy='{c:.1f}' r='4' fill='{SLOTS[si]}' stroke='{SURF}' stroke-width='2'/>" for a, c in pts]
        ends.append([pts[-1][1], n, si])
    ends.sort()
    for k in range(1, len(ends)):              # keep end labels apart
        ends[k][0] = max(ends[k][0], ends[k - 1][0] + 14)
    for yv, n, si in ends:
        b.append(f"<rect x='{w - right + 8}' y='{yv - 8:.1f}' width='8' height='8' rx='2' fill='{SLOTS[si]}'/>"
                 f"<text x='{w - right + 20}' y='{yv:.1f}' {FONT} font-size='11' fill='{INK}'>{esc(n)}</text>")
    return svg(w, h, b, title)


def plot_models(res: Path) -> Dict[str, str]:
    p = res / "models-results.md"
    if not p.is_file():
        return {}
    for ctx, head, rows in md_tables(p.read_text(encoding="utf-8")):
        if head[:2] == ["split", "C1 PR-AUC"] and "unmatched_as_0" in ctx:
            cats = [r[0] for r in rows]
            s = {"C1 (XGBoost)": [interval(r[1]) for r in rows], "C2 (slice GNN)": [interval(r[2]) for r in rows]}
            return {"models-pr-auc.svg": dot_interval("PR-AUC with 95 % family-bootstrap intervals (unmatched_as_0)",
                                                      cats, s, 0.0, 1.0, "PR-AUC (ranking score, not calibrated)")}
    return {}


def plot_p62(res: Path) -> Dict[str, str]:
    p = res / "p6.2-results.md"
    if not p.is_file():
        return {}
    out = {}
    for ctx, head, rows in md_tables(p.read_text(encoding="utf-8")):
        if head[:2] == ["stratum", "K (jobs)"]:
            for s in ("clean", "transformed"):
                rs = [r for r in rows if r[0] == s]
                if rs:
                    xs = [float(r[1]) for r in rs]
                    out[f"p62-yield-{s}.svg"] = lines(f"Distinct confirmed faulty targets per budget ({s})", xs,
                                                      {"D (C1)": [num(r[3]) for r in rs],
                                                       "C (severity)": [num(r[2]) for r in rs],
                                                       "C (random)": [num(r[4]) for r in rs]},
                                                      "budget K (jobs)", "confirmed (mean over seeds)")
    return out


def plot_p53(res: Path) -> Dict[str, str]:
    p = res / "p5.3-results.md"
    if not p.is_file():
        return {}
    for ctx, head, rows in md_tables(p.read_text(encoding="utf-8")):
        if head[:2] == ["arm", "max tries"]:
            return {"p53-success.svg": dot_interval("P5.3 success rate over known runs (95 % Wilson)",
                                                    [f"{r[0]} (max tries {r[1]})" for r in rows],
                                                    {"success rate": [interval(r[4]) for r in rows]}, 0.0, 1.0,
                                                    "confirmed / known runs")}
    return {}


def plot_p63(res: Path) -> Dict[str, str]:
    """Faulty-side rate per level, call depth and transaction count as two series (columns as written by
    scripts/tables_extra.p63_tables: side, level, ..., rate (decided), Wilson 95 % (decided))."""
    p = res / "p6.3-results.md"
    if not p.is_file():
        return {}
    series: Dict[str, Dict[str, Tuple]] = {}
    for ctx, head, rows in md_tables(p.read_text(encoding="utf-8")):
        if len(head) < 2 or head[0] != "side" or head[1] not in ("depth", "tx count"):
            continue
        name = "call depth (1 transaction)" if head[1] == "depth" else "transaction count (depth 1)"
        r_i = head.index("rate (decided)")
        w_i = head.index("Wilson 95 % (decided)")
        for r in rows:
            if r[0] == "faulty":
                series.setdefault(name, {})[r[1]] = interval(f"{r[r_i]} {r[w_i]}")
    if not series:
        return {}
    levels = sorted({lv for v in series.values() for lv in v}, key=float)
    return {"p63-depth-tx.svg": dot_interval(
        "P6.3 violation replayed, faulty side (95 % Wilson, n = 3 per level)", [f"level {lv}" for lv in levels],
        {k: [v.get(lv, (None, None, None)) for lv in levels] for k, v in series.items()}, 0.0, 1.0,
        "violation replayed / decided runs")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", default=str(ROOT / "docs" / "results"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    res = Path(a.results)
    out = Path(a.out) if a.out else res / "plots"
    out.mkdir(parents=True, exist_ok=True)
    made = {}
    for f in (plot_models, plot_p62, plot_p53, plot_p63):
        made.update(f(res))
    for name, text in sorted(made.items()):
        (out / name).write_text(text, encoding="utf-8", newline="\n")
        print(out / name)
    if not made:
        print("no tables found; nothing plotted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
