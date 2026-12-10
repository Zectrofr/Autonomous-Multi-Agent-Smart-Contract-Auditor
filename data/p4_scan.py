"""P4.2 corpus scan: compile + Slither over the scan set, resumable, one result line per source.

    python -m data.p4_scan run    [--workers 16] [--limit N] [--scan-set FILE ...]   # foreground
    python -m data.p4_scan start  [same options]     # detached supervisor (survives the terminal), see below
    python -m data.p4_scan supervise [same options]  # run `run` and restart it after a non-zero exit (<= 20)
    python -m data.p4_scan status                    # last progress lines, running or not
    python -m data.p4_scan stop                      # clean stop: no new sources, in-flight ones finish

Inputs: the committed scan set (data/splits/p4-scan-set.json.gz; ids and hashes only) and the corpus index
(<corpus>/index.jsonl) for each source's raw path, pragma and recorded preprocessing. Every source text is
read from the corpus and checked against its normalised sha256 before use (no join by file or contract name).

Per source (one worker process, per-source budget 180 s for compile + scan together):
  1. read + hash check; build copy = the recorded preprocessing (data.p4_libs.preprocess_map), with the line
     map back to the original text;
  2. compile: auditor.build_preflight pieces (pinned native solc binaries, standard-JSON, no download),
     up to 3 compatible compilers in ranked order; EVM profile per major of the compiler tried
     (0.4 byzantium, 0.5 petersburg, later istanbul; data/p4_pilot.py used the pragma's major per shard);
     sources with library imports (import_status resolvable) use run_preflight with the pinned releases;
  3. Slither on the build copy with SOLC_VERSION = the compiler that compiled it; the raw Slither JSON is kept
     gzipped under <out>/raw/; detector results become Finding records (schema 0.1.0-proposal), with lines
     mapped back to the original indexed text.

Output (outside the repository, default C:/MajorProject/corpus/scan/):
  results.jsonl   one line per source, appended and flushed after every source. Statuses: scanned,
                  compile_failed, compile_blocked, compile_timeout, scan_failed, scan_timeout,
                  source_mismatch, error, worker_crash (the source killed its worker process twice when
                  run alone in a single-worker pool; skipped). Only "scanned" sources have findings; every other status is
                  an unknown, never a negative. Slither results are unverified scanner observations, not labels.
  progress.log    one line per chunk (1,000 sources): done / total, compiled %, findings so far, ETA.
  raw/            gzipped Slither JSON per scanned source (raw_record_ref of each Finding points here).
  runner.log      stdout / stderr of a detached run (started through cmd /c with redirected handles);
                  runner.pid while it runs (supervisor.pid for the supervisor); STOP asks it to stop.

Robustness: workers run at below-normal priority and ignore console Ctrl+C (both inherited by solc / Slither).
If a worker process dies anyway (BrokenProcessPool), the pool is rebuilt and the run continues; the sources
that were in flight are retried one at a time in a single-worker pool so a culprit is identifiable, and a
source that kills that worker twice is recorded as worker_crash. Each rebuild is logged in progress.log.
The detached start runs a supervisor that restarts `run` after a non-zero exit (ABORT, Ctrl+C, crash), at
most 20 times, each restart logged in progress.log; a clean END or STOPPED (exit 0) is not restarted.

Resume: on start, every source_id already in results.jsonl is skipped (a torn last line is cut first), so a
restart continues where it stopped. Extending the scan set: pass more scan-set files (same fields) with
--scan-set; their new source ids are appended to the work list and the same resume rule applies.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as _dt
import gzip
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import zipfile
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[1]
CORPUS = Path("C:/MajorProject/corpus")
OUT = CORPUS / "scan"
BUDGET_S = 180
COMPILE_ATTEMPT_S = 60
CHUNK = 1000
RAM_HIGH, RAM_OK = 85.0, 70.0
EVM = {"0.4": "byzantium", "0.5": "petersburg"}
SCANNED_STATUS = "scanned"
CRASH_LIMIT = 2            # isolated worker deaths before a source is recorded as worker_crash
MAX_REBUILDS = 200         # pool rebuilds per run before the run gives up (non-zero exit, supervisor restarts)
MAX_RESTARTS = 20          # supervisor restarts after a non-zero exit of `run`
RESTART_DELAY_S = 15


# ------------------------------------------------------------------ results file (resume)
def load_done(results: Path) -> Tuple[set, Counter, int]:
    """Source ids already recorded, status counts, findings total. Cuts a torn (unterminated) last line."""
    done, status, findings = set(), Counter(), 0
    if not results.is_file():
        return done, status, findings
    with open(results, "rb+") as fh:
        data = fh.read()
        if data and not data.endswith(b"\n"):
            cut = data.rfind(b"\n") + 1
            fh.seek(cut)
            fh.truncate()
            data = data[:cut]
    for line in data.splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("source_id") in done:
            continue
        done.add(r["source_id"])
        status[r.get("status")] += 1
        findings += r.get("findings_count") or 0
    return done, status, findings


def load_work(scan_sets: List[Path], corpus: Path) -> List[Dict]:
    """Scan-set rows (in file order, first file first, duplicates dropped) joined to the index by source_id
    and normalised sha256."""
    from data.p4_corpus import load_scan_set
    rows, seen = [], set()
    for path in scan_sets:
        doc = load_scan_set(path)
        f = doc["fields"]
        for row in doc["rows"]:
            rec = dict(zip(f, row))
            if rec["source_id"] not in seen:
                seen.add(rec["source_id"])
                rows.append(rec)
    want = {r["source_id"] for r in rows}
    meta = {}
    with open(corpus / "index.jsonl", encoding="utf-8") as fh:
        for line in fh:
            sid = line[15:15 + 20].split('"', 1)[0] if line.startswith('{"source_id": "') else None
            if sid is not None and sid not in want:
                continue
            r = json.loads(line)
            if r["source_id"] in want:
                meta[r["source_id"]] = {k: r.get(k) for k in ("normalised_sha256", "raw_paths", "pragma",
                                                               "solc_major", "import_status", "preprocessing")}
    out = []
    for r in rows:
        m = meta.get(r["source_id"])
        out.append({**r, **({"index": m} if m else {"index": None})})
    return out


# ------------------------------------------------------------------ worker
_W: Dict = {}


def _detach_from_console_ctrl(below_normal: bool = True) -> None:
    """Below-normal priority and no console Ctrl+C for this process; both are inherited by its children
    (solc, Slither). Ctrl+Break and console close still end it; the STOP file is the way to stop a run."""
    try:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    except (ValueError, OSError):                              # not the main thread
        pass
    if os.name == "nt":
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.SetConsoleCtrlHandler(None, True)
        if below_normal:   # typed: the pseudo-handle -1 is cut to 32 bits (invalid handle) without restype
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            k32.SetPriorityClass(k32.GetCurrentProcess(), 0x00004000)   # BELOW_NORMAL_PRIORITY_CLASS
    elif below_normal:
        try:
            os.nice(5)
        except OSError:
            pass


def _worker_guard():
    """Initializer for every pool worker (also with a stand-in scan function in tests)."""
    _detach_from_console_ctrl(below_normal=True)


def _worker_init(corpus: str, out: str):
    _worker_guard()
    try:
        _worker_setup(corpus, out)
    except BaseException:
        import traceback
        with open(Path(out) / "worker-error.log", "a", encoding="utf-8") as fh:
            fh.write(f"{_stamp()} pid={os.getpid()}\n{traceback.format_exc()}\n")
        raise


def _worker_setup(corpus: str, out: str):
    os.environ["PATH"] = os.pathsep.join([str(REPO / ".venv" / "Scripts"), str(Path.home() / ".foundry" / "bin"),
                                          os.environ.get("PATH", "")])
    from auditor.build_preflight import discover_tools
    _W.update(corpus=Path(corpus), out=Path(out), zips={}, compilers=discover_tools(REPO)["compilers"],
              slither_version=_slither_version())


def _slither_version() -> str:
    try:
        p = subprocess.run(["slither", "--version"], capture_output=True, text=True, timeout=60,
                           stdin=subprocess.DEVNULL)
        return (p.stdout or p.stderr).strip() or "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"


def _read(raw_path: str) -> str:
    raw = _W["corpus"] / "raw"
    if "!" in raw_path:
        z, member = raw_path.split("!", 1)
        zf = _W["zips"].get(z)
        if zf is None:
            zf = _W["zips"][z] = zipfile.ZipFile(raw / z)
        return zf.read(member).decode("utf-8", "replace")
    from data.p4_corpus import read_text
    return read_text(_W["corpus"], raw_path)


def _kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.kill()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        pass


def _run(cmd: List[str], cwd: Path, env: Dict, timeout: float) -> Tuple[Optional[int], str, bool]:
    """(exit code, stderr tail, timed_out); the whole process tree is killed on timeout."""
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    with open(cwd / "_stderr.txt", "wb") as err, open(cwd / "_stdout.txt", "wb") as out:
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                creationflags=flags)
        try:
            code = proc.wait(timeout=max(1.0, timeout))
            timed_out = False
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            code, timed_out = None, True
    tail = (cwd / "_stderr.txt").read_bytes()[-600:].decode("utf-8", "replace")
    return code, tail, timed_out


def _compile(sid: str, build: str, idx: Dict, work: Path, deadline: float) -> Dict:
    """Compile the build copy with pinned native compilers; {"outcome", "compiler", "attempts", "reasons"}."""
    from auditor.build_preflight import (SETTINGS, compatible, compile_attempt, declarations,
                                         parse_constraints)
    from auditor.scan import rank_solc_versions
    raw = build.encode("utf-8", "surrogatepass")
    major = idx.get("solc_major") or ""
    settings = dict(SETTINGS, evmVersion=EVM.get(major, "istanbul"))
    try:
        pragmas, imports = declarations(raw)
        constraints = parse_constraints(pragmas)
    except (ValueError, UnicodeError) as exc:
        return {"outcome": "blocked", "compiler": None, "attempts": 0, "reasons": [str(exc)[:300]]}
    if imports:
        return {"outcome": "blocked", "compiler": None, "attempts": 0,
                "reasons": ["imports left in the build copy (not resolvable without libraries)"]}
    cands = [c for c in _W["compilers"] if compatible(c["version"], constraints)]
    if not cands:
        return {"outcome": "blocked", "compiler": None, "attempts": 0,
                "reasons": ["no installed compatible compiler"]}
    pref = [v for v, _ in rank_solc_versions("\n".join(f"pragma solidity {p};" for p in pragmas),
                                             [c["version"] for c in cands])]
    cands.sort(key=lambda c: (pref.index(c["version"]), c["path"]))
    name = f"{sid}.sol"
    attempts = []
    for k, comp in enumerate(cands[:3], 1):
        left = deadline - time.monotonic()
        if left < 2:
            return {"outcome": "timeout", "compiler": None, "attempts": len(attempts),
                    "reasons": ["per-source budget spent during compilation"]}
        cmaj = ".".join(comp["version"].split(".")[:2])
        settings = dict(SETTINGS, evmVersion=EVM.get(cmaj, "istanbul"))   # profile of the compiler tried
        a = compile_attempt(comp, [name], {name: raw}, work / f"compile-{k}", settings,
                            int(min(COMPILE_ATTEMPT_S, left)))
        errs = [d.get("formattedMessage") or d.get("message") or "" for d in a.get("diagnostics", [])
                if d.get("severity") == "error"]
        attempts.append({"compiler": comp["version"], "status": a["status"], "s": a.get("duration_seconds"),
                         "first_error": (errs[0].strip().splitlines()[0][:300] if errs else a.get("reason"))})
        shutil.rmtree(work / f"compile-{k}", ignore_errors=True)
        if a["status"] == "compiled":
            return {"outcome": "compiled", "compiler": comp["version"], "attempts": attempts, "evm": settings["evmVersion"]}
    last = attempts[-1]["status"] if attempts else "compiler_failed"
    return {"outcome": "timeout" if last == "timeout" else "failed", "compiler": None, "attempts": attempts,
            "evm": settings["evmVersion"]}


def _compile_with_libraries(sid: str, build: str, idx: Dict, work: Path) -> Dict:
    """Resolvable sources: auditor.build_preflight.run_preflight with the pinned library releases. The
    preflight writes under artifacts/<run_id>/ (gitignored); the directory is removed afterwards."""
    from auditor.build_preflight import run_preflight
    from data.p4_libs import make_resolver
    run_id = f"p4scan-{sid}-{os.getpid()}"
    src_dir = REPO / "artifacts" / f"{run_id}-src"
    shutil.rmtree(src_dir, ignore_errors=True)
    shutil.rmtree(REPO / "artifacts" / run_id, ignore_errors=True)
    src_dir.mkdir(parents=True)
    (src_dir / f"{sid}.sol").write_bytes(build.encode("utf-8", "surrogatepass"))
    major = idx.get("solc_major") or ""
    try:
        _, report = run_preflight(REPO, run_id, (), COMPILE_ATTEMPT_S, EVM.get(major, "istanbul"), src_dir,
                                  make_resolver(_W["corpus"] / "libs"))
        rec = report["records"][0]
        att = [{"compiler": a["compiler"]["version"], "status": a["status"], "s": a.get("duration_seconds")}
               for a in rec["attempts"]]
        ok = [a for a in att if a["status"] == "compiled"]
        out = {"outcome": "compiled" if ok else ("blocked" if rec["outcome"].startswith("blocked") else
                                                 "timeout" if rec["outcome"] == "timeout" else "failed"),
               "compiler": ok[0]["compiler"] if ok else None, "attempts": att, "reasons": rec.get("reasons", [])[:3],
               "library_release": rec.get("library_release"), "evm": EVM.get(major, "istanbul")}
        if ok:   # the library files the preflight resolved, for the scan
            snap = REPO / "artifacts" / run_id / "build_preflight" / "attempts"
            inputs = sorted(snap.rglob("input.json"))
            if inputs:
                doc = json.loads(inputs[-1].read_text(encoding="utf-8"))
                for unit, body in doc["sources"].items():
                    if unit != f"{sid}.sol":
                        p = work / "scan" / unit
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_text(body["content"], encoding="utf-8", newline="")
        return out
    finally:
        shutil.rmtree(src_dir, ignore_errors=True)
        shutil.rmtree(REPO / "artifacts" / run_id, ignore_errors=True)


def _findings(doc: Dict, sid: str, build_id: str, version: str, target: Path, lmap, raw_ref: str) -> List[Dict]:
    from auditor.finding_records import identity, observation
    from auditor.schema import _pick_anchor, _element_lines, _qualified_function, swc_for
    from data.p4_libs import map_line
    from schemas.proposal_validation import validate_proposal
    path = f"{sid}.sol"
    out: Dict[str, Dict] = {}
    dets = ((doc or {}).get("results") or {}).get("detectors") or []
    for i, raw in enumerate(dets):
        if not isinstance(raw, dict):
            continue
        try:
            sem = observation(raw, path, str(target), target.name)
        except (ValueError, TypeError, AttributeError):
            sem = {"check": raw.get("check"), "impact": raw.get("impact"), "confidence": raw.get("confidence"),
                   "description": str(raw.get("description", "")).replace(str(target), path)}
        fid = identity("finding", {"source_id": sid, "build_id": build_id, "scanner": "slither",
                                   "scanner_version": version, "observation": sem})
        anchor = _pick_anchor(raw.get("elements") or [], target.name)
        lines = [map_line(lmap, n) for n in (_element_lines(anchor) if anchor else [])]
        lines = [n for n in lines if n]
        scanner = {"name": "slither", "version": version, "rule_id": str(raw.get("check") or "unknown"),
                   "raw_record_ref": f"{raw_ref}#/results/detectors/{i}"}
        if fid in out:
            if scanner not in out[fid]["scanner"]:
                out[fid]["scanner"].append(scanner)
            continue
        rule = str(raw.get("check") or "unknown")
        rec = {"schema_version": "0.1.0-proposal", "finding_id": fid, "source_id": sid, "build_id": build_id,
               "location": {"path": path, "function": (_qualified_function(anchor) if anchor else "") or None,
                            "start_line": min(lines) if lines else None, "end_line": max(lines) if lines else None},
               "category": swc_for(rule) or "slither:" + rule, "scanner": [scanner]}
        validate_proposal("Finding", rec)
        out[fid] = rec
    return list(out.values())


def scan_one(item: Dict) -> Dict:
    """Compile + scan one source within the per-source budget. Never raises: errors become a status."""
    t0 = time.monotonic()
    deadline = t0 + BUDGET_S
    sid = item["source_id"]
    idx = item.get("index") or {}
    res = {"source_id": sid, "normalised_sha256": item["normalised_sha256"], "family_id": item.get("family_id"),
           "split": item.get("split"), "solc_major": idx.get("solc_major"), "import_status": idx.get("import_status"),
           "preprocessing": idx.get("preprocessing"), "status": None, "compiler": None, "findings_count": None,
           "findings": [], "timings": {}}
    work = _W["out"] / "work" / sid
    try:
        from data.p4_corpus import normalise, sha256_text
        from data.p4_libs import preprocess_map
        if not idx:
            res.update(status="error", error="source not in the corpus index")
            return res
        text = _read(idx["raw_paths"][0])
        if sha256_text(normalise(text)) != item["normalised_sha256"]:
            res.update(status="source_mismatch", error="corpus text does not match the normalised sha256")
            return res
        build, lmap = preprocess_map(text, idx.get("preprocessing"))
        res["build_sha256"] = sha256_text(build)
        res["timings"]["read_s"] = round(time.monotonic() - t0, 3)
        shutil.rmtree(work, ignore_errors=True)
        (work / "scan").mkdir(parents=True)
        t1 = time.monotonic()
        if idx.get("import_status") == "resolvable":
            comp = _compile_with_libraries(sid, build, idx, work)
        else:
            comp = _compile(sid, build, idx, work, deadline)
        res["timings"]["compile_s"] = round(time.monotonic() - t1, 3)
        res["compile"] = {k: v for k, v in comp.items() if k != "compiler"}
        res["compiler"] = comp.get("compiler")
        if comp["outcome"] != "compiled":
            res["status"] = {"blocked": "compile_blocked", "timeout": "compile_timeout"}.get(comp["outcome"],
                                                                                           "compile_failed")
            return res
        target = work / "scan" / f"{sid}.sol"
        target.write_bytes(build.encode("utf-8", "surrogatepass"))
        left = deadline - time.monotonic()
        if left < 5:
            res["status"] = "scan_timeout"
            res["error"] = "per-source budget spent before the scan"
            return res
        env = dict(os.environ, SOLC_VERSION=comp["compiler"])
        t2 = time.monotonic()
        code, tail, timed_out = _run(["slither", target.name, "--json", "slither.json", "--disable-color"],
                                     target.parent, env, left)
        res["timings"]["scan_s"] = round(time.monotonic() - t2, 3)
        js = target.parent / "slither.json"
        if timed_out:
            res.update(status="scan_timeout", error=f"slither exceeded the remaining budget ({left:.0f} s)")
            return res
        doc = None
        if js.is_file():
            try:
                doc = json.loads(js.read_text(encoding="utf-8", errors="replace"))
            except ValueError:
                doc = None
        if not isinstance(doc, dict) or doc.get("success") is False:
            err = (doc or {}).get("error") if isinstance(doc, dict) else None
            res.update(status="scan_failed", error=str(err or tail.strip().splitlines()[-1:] or "no slither JSON")[:400])
            return res
        version = _W["slither_version"]
        build_id = "bld-" + hashlib.sha256(f"{res['build_sha256']}:{comp['compiler']}:{comp.get('evm')}".encode()).hexdigest()[:24]
        rel = f"raw/{sid[4:6]}/{sid}.json.gz"
        dest = _W["out"] / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        raw_bytes = js.read_bytes()
        with open(dest, "wb") as fh:
            with gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=0) as gz:
                gz.write(raw_bytes)
        findings = _findings(doc, sid, build_id, version, target, lmap, rel)
        res.update(status=SCANNED_STATUS, build_id=build_id, scanner_version=version,
                   raw_slither_sha256=hashlib.sha256(raw_bytes).hexdigest(), detector_results=len(
                       (doc.get("results") or {}).get("detectors") or []),
                   findings_count=len(findings), findings=findings,
                   line_basis="original indexed text (build-copy lines mapped back)")
        return res
    except Exception as exc:                                   # recorded, never a negative
        res.update(status="error", error=f"{type(exc).__name__}: {exc}"[:400])
        return res
    finally:
        res["timings"]["total_s"] = round(time.monotonic() - t0, 3)
        res["finished_at"] = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        shutil.rmtree(work, ignore_errors=True)


# ------------------------------------------------------------------ driver
def ram_percent() -> float:
    try:
        import psutil
        return float(psutil.virtual_memory().percent)
    except ImportError:                                        # Windows fallback
        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + \
                       [(n, ctypes.c_ulonglong) for n in ("a", "b", "c", "d", "e", "f", "g")]
        m = MS()
        m.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return float(m.dwMemoryLoad)


def _fmt_eta(seconds: Optional[float]) -> str:
    if seconds is None:
        return "unknown"
    h, rem = divmod(int(seconds), 3600)
    return f"{h}h{rem // 60:02d}m"


def _stamp() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# errors raised by submit / worker spawn while a pool is breaking (pipes closing under a dead worker):
# treated as a broken pool, never as a result of the source being submitted
POOL_ERRORS = (BrokenProcessPool, OSError, EOFError, RuntimeError)
SPAWN_RETRIES = 3


def run(out: Path, corpus: Path, scan_sets: List[Path], workers: int, limit: Optional[int] = None,
        chunk: int = CHUNK, scan_fn=None, stop_after: Optional[int] = None) -> Dict:
    """Process every not-yet-recorded source. scan_fn / stop_after are for tests (a stand-in worker, and a
    simulated stop after that many results this session)."""
    out.mkdir(parents=True, exist_ok=True)
    results, progress, stop_file = out / "results.jsonl", out / "progress.log", out / "STOP"
    if stop_file.exists():
        stop_file.unlink()
    (out / "runner.pid").write_text(str(os.getpid()), encoding="utf-8")
    work = load_work(scan_sets, corpus)
    if limit is not None:
        work = work[:limit]
    total = len(work)
    done, status, n_findings = load_done(results)
    todo = [w for w in work if w["source_id"] not in done]
    done_in_set = total - len(todo)
    compiled = sum(v for k, v in status.items() if k in ("scanned", "scan_failed", "scan_timeout"))
    with open(progress, "a", encoding="utf-8") as pl:
        pl.write(f"{_stamp()} START pid={os.getpid()} workers={workers} total={total} already_done={done_in_set} "
                 f"to_do={len(todo)} scan_sets={[str(p) for p in scan_sets]}\n")
    session_t0, session_done = time.monotonic(), 0
    limit_now = workers
    last_ram_change = 0.0
    stopped = False
    fn = scan_fn or scan_one
    pool = None
    rebuilds = 0
    finished = False
    crashes: Counter = Counter()

    def log(msg: str) -> None:
        with open(progress, "a", encoding="utf-8") as pl:
            pl.write(f"{_stamp()} {msg}\n")

    def new_pool(n: int) -> ProcessPoolExecutor:
        if scan_fn:
            return ProcessPoolExecutor(n, initializer=_worker_guard)
        return ProcessPoolExecutor(n, initializer=_worker_init, initargs=(str(corpus), str(out)))

    def record(rf, res: Dict) -> None:
        nonlocal n_findings, compiled, session_done, done_in_set
        if res["source_id"] in done:
            return
        rf.write(json.dumps(res, separators=(",", ":")) + "\n")
        rf.flush()
        done.add(res["source_id"])
        status[res["status"]] += 1
        n_findings += res.get("findings_count") or 0
        if res["status"] in ("scanned", "scan_failed", "scan_timeout"):
            compiled += 1
        session_done += 1
        done_in_set += 1

    def failed(item: Dict, st: str, err: str, **extra) -> Dict:
        return {"source_id": item["source_id"], "normalised_sha256": item["normalised_sha256"],
                "family_id": item.get("family_id"), "split": item.get("split"), "status": st,
                "error": err[:400], "findings_count": None, "findings": [], **extra}

    def isolate(rf, suspects: List[Dict]) -> None:
        """Re-run the sources that were in flight when a worker died, one at a time in a single-worker pool:
        a source whose worker dies CRASH_LIMIT times is recorded as worker_crash (an unknown)."""
        for item in suspects:
            sid = item["source_id"]
            spawn_failures = 0
            while sid not in done:
                if stop_file.exists():
                    return                                     # unrecorded: the next start retries it
                try:
                    iso = new_pool(1)
                    fut = iso.submit(fn, item)
                except POOL_ERRORS as exc:                     # could not start the worker: not the source
                    spawn_failures += 1
                    log(f"ISOLATED worker start failed for {sid} ({type(exc).__name__}: {exc}); "
                        f"try {spawn_failures}/{SPAWN_RETRIES}")
                    if spawn_failures >= SPAWN_RETRIES:
                        raise BrokenProcessPool("single-worker pool could not be started") from exc
                    time.sleep(2)
                    continue
                try:
                    res = fut.result()
                except BrokenProcessPool:
                    crashes[sid] += 1
                    log(f"ISOLATED worker died on {sid} (crash {crashes[sid]}/{CRASH_LIMIT})")
                    if crashes[sid] >= CRASH_LIMIT:
                        res = failed(item, "worker_crash", f"worker process died {crashes[sid]} times on this "
                                     "source alone (single-worker pool); not scanned", crashes=crashes[sid])
                    else:
                        continue
                except Exception as exc:                       # worker-side failure: recorded
                    res = failed(item, "error", f"{type(exc).__name__}: {exc}")
                finally:
                    iso.shutdown(wait=True, cancel_futures=True)
                record(rf, res)

    try:
        pool = new_pool(workers)
        with open(results, "a", encoding="utf-8", newline="\n") as rf:
            for c0 in range(0, len(todo), chunk):
                if stopped:
                    break
                pending = list(todo[c0:c0 + chunk])
                inflight = {}
                while pending or inflight:
                    if stop_file.exists() or (stop_after is not None and session_done >= stop_after):
                        stopped = True
                        pending = []
                    if time.monotonic() - last_ram_change > 60:
                        ram = ram_percent()
                        if ram > RAM_HIGH and limit_now > 4:
                            limit_now = max(4, limit_now - 2)
                            last_ram_change = time.monotonic()
                            log(f"RAM {ram:.0f}% > {RAM_HIGH:.0f}%: workers in use -> {limit_now}")
                        elif ram < RAM_OK and limit_now < workers:
                            limit_now += 1
                            last_ram_change = time.monotonic()
                    broken: List[Dict] = []
                    try:
                        while pending and len(inflight) < limit_now:
                            item = pending.pop(0)
                            try:
                                inflight[pool.submit(fn, item)] = item
                            except POOL_ERRORS as exc:
                                pending.insert(0, item)
                                raise BrokenProcessPool(f"submit failed: {type(exc).__name__}: {exc}") from exc
                        if not inflight:
                            break
                        fin, _ = wait(list(inflight), timeout=30, return_when=FIRST_COMPLETED)
                        for f in fin:
                            item = inflight.pop(f)
                            try:
                                res = f.result()
                            except BrokenProcessPool:
                                broken.append(item)
                                continue
                            except Exception as exc:             # worker-side failure: recorded
                                res = failed(item, "error", f"{type(exc).__name__}: {exc}")
                            record(rf, res)
                        if broken:
                            raise BrokenProcessPool("a worker process died")
                    except BrokenProcessPool:
                        # a worker died: results already returned are recorded; every source still in flight
                        # is retried alone, then the pool is rebuilt and the chunk continues
                        suspects = broken + list(inflight.values())
                        inflight = {}
                        try:                                   # let the broken pool finish tearing down
                            pool.shutdown(wait=True, cancel_futures=True)
                        except POOL_ERRORS:
                            pass
                        rebuilds += 1
                        log(f"POOL REBUILD {rebuilds}: a worker process died; {len(suspects)} in-flight sources "
                            f"retried one at a time")
                        if rebuilds > MAX_REBUILDS:
                            pool = None
                            raise
                        isolate(rf, suspects)
                        try:
                            pool = new_pool(workers)
                        except POOL_ERRORS as exc:
                            pool = None
                            raise BrokenProcessPool(f"pool rebuild failed: {exc}") from exc
                ok = done_in_set
                rate = session_done / (time.monotonic() - session_t0) if session_done else None
                eta = (total - ok) / rate if rate else None
                log(f"done {ok}/{total} ({100 * ok / max(1, total):.1f}%) | compiled "
                    f"{100 * compiled / max(1, ok):.1f}% | scanned {status['scanned']} | findings {n_findings} | "
                    f"workers {limit_now} | RAM {ram_percent():.0f}% | rate {3600 * (rate or 0):.0f}/h | "
                    f"ETA {_fmt_eta(eta)} | statuses {dict(sorted(status.items()))}")
        finished = True
    except BrokenProcessPool:
        import traceback
        traceback.print_exc()
        # more than MAX_REBUILDS worker deaths in this run: in-flight sources stay unrecorded; exit non-zero
        # so the supervisor restarts the run (resume skips what is recorded)
        log(f"ABORT {rebuilds} pool rebuilds in this run (limit {MAX_REBUILDS}); in-flight sources stay "
            "unrecorded, restart resumes")
        raise
    finally:
        if pool:
            pool.shutdown(wait=True, cancel_futures=True)
        with open(progress, "a", encoding="utf-8") as pl:
            end = "STOPPED" if stopped else "END" if finished else "EXIT after an error (see runner.log)"
            pl.write(f"{_stamp()} {end} done {done_in_set}/{total} this_session {session_done} "
                     f"pool_rebuilds {rebuilds}\n")
        if finished and not stopped and limit is None and done_in_set >= total:
            (out / "DONE").write_text(_stamp(), encoding="utf-8")   # the scheduled task stops relaunching
        try:
            (out / "runner.pid").unlink()
        except OSError:
            pass
    return {"total": total, "done": done_in_set, "session_done": session_done, "stopped": stopped,
            "statuses": dict(status), "findings": n_findings, "pool_rebuilds": rebuilds}


def supervise(cmd: List[str], out: Path, max_restarts: int = MAX_RESTARTS, delay: float = RESTART_DELAY_S,
              guard: bool = True) -> int:
    """Run `cmd` (the `run` command) and start it again after a non-zero exit (ABORT, Ctrl+C, crash), at
    most max_restarts times, each logged in progress.log. Exit 0 (END or STOPPED) or a STOP request ends
    the loop. The supervisor ignores console Ctrl+C itself, and the run inherits that."""
    out.mkdir(parents=True, exist_ok=True)
    progress, stop_file, pidf = out / "progress.log", out / "STOP", out / "supervisor.pid"
    if guard:
        _detach_from_console_ctrl(below_normal=False)

    def log(msg: str) -> None:
        with open(progress, "a", encoding="utf-8") as pl:
            pl.write(f"{_stamp()} {msg}\n")

    pidf.write_text(str(os.getpid()), encoding="utf-8")
    restarts, code = 0, 0
    try:
        while True:
            code = subprocess.call(cmd, stdin=subprocess.DEVNULL, cwd=str(REPO))
            if code == 0:
                return 0
            if stop_file.exists():
                log(f"SUPERVISOR run exited with code {code} after a stop request; not restarted")
                return code
            if restarts >= max_restarts:
                log(f"SUPERVISOR GIVE UP run exited with code {code}; {restarts} restarts used (limit "
                    f"{max_restarts})")
                return code
            restarts += 1
            log(f"SUPERVISOR RESTART {restarts}/{max_restarts} after exit code {code} (in {delay:.0f} s)")
            time.sleep(delay)
            if stop_file.exists():
                log("SUPERVISOR stop requested during the restart delay; not restarted")
                return code
    finally:
        try:
            pidf.unlink()
        except OSError:
            pass


TASK_NAME = "AMASCA-P4-Scan"
TASK_REPEAT_MIN = 5


def _pid_alive(pidfile: Path) -> bool:
    """True when the pid in pidfile is a running python process (a reused pid of another program is not)."""
    try:
        pid = int(pidfile.read_text().strip())
    except (OSError, ValueError):
        return False
    try:
        import psutil
        return psutil.pid_exists(pid) and "python" in psutil.Process(pid).name().lower()
    except Exception:                                          # psutil missing or the process just ended
        return False


def task_run(fwd: List[str], out: Path, launch=None) -> int:
    """Entry point of the scheduled task (repeats every TASK_REPEAT_MIN minutes and restarts on failure).
    Does nothing while a stop is held (HOLD, written by `stop`), after the scan set is done (DONE), or
    while a supervisor / runner is alive; otherwise starts the supervisor, which resumes the run."""
    out.mkdir(parents=True, exist_ok=True)
    if (out / "HOLD").exists() or (out / "DONE").exists():
        return 0
    if _pid_alive(out / "supervisor.pid") or _pid_alive(out / "runner.pid"):
        return 0
    with open(out / "progress.log", "a", encoding="utf-8") as pl:
        pl.write(f"{_stamp()} TASK launch pid={os.getpid()} (scheduled task {TASK_NAME})\n")
    if launch is not None:                                     # tests
        return launch(fwd, out)
    return supervise([sys.executable, "-m", "data.p4_scan", "run", *fwd], out)


def _powershell(script: str) -> Tuple[int, str]:
    import base64
    enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
                       capture_output=True, text=True)
    out = "\n".join(l for l in (p.stdout + p.stderr).splitlines() if "CLIXML" not in l and "<Objs" not in l)
    return p.returncode, out.strip()


def schedule_task(fwd: List[str], out: Path) -> int:
    """Register (or replace) the Windows scheduled task TASK_NAME for the current user and start it.
    Action: cmd /c python -m data.p4_scan task-run <args>, output appended to runner.log. Runs whether or
    not a terminal is open (logon type S4U: no stored password, also without an interactive session),
    repeats every TASK_REPEAT_MIN minutes (a new instance is ignored while one runs), restarts on failure
    every minute up to 99 times, no time limit. Clears HOLD so the task may start the run."""
    if os.name != "nt":
        print("schedule: Windows only; use start elsewhere")
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / "HOLD").unlink(missing_ok=True)
    py = REPO / ".venv" / "Scripts" / "python.exe"
    log = out / "runner.log"
    args = " ".join(f'"{a}"' for a in fwd)
    arg = f'/c ""{py}" -m data.p4_scan task-run {args} >> "{log}" 2>&1 < NUL"'
    q = lambda v: "'" + str(v).replace("'", "''") + "'"
    ps = f"""$ErrorActionPreference = 'Stop'
