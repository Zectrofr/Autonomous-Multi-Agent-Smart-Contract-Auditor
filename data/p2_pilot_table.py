"""P2.3: one pilot table from the recorded P4.1c pilot outputs, plus the scale check against the P4.2 scan log.

    python -m data.p2_pilot_table [--pilot-dir D] [--progress-log L] [--out docs/member1/p2-pilot-table.md]

Inputs (read only, never re-run):
  <pilot-dir>/selection.json      the frozen selection (count, seed, strata)
  <pilot-dir>/results-*.jsonl     one line per selected source (compile_outcome, scan_status, compile_s, scan_s,
                                  findings, line_count, compile_reasons, scan_error, solc_major)
  <pilot-dir>/report-*.json       the pilot's own summary; its counts are cross-checked, not copied
  --progress-log                  the P4.2 scan's progress.log (sessions, final statuses), optional

Rules: every selected source must have exactly one terminal status and the status counts must add up to the
selection count (otherwise the table says RECONCILIATION FAILED). Percentiles use the pilot's own rule
(data/p4_pilot.p95: nearest rank on round(q * (n - 1))). Peak memory is printed only if a results row records it
(fields peak_rss_mb / peak_memory_mb / max_rss_mb); otherwise the column says "not recorded". Nothing is estimated.
Every status other than scanned is an unknown, never a negative.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional

REPO = Path(__file__).resolve().parents[1]
PILOT_DIR = Path("C:/MajorProject/AMASCA/artifacts/p4c-pilot-20261210/pilot")
PROGRESS_LOG = Path("C:/MajorProject/corpus/scan/progress.log")
OUT = REPO / "docs" / "member1" / "p2-pilot-table.md"
MEMORY_FIELDS = ("peak_rss_mb", "peak_memory_mb", "max_rss_mb")
NOT_RECORDED = "not recorded"


def pct(xs: List[float], q: float) -> Optional[float]:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None


def terminal_status(r: Dict) -> str:
    """compile outcome when the source did not compile, else the scan status."""
    return r.get("scan_status") or "missing" if r.get("compile_outcome") == "compiled" else \
        (r.get("compile_outcome") or "missing")


def exclusion_reason(r: Dict) -> str:
    if r.get("compile_outcome") == "compiled":
        err = r.get("scan_error") or "no error text"
        return f"scan: {err[:90]}"
    reasons = r.get("compile_reasons") or ["no reason recorded"]
    first = re.sub(r"^src-[0-9a-f]+\.sol:\s*", "", reasons[0])
    if first.startswith("Unsupported compiler constraint"):
        first = "Unsupported compiler constraint (pragma not resolvable to a pinned solc)"
    return f"{r.get('compile_outcome')}: {first}"


def summarise(rows: List[Dict], selected: List[str]) -> Dict:
    ids = [r["source_id"] for r in rows]
    dup = sorted(k for k, v in Counter(ids).items() if v > 1)
    missing = sorted(set(selected) - set(ids))
    extra = sorted(set(ids) - set(selected))
    status = Counter(terminal_status(r) for r in rows)
    status.update({"no_result": len(missing)})
    status = Counter({k: v for k, v in status.items() if v})
    reconciled = (not dup and not extra and not missing and sum(status.values()) == len(selected))
    compiled = [r for r in rows if r.get("compile_outcome") == "compiled"]
    scanned = [r for r in compiled if r.get("scan_status") == "scanned"]
    fnd = [r["findings"] for r in scanned if r.get("findings") is not None]
    loc_rows = [r for r in scanned if r.get("findings") is not None and r.get("line_count")]
    mem = [r[k] for r in rows for k in MEMORY_FIELDS if r.get(k) is not None]
    total_s = [r.get("compile_s", 0) + (r.get("scan_s") or 0) for r in rows]
    t = {"compile": [r.get("compile_s", 0) for r in rows], "scan": [r["scan_s"] for r in compiled if "scan_s" in r],
         "total": total_s}
    return {
        "selected": len(selected), "results": len(rows), "duplicates": dup, "missing": missing, "extra": extra,
        "status": dict(status.most_common()), "reconciled": reconciled,
        "compiled": len(compiled), "scanned": len(scanned),
        "findings_total": sum(fnd), "findings_mean": round(statistics.mean(fnd), 2) if fnd else None,
        "findings_median": statistics.median(fnd) if fnd else None,
        "kloc_scanned": round(sum(r["line_count"] for r in loc_rows) / 1000, 1) if loc_rows else None,
        "findings_per_kloc": round(sum(r["findings"] for r in loc_rows) * 1000 / sum(r["line_count"] for r in loc_rows),
                                   2) if loc_rows else None,
        "loc_recorded": len(loc_rows),
        "time": {k: {"n": len(v), "p50": pct(v, 0.5), "p95": pct(v, 0.95)} for k, v in t.items()},
        "peak_memory_mb": max(mem) if mem else NOT_RECORDED,
        "exclusions": dict(Counter(exclusion_reason(r) for r in rows
                                   if terminal_status(r) != "scanned").most_common()),
        "by_major": {m: dict(Counter(terminal_status(r) for r in rows if (r.get("solc_major") or "unknown") == m))
                     for m in sorted({r.get("solc_major") or "unknown" for r in rows})},
    }


def crosscheck(s: Dict, report: Optional[Dict]) -> List[str]:
    """Differences between the recomputed figures and the pilot's own report (empty when they agree)."""
    if not report:
        return ["no report file"]
    out = []
    pairs = [("selected", report.get("selected")), ("compiled", (report.get("compile") or {}).get("compiled")),
             ("scanned", (report.get("scan") or {}).get("scanned")),
             ("findings_total", (report.get("findings_per_scanned_contract") or {}).get("total"))]
    for k, v in pairs:
        if v is not None and v != s[k]:
            out.append(f"{k}: recomputed {s[k]} vs report {v}")
    tp = (report.get("time_per_contract_s") or {})
    for k, rk in (("compile", "compile_p95"), ("scan", "scan_p95"), ("total", "total_p95")):
        if tp.get(rk) is not None and s["time"][k]["p95"] is not None and round(s["time"][k]["p95"], 3) != tp[rk]:
            out.append(f"{k} p95: recomputed {s['time'][k]['p95']} vs report {tp[rk]}")
    return out


_TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (.*)$")


def scan_log(path: Path) -> Optional[Dict]:
    """Sessions (START to ABORT / STOPPED / END, or to the last line before the next START), final statuses,
    max system RAM % seen in progress lines."""
    if not path or not Path(path).is_file():
        return None
    lines = []
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        m = _TS.match(raw)
        if m:
            lines.append((_dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"), m.group(2)))
    sessions, cur, last = [], None, None
    for ts, msg in lines:
        if msg.startswith("START"):
            if cur is not None:
                sessions.append((cur, last, "no end line"))
            cur = ts
        elif cur is not None and re.match(r"(ABORT|STOPPED|END|EXIT)", msg):
            sessions.append((cur, ts, msg.split()[0]))
            cur = None
        last = ts
    if cur is not None:
        sessions.append((cur, last, "open"))
    final = [msg for _, msg in lines if msg.startswith("done ")]
    st = {}
    if final:
        m = re.search(r"statuses (\{.*\})", final[-1])
        st = json.loads(m.group(1).replace("'", '"')) if m else {}
    ram = [int(x) for _, msg in lines for x in re.findall(r"RAM (\d+)%", msg)]
    ended = any(msg.startswith("END") for _, msg in lines)
    return {"first": lines[0][0] if lines else None, "last": lines[-1][0] if lines else None,
            "sessions": [(a, b, k, (b - a).total_seconds()) for a, b, k in sessions],
            "active_s": sum((b - a).total_seconds() for a, b, _ in sessions),
            "statuses": st, "total": sum(st.values()), "ended": ended, "ram_max_pct": max(ram) if ram else None,
            "workers": sorted({int(w) for _, msg in lines for w in re.findall(r"workers[ =](\d+)", msg)})}


def _f(x, nd=3):
    return NOT_RECORDED if x is None else (f"{x:,.{nd}f}" if isinstance(x, float) else f"{x:,}")


def render(s: Dict, sel: Dict, report: Optional[Dict], diffs: List[str], log: Optional[Dict], command: str) -> str:
    n = s["selected"]
    o = []
    w = o.append
    w("# P2.3 pilot table (P4.1c pilot, 2,000 sources)\n")
    w("Written by `data/p2_pilot_table.py` from the recorded pilot outputs only (nothing re-run, nothing estimated).\n")
    w(f"Command: `{command}`\n")
    w(f"Pilot: run `{sel.get('run_id')}`, frozen selection of {n:,} single-file sources (seed {sel.get('seed')}, "
      f"{len(sel.get('strata') or {})} dataset x solc-major strata), compile + Slither 0.11.6 scan, "
      f"{(report or {}).get('workers', NOT_RECORDED)} workers, run once. One project = one indexed source.\n")
    w("## Pilot table\n")
    w("| measure | value |\n|---|---|")
    w(f"| selected sources | {n:,} |")
    for k, v in s["status"].items():
        w(f"| terminal status `{k}` | {v:,} ({100 * v / n:.2f} %) |")
    w(f"| **reconciliation** (status counts sum to selected; one result per selected id) | "
      f"**{'OK' if s['reconciled'] else 'RECONCILIATION FAILED'}**: {sum(s['status'].values()):,} = {n:,}; "
      f"duplicates {len(s['duplicates'])}, missing {len(s['missing'])}, extra {len(s['extra'])} |")
    w(f"| compile yield (compiled / selected) | {s['compiled']:,} / {n:,} = {100 * s['compiled'] / n:.2f} % |")
    w(f"| scan yield (scanned / selected) | {s['scanned']:,} / {n:,} = {100 * s['scanned'] / n:.2f} % |")
    w(f"| scan yield (scanned / compiled) | {s['scanned']:,} / {s['compiled']:,} = "
      f"{100 * s['scanned'] / max(1, s['compiled']):.2f} % |")
    w(f"| warning density: Slither results per scanned source | mean {s['findings_mean']}, median "
      f"{s['findings_median']} ({s['findings_total']:,} in total) |")
    w(f"| warning density: Slither results per kLOC (scanned sources, line_count recorded for "
      f"{s['loc_recorded']:,}) | {_f(s['findings_per_kloc'], 2)} ({_f(s['kloc_scanned'], 1)} kLOC) |")
    for k, label in (("compile", "compile time per source (all selected)"),
                     ("scan", "scan time per compiled source"), ("total", "compile + scan per source")):
        t = s["time"][k]
        w(f"| {label}, n = {t['n']:,} | p50 {_f(t['p50'])} s, p95 {_f(t['p95'])} s |")
    wall = (report or {}).get("wall_s") or {}
    w(f"| wall time (pilot report) | compile {_f(wall.get('compile_phase'), 1)} s + scan "
      f"{_f(wall.get('scan_phase'), 1)} s = {_f(wall.get('total'), 1)} s |")
    w(f"| peak memory | {s['peak_memory_mb'] if s['peak_memory_mb'] == NOT_RECORDED else str(s['peak_memory_mb']) + ' MB'} |")
    w("\nSlither results are unverified scanner observations, not labels. Every terminal status other than "
      "`scanned` is an unknown, never a negative.\n")
    w("Cross-check against the pilot's own report: " +
      ("all recomputed counts and p95 times agree." if not diffs else "; ".join(diffs)) + "\n")
    w("## Exclusions (sources without a scan result)\n")
    w("| reason | sources |\n|---|---|")
    for k, v in s["exclusions"].items():
        w(f"| {k} | {v:,} |")
    w(f"| **total** | {sum(s['exclusions'].values()):,} |\n")
    w("## Terminal status by solc major (pragma)\n")
    sts = list(s["status"])
    w("| solc major | " + " | ".join(sts) + " | total |\n|---|" + "---|" * (len(sts) + 1))
    for m, c in s["by_major"].items():
        w(f"| {m} | " + " | ".join(f"{c.get(k, 0):,}" for k in sts) + f" | {sum(c.values()):,} |")
    w("")
    if log:
        w("## Scale decision (measured pilot rates vs the recorded P4.2 scan)\n")
        rate = (wall.get("total") or 0) / n if n else None
        proj_h = rate * log["total"] / 3600 if rate and log["total"] else None
        st = log["statuses"]
        tot = log["total"] or 1
        comp = sum(v for k, v in st.items() if k in ("scanned", "scan_failed", "scan_timeout"))
        w(f"Declared budget: one machine (the pilot machine), at most {max(log['workers'] or [0])} workers (the "
          f"runner lowers the count under RAM pressure; worker counts seen in the log: "
          f"{', '.join(map(str, log['workers']))}), the {log['total']:,}-source scan set finished within 24 h of "
          f"active scanning, every source with a terminal status. This budget is written down here, after the "
          f"run; before the run only the pilot projection was recorded (docs/member1/p4-corpus-handoff.md).\n")
        w("| measure | pilot (measured) | projection for P4.2 | P4.2 actual (progress.log) |\n|---|---|---|---|")
        w(f"| sources | {n:,} | {log['total']:,} | {log['total']:,} |")
        w(f"| wall time | {_f(wall.get('total'), 1)} s | {_f(proj_h, 1)} h (pilot wall per source x "
          f"{log['total']:,}) | {log['active_s'] / 3600:.1f} h active in {len(log['sessions'])} sessions "
          f"({(log['last'] - log['first']).total_seconds() / 3600:.1f} h first to last log line) |")
        w(f"| compiled / selected | {100 * s['compiled'] / n:.2f} % | same rate | {100 * comp / tot:.2f} % |")
        w(f"| scanned / selected | {100 * s['scanned'] / n:.2f} % | same rate | "
          f"{100 * st.get('scanned', 0) / tot:.2f} % |")
        w(f"| terminal status recorded | {sum(s['status'].values()):,} / {n:,} | all | "
          f"{log['total']:,} / {log['total']:,} ({'END line written' if log['ended'] else 'no END line'}) |")
        w(f"| peak memory | {NOT_RECORDED if s['peak_memory_mb'] == NOT_RECORDED else s['peak_memory_mb']} | - | "
          f"per-process peak not recorded; max system RAM in progress lines {_f(log['ram_max_pct'])} % |")
        w("\nP4.2 final statuses: " + ", ".join(f"{k} {v:,}" for k, v in sorted(st.items())) + ".\n")
        w("Sessions (start -> end, kind, hours): " + "; ".join(
            f"{a:%m-%d %H:%M:%S} -> {b:%m-%d %H:%M:%S} {k} {d / 3600:.2f}" for a, b, k, d in log["sessions"]) + "\n")
        fits = log["ended"] and log["active_s"] <= 24 * 3600
        w(f"**Decision:** the projected scale {'fits' if fits else 'does NOT fit'} the declared budget. "
          f"The pilot's compile / scan yield matched the full run within "
          f"{abs(100 * s['scanned'] / n - 100 * st.get('scanned', 0) / tot):.2f} percentage points (scanned / "
          f"selected). The pilot wall-time projection was {_f(proj_h, 1)} h and the run needed "
          f"{log['active_s'] / 3600:.1f} h active, i.e. {log['active_s'] / 3600 / proj_h:.2f} x the projection "
          f"(restarts after aborts, the pool rebuild and in-flight sources re-run are inside the active time). "
          f"Supported scope stays: single-file sources with a pragma resolvable to a pinned solc; sources without "
          f"a pragma or with an unresolvable constraint stay compile_blocked (unknown), not excluded silently. "
          f"Further scale-out (past 100,000) should budget with the measured full-run rate "
          f"({log['total'] / (log['active_s'] / 3600):,.0f} sources / active hour), not the pilot rate.\n")
    else:
        w("## Scale decision\n\nP4.2 progress log not available: no scale comparison written.\n")
    return "\n".join(o)


def load(pilot_dir: Path):
    sel = json.loads((pilot_dir / "selection.json").read_text(encoding="utf-8"))
    res = sorted(pilot_dir.glob("results-*.jsonl"))
    rep = sorted(pilot_dir.glob("report-*.json"))
    if len(res) != 1:
        raise SystemExit(f"expected one results-*.jsonl in {pilot_dir}, found {[p.name for p in res]}")
    rows = [json.loads(l) for l in res[0].read_text(encoding="utf-8").splitlines() if l.strip()]
    report = json.loads(rep[0].read_text(encoding="utf-8")) if len(rep) == 1 else None
    return sel, rows, report


def selected_ids(sel: Dict) -> List[str]:
    for k in ("rows", "selected", "sources"):
        v = sel.get(k)
        if isinstance(v, list) and v:
            return [x if isinstance(x, str) else (x.get("source_id") if isinstance(x, dict) else x[0]) for x in v]
    raise SystemExit("selection.json lists no source ids")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m data.p2_pilot_table")
    ap.add_argument("--pilot-dir", type=Path, default=PILOT_DIR)
    ap.add_argument("--progress-log", type=Path, default=PROGRESS_LOG)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    sel, rows, report = load(a.pilot_dir)
    ids = selected_ids(sel)
    if sel.get("count") is not None and sel["count"] != len(ids):
        raise SystemExit(f"selection count {sel['count']} != listed ids {len(ids)}")
    s = summarise(rows, ids)
    diffs = crosscheck(s, report)
    log = scan_log(a.progress_log)
    cmd = "python -m data.p2_pilot_table"
    text = render(s, sel, report, diffs, log, cmd)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(json.dumps({"selected": s["selected"], "status": s["status"], "reconciled": s["reconciled"],
                      "compiled": s["compiled"], "scanned": s["scanned"], "crosscheck": diffs or "agree",
                      "time": s["time"], "peak_memory_mb": s["peak_memory_mb"],
                      "p42_active_h": round(log["active_s"] / 3600, 2) if log else None}, indent=1, default=str))
    return 0 if s["reconciled"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
