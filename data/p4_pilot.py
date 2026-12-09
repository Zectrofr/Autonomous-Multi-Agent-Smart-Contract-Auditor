"""P4.1 pilot: compile preflight + Slither scan over the exported pilot sources, with timing.

    python -m data.p4_pilot --run-id ID [--workers 8]

Reads artifacts/<ID>/pilot/selection.json and sources/ (written by `python -m data.p4_corpus pilot`).
Compile: auditor.build_preflight.run_preflight, unchanged, over shards of the pilot; each shard is one
preflight run (artifacts/<ID>-pf-<group>-<k>/). EVM profile per solc major, because one evmVersion does not
suit every compiler: 0.4 -> byzantium, 0.5 -> petersburg, 0.6 / 0.7 / 0.8 / unknown -> istanbul.
Scan: auditor.scan.run_slither on every compiled source, with SOLC_VERSION set per process to the compiler
that compiled it. Workers: `--workers` processes for both phases (the stated parallelism).

Outputs (gitignored): artifacts/<ID>/pilot/results.jsonl and report.json. Slither results are unverified
scanner observations; nothing here is a label, and a failed / timed-out compile or scan is never a negative.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EVM = {"0.4": "byzantium", "0.5": "petersburg"}
SCAN_TIMEOUT = 180


def _group(major):
    return (major or "unknown").replace(".", "")


def _preflight(args):
    run_id, shard_dir, libs = args
    from auditor.build_preflight import run_preflight
    libraries = None
    if libs:
        from data.p4_libs import make_resolver
        libraries = make_resolver(Path(libs))
    major = shard_dir.name.split("-")[0]
    evm = EVM.get(f"{major[0]}.{major[1:]}" if major != "unknown" else "", "istanbul")
    t = time.monotonic()
    try:
        _, report = run_preflight(REPO, run_id, (), 30, evm, shard_dir, libraries)
    except Exception as exc:
        return {"run_id": run_id, "error": f"{type(exc).__name__}: {exc}", "records": []}
    return {"run_id": run_id, "evm": evm, "wall_s": time.monotonic() - t, "records": report["records"]}


def _scan(args):
    source_id, sol_path, version, out_dir = args
    os.environ["PATH"] = str(REPO / ".venv" / "Scripts") + os.pathsep + os.environ.get("PATH", "")
    from auditor.scan import run_slither
    env = dict(os.environ, SOLC_VERSION=version)
    work = Path(out_dir) / source_id
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(sol_path, work / f"{source_id}.sol")
    t = time.monotonic()
    doc, err = run_slither(work / f"{source_id}.sol", work / "slither.json", env, SCAN_TIMEOUT)
    dt = time.monotonic() - t
    n = len((doc or {}).get("results", {}).get("detectors", []) or []) if doc else None
    status = "scanned" if doc else ("timeout" if "timed out" in err else "scan_failed")
    return {"source_id": source_id, "scan_status": status, "scan_error": err or None, "scan_s": round(dt, 3),
            "findings": n}


def p95(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))] if xs else None


def _build_path(base: Path, sid: str, sel: dict, preprocess: bool) -> Path:
    """The build copy (import lines blanked) for a flattened source when preprocessing is on, else the source."""
    if preprocess and sel.get("preprocessing"):
        return base / "build" / f"{sid}.sol"
    return base / "sources" / f"{sid}.sol"


def run(run_id: str, workers: int, libs: str = None, compile_only: bool = False, tag: str = "",
        preprocess: bool = False) -> dict:
    base = REPO / "artifacts" / run_id / "pilot"
    sel = json.loads((base / "selection.json").read_text(encoding="utf-8"))
    by_id = {s["source_id"]: s for s in sel["sources"]}
    # shard by solc major, round-robin into `workers` shards per group
    groups = defaultdict(list)
    for s in sel["sources"]:
        groups[_group(s["solc_major"])].append(s["source_id"])
    jobs = []
    for g, ids in sorted(groups.items()):
        k = max(1, min(workers, len(ids) // 25 or 1))
        for i in range(k):
            d = base / f"shards{tag}" / f"{g}-{i}"
            d.mkdir(parents=True, exist_ok=True)
            for sid in ids[i::k]:
                shutil.copyfile(_build_path(base, sid, by_id[sid], preprocess), d / f"{sid}.sol")
            jobs.append((f"{run_id}-pf{tag}-{g}-{i}", d, libs))
    t0 = time.monotonic()
    pre = {}
    errors = []
    with ProcessPoolExecutor(workers) as pool:
        for res in pool.map(_preflight, jobs):
            if res.get("error"):
                errors.append(res)
            for r in res["records"]:
                sid = Path(r["path"]).stem
                compiled = [a for a in r["attempts"] if a["status"] == "compiled"]
                pre[sid] = {"compile_outcome": r["outcome"],
                            "compile_s": round(sum(a.get("duration_seconds", 0) for a in r["attempts"]), 3),
                            "attempts": len(r["attempts"]),
                            "compiler": compiled[0]["compiler"]["version"] if compiled else None,
                            "library_release": r.get("library_release"),
                            "compile_reasons": r.get("reasons", [])[:3]}
    t_compile = time.monotonic() - t0
    scan_jobs = [(sid, str(_build_path(base, sid, by_id[sid], preprocess)), p["compiler"], str(base / f"scan{tag}"))
                 for sid, p in sorted(pre.items()) if p["compile_outcome"] == "compiled" and not compile_only]
    t1 = time.monotonic()
    scans = {}
    with ProcessPoolExecutor(workers) as pool:
        for res in pool.map(_scan, scan_jobs, chunksize=4):
            scans[res["source_id"]] = res
    t_scan = time.monotonic() - t1
    rows = []
    for sid, s in sorted(by_id.items()):
        row = {**{k: s.get(k) for k in ("source_id", "datasets", "solc_major", "line_count", "import_status")},
               "preprocessing_applied": s.get("preprocessing") if preprocess else None,
               **pre.get(sid, {"compile_outcome": "not_run"}), **scans.get(sid, {"scan_status": "not_scanned"})}
        rows.append(row)
    with open(base / f"results{tag}.jsonl", "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    return report(rows, run_id, workers, t_compile, t_scan, errors, base, tag, libs, compile_only, preprocess)


def report(rows, run_id, workers, t_compile, t_scan, errors, base, tag="", libs=None, compile_only=False,
           preprocess=False) -> dict:
    per_status = defaultdict(Counter)
    for r in rows:
        per_status[r.get("import_status") or "none"][r["compile_outcome"]] += 1
    per_major = defaultdict(Counter)
    for r in rows:
        per_major[r["solc_major"] or "unknown"][r["compile_outcome"]] += 1
    compile_rate = {m: {"selected": sum(c.values()), "compiled": c["compiled"],
                        "rate": round(c["compiled"] / sum(c.values()), 4), "outcomes": dict(c)}
                    for m, c in sorted(per_major.items())}
    compiled = [r for r in rows if r["compile_outcome"] == "compiled"]
    scanned = [r for r in compiled if r["scan_status"] == "scanned"]
    per_contract = [r.get("compile_s", 0) + r.get("scan_s", 0) for r in rows]
    mean_task = statistics.mean(per_contract)
    out = {
        "run_id": run_id, "workers": workers, "selected": len(rows), "libraries": libs, "compile_only": compile_only,
        "preprocess": preprocess,
        "compile_per_import_status": {k: {"selected": sum(c.values()), "compiled": c["compiled"],
                                          "rate": round(c["compiled"] / sum(c.values()), 4)}
                                      for k, c in sorted(per_status.items())},
        "library_release": dict(Counter(r.get("library_release") or "none" for r in rows)),
        "compile": {"compiled": len(compiled), "rate": round(len(compiled) / len(rows), 4),
                    "outcomes": dict(Counter(r["compile_outcome"] for r in rows)), "per_solc_major": compile_rate},
        "scan": {"attempted": len(compiled), "scanned": len(scanned),
                 "rate_of_compiled": round(len(scanned) / len(compiled), 4) if compiled else None,
                 "rate_of_selected": round(len(scanned) / len(rows), 4),
                 "statuses": dict(Counter(r["scan_status"] for r in compiled))},
        "findings_per_scanned_contract": {
            "mean": round(statistics.mean([r["findings"] for r in scanned]), 2) if scanned else None,
            "median": statistics.median([r["findings"] for r in scanned]) if scanned else None,
            "total": sum(r["findings"] for r in scanned),
            "note": "Slither detector results: unverified scanner observations, not labels"},
        "time_per_contract_s": {
            "compile_mean": round(statistics.mean([r.get("compile_s", 0) for r in rows]), 3),
            "compile_p95": round(p95([r.get("compile_s", 0) for r in rows]), 3),
            "scan_mean_of_scanned": round(statistics.mean([r["scan_s"] for r in compiled]), 3) if compiled and not compile_only else None,
            "scan_p95": round(p95([r["scan_s"] for r in compiled]), 3) if compiled and not compile_only else None,
            "total_mean": round(mean_task, 3), "total_p95": round(p95(per_contract), 3)},
        "wall_s": {"compile_phase": round(t_compile, 1), "scan_phase": round(t_scan, 1),
                   "total": round(t_compile + t_scan, 1)},
        "preflight_errors": errors,
    }
    (base / f"report{tag}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m data.p4_pilot")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--libs", help="library root (data.p4_libs), e.g. C:/MajorProject/corpus/libs; omit for none")
    ap.add_argument("--compile-only", action="store_true")
    ap.add_argument("--preprocess", action="store_true", help="compile the build copy of flattened sources")
    ap.add_argument("--tag", default="", help="suffix for shards / results / report (side-by-side runs)")
    a = ap.parse_args(argv)
    print(json.dumps(run(a.run_id, a.workers, a.libs, a.compile_only, a.tag, a.preprocess), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