$user = "$env:USERDOMAIN\$env:USERNAME"
$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument {q(arg)} -WorkingDirectory {q(REPO)}
$t1 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(30) -RepetitionInterval (New-TimeSpan -Minutes {TASK_REPEAT_MIN}) -RepetitionDuration (New-TimeSpan -Days 3650)
$t2 = New-ScheduledTaskTrigger -AtLogOn -User $user
$s = New-ScheduledTaskSettingsSet -RestartCount 99 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -Priority 7
try {{
  $pr = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited
  Register-ScheduledTask -TaskName {q(TASK_NAME)} -Action $a -Trigger $t1,$t2 -Settings $s -Principal $pr -Force | Out-Null
  $mode = 'S4U (runs whether or not the user is logged on)'
}} catch {{
  Write-Output ('S4U registration refused: ' + $_.Exception.Message + ' ; falling back to Interactive')
  $pr = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName {q(TASK_NAME)} -Action $a -Trigger $t1,$t2 -Settings $s -Principal $pr -Force | Out-Null
  $mode = 'Interactive (runs while the user is logged on)'
}}
Start-ScheduledTask -TaskName {q(TASK_NAME)}
Write-Output ('registered ' + {q(TASK_NAME)} + ' logon=' + $mode)
"""
    rc, text = _powershell(ps)
    print(text)
    return rc


def task_info() -> str:
    if os.name != "nt":
        return "scheduled task: n/a"
    rc, text = _powershell(
        f"$t = Get-ScheduledTask -TaskName '{TASK_NAME}' -ErrorAction SilentlyContinue; "
        "if (-not $t) { 'scheduled task: not registered' } else { $i = $t | Get-ScheduledTaskInfo; "
        "'scheduled task: ' + $t.TaskName + ' state=' + $t.State + ' logon=' + $t.Principal.LogonType + "
        "' last_run=' + $i.LastRunTime + ' last_result=' + $i.LastTaskResult + ' next_run=' + $i.NextRunTime }")
    return text


def start_detached(argv: List[str], out: Path) -> int:
    """Start `run` as a process that does not belong to this terminal (Win32_Process.Create via CIM on
    Windows, so closing the terminal or its job does not end it; setsid + nohup elsewhere)."""
    out.mkdir(parents=True, exist_ok=True)
    py = REPO / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    log = out / "runner.log"
    args = " ".join(f'"{a}"' for a in argv)
    if os.name == "nt":
        # cmd /c gives the process real stdin / stdout / stderr handles (NUL and runner.log): a process
        # created by WMI has none, and its worker processes and subprocesses then fail
        inner = f'cmd /c ""{py}" -m data.p4_scan supervise {args} >> "{log}" 2>&1 < NUL"'
        ps = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine="
              + "'" + inner.replace("'", "''") + "'; CurrentDirectory='" + str(REPO) + "'}; "
              "Write-Output ('pid=' + $r.ProcessId + ' rc=' + $r.ReturnValue)")
        import base64
        enc = base64.b64encode(ps.encode("utf-16-le")).decode("ascii")
        p = subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", enc], capture_output=True, text=True)
        print((p.stdout + p.stderr).strip())
        return p.returncode
    cmd = f'cd "{REPO}" && nohup setsid "{py}" -m data.p4_scan supervise {args} >> "{log}" 2>&1 &'
    return subprocess.call(cmd, shell=True)


def status_report(out: Path) -> str:
    lines = []
    pidf = out / "runner.pid"
    pid = pidf.read_text().strip() if pidf.is_file() else None
    alive = False
    if pid:
        try:
            import psutil
            alive = psutil.pid_exists(int(pid))
        except ImportError:
            alive = True
    lines.append(f"runner: {'running, pid ' + pid if alive else 'not running'}")
    spf = out / "supervisor.pid"
    spid = spf.read_text().strip() if spf.is_file() else None
    if spid:
        try:
            import psutil
            s_alive = psutil.pid_exists(int(spid))
        except ImportError:
            s_alive = True
        lines.append(f"supervisor: {'running, pid ' + spid if s_alive else 'not running'}")
    for flag, what in (("HOLD", "stop held (task will not relaunch until `schedule` or `start`)"),
                       ("DONE", "scan set complete")):
        if (out / flag).exists():
            lines.append(f"{flag}: {what}")
    prog = out / "progress.log"
    if prog.is_file():
        lines += prog.read_text(encoding="utf-8").splitlines()[-5:]
    return "\n".join(lines)


def main(argv=None) -> int:
    from data.p4_corpus import SCAN_SET_PATH
    ap = argparse.ArgumentParser(prog="python -m data.p4_scan")
    ap.add_argument("cmd", choices=("run", "start", "supervise", "status", "stop", "schedule", "task-run",
                                    "unschedule"))
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--corpus", type=Path, default=CORPUS)
    ap.add_argument("--scan-set", type=Path, action="append", help="scan-set file(s); default the committed one")
    ap.add_argument("--limit", type=int, help="only the first N scan-set rows (tests / trials)")
    ap.add_argument("--chunk", type=int, default=CHUNK)
    ap.add_argument("--log", type=Path, help="append stdout / stderr to this file (detached runs)")
    a = ap.parse_args(argv)
    if a.cmd == "status":
        print(status_report(a.out))
        print(task_info())
        return 0
    if a.cmd == "stop":
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "STOP").write_text(_stamp(), encoding="utf-8")
        (a.out / "HOLD").write_text(_stamp(), encoding="utf-8")   # the scheduled task does not relaunch
        print(f"stop requested ({a.out / 'STOP'}): no new sources; in-flight ones finish (at most {BUDGET_S} s)")
        return 0
    fwd_all = [x for x in (argv if argv is not None else sys.argv[1:]) if x not in (a.cmd,)]
    if a.cmd == "start":
        (a.out / "HOLD").unlink(missing_ok=True)
        return start_detached(fwd_all, a.out)
    if a.cmd == "schedule":
        return schedule_task(fwd_all, a.out)
    if a.cmd == "unschedule":
        rc, text = _powershell(f"Unregister-ScheduledTask -TaskName '{TASK_NAME}' -Confirm:$false; 'removed {TASK_NAME}'")
        print(text)
        return rc
    if a.cmd == "task-run":
        print(f"{_stamp()} task-run pid={os.getpid()} {fwd_all}", flush=True)
        return task_run(fwd_all, a.out)
    if a.cmd == "supervise":
        fwd = [x for x in (argv if argv is not None else sys.argv[1:]) if x != "supervise"]
        print(f"{_stamp()} supervisor start pid={os.getpid()} {fwd}", flush=True)
        return supervise([sys.executable, "-m", "data.p4_scan", "run", *fwd], a.out)
    if a.log:
        fh = open(a.log, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = fh
    scan_sets = a.scan_set or [SCAN_SET_PATH]
    print(f"{_stamp()} run start {vars(a)}", flush=True)
    res = run(a.out, a.corpus, scan_sets, a.workers, a.limit, a.chunk)
    print(json.dumps(res, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
