"""Readers for recorded pipeline runs (artifacts/<run_id>/) and the replay reconstruction."""

from __future__ import annotations

import datetime as _dt
import glob
import json
import os
import re
import subprocess
import threading
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import config as C
from .readers import Ctx, load_json

VERDICTS = ("CONFIRMED", "UNCONFIRMED", "VERIFIED_NEGATIVE_SCOPE")
TRY_RE = re.compile(r"^(?P<job>.+)\.t(?P<n>\d+)$")


def parse_ts(value: Optional[str]) -> Optional[_dt.datetime]:
    if not value:
        return None
    try:
        d = _dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=_dt.timezone.utc)


def run_dir(run_id: str) -> Optional[Path]:
    if not C.safe_id(run_id):
        return None
    d = C.artifacts_root() / run_id
    return d if d.is_dir() else None


def _safe_json(p: Path) -> Any:
    try:
        return load_json(p)
    except (OSError, ValueError):
        return None


def _report(d: Path) -> Optional[Dict[str, Any]]:
    r = _safe_json(d / "report.json")
    return r if isinstance(r, dict) and isinstance(r.get("rows"), list) else None


def verdict_counts(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    """Counted from report rows. A row without a verdict is counted under no_verdict (unknown), never as a
    negative."""
    out: Dict[str, int] = {}
    for row in rows:
        v = (row.get("outcome") or {}).get("verdict")
        key = v if v in VERDICTS else "no_verdict"
        out[key] = out.get(key, 0) + 1
    return out


def summary(d: Path) -> Optional[Dict[str, Any]]:
    rep = _report(d)
    events = d / "console-events.jsonl"
    if rep is None and not events.is_file():
        return None
    req = _safe_json(d / "console-request.json") if (d / "console-request.json").is_file() else None
    stub = req.get("stub") if isinstance(req, dict) else None   # None: not a console run (no request record)
    if rep is None:
        req = req or {}
        return {"run_id": d.name, "written_at": req.get("requested_at"), "contract_path": req.get("contract_path"),
                "contract_sha256": None, "model": req.get("model"), "provider": req.get("provider"),
                "verdict_counts": None, "stage_ms_total": None, "has_report": False, "console": True,
                "findings": None, "stage_status": None, "stub": stub,
                "interrupted": (d / "console-interrupted.json").is_file()}
    c = rep.get("contract") or {}
    sid = c.get("source_id") or ""
    stages = rep.get("stages") or []
    ms = [s.get("ms") for s in stages if isinstance(s.get("ms"), (int, float))]
    prov = rep.get("provider") or {}
    return {"run_id": rep.get("run_id") or d.name, "written_at": rep.get("written_at"),
            "contract_path": c.get("path"), "contract_sha256": sid.split(":", 1)[1] if ":" in sid else (sid or None),
            "model": prov.get("model_id"), "provider": prov.get("provider"),
            "verdict_counts": verdict_counts(rep["rows"]), "stage_ms_total": sum(ms) if ms else None,
            "has_report": True, "console": events.is_file(), "findings": rep.get("findings"),
            "stage_status": {s.get("stage"): s.get("status") for s in stages}, "stub": stub,
            "interrupted": (d / "console-interrupted.json").is_file()}


def list_runs() -> List[Dict[str, Any]]:
    root = C.artifacts_root()
    out = []
    for d in root.iterdir() if root.is_dir() else []:
        if not d.is_dir() or not C.safe_id(d.name):
            continue
        s = summary(d)
        if s is None:
            continue
        s["_mtime"] = max((p.stat().st_mtime for p in (d / "report.json", d / "console-events.jsonl")
                           if p.is_file()), default=0.0)
        out.append(s)

    def key(s):
        t = parse_ts(s.get("written_at"))
        return t.timestamp() if t else s["_mtime"]
    out.sort(key=key, reverse=True)
    for s in out:
        s.pop("_mtime", None)
    return out


def latest_real_run(all_runs: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Figures of the newest run with a report that was not started with the stub pipeline: tested findings
    (attempts) and their verdicts counted from report rows, and the registry check (the console check in
    report/registry-verify.json if one exists, else the run's recorded report/verification.json)."""
    for s in all_runs:
        if not s.get("has_report") or s.get("stub") is True:
            continue
        d = run_dir(s["run_id"])
        rep = _report(d) if d is not None else None
        if rep is None:
            continue
        tested = [r for r in rep["rows"] if r.get("job_id")]
        verdicts: Dict[str, int] = {}
        for r in tested:
            o = r.get("outcome") or {}
            key = o.get("verdict") if o.get("verdict") in VERDICTS else (o.get("execution_status") or "no_verdict")
            verdicts[key] = verdicts.get(key, 0) + 1
        ev = next((x for x in rep.get("stages") or [] if x.get("stage") == "evidence"), {})
        cv = registry_verify_result(d)
        rec = _safe_json(d / "report" / "verification.json")
        if cv is not None:
            reg = {"ok": cv.get("ok"), "records": len(cv.get("records") or []), "checked_at": cv.get("verified_at"),
                   "source": "report/registry-verify.json"}
        elif isinstance(rec, dict):
            reg = {"ok": rec.get("ok"), "records": len(rec.get("records") or []), "checked_at": None,
                   "source": "report/verification.json"}
        else:
            reg = {"ok": ev.get("registry_ok"), "records": ev.get("records"), "checked_at": None,
                   "source": "report.json#stages.evidence"}
        return {"run_id": s["run_id"], "written_at": s.get("written_at"), "findings": rep.get("findings"),
                "attempts": len(tested), "tries": (rep.get("jobs") or {}).get("resources", {}).get("tries"),
                "verdicts": verdicts, "registry": reg}
    return None


def detail(run_id: str) -> Optional[Dict[str, Any]]:
    d = run_dir(run_id)
    if d is None:
        return None
    ctx = Ctx()
    req = ctx.load(d / "console-request.json") if (d / "console-request.json").is_file() else None
    stub = req.get("stub") if isinstance(req, dict) else None
    rep = ctx.load(d / "report.json")
    if rep is None:
        return ctx.wrap({"run_id": run_id, "report": None, "stages": [], "has_report": False, "stub": stub})
    t0 = None
    stages = []
    for s in rep.get("stages") or []:
        st = parse_ts(s.get("started_at"))
        if t0 is None and st is not None:
            t0 = st
        stages.append({"stage": s.get("stage"), "status": s.get("status"), "ms": s.get("ms"),
                       "started_at": s.get("started_at"), "note": s.get("note"), "error": s.get("error"),
                       "detail": stage_detail(s),
                       "offset_ms": int((st - t0).total_seconds() * 1000) if st and t0 else None})
    return ctx.wrap({"run_id": run_id, "report": rep, "stages": stages, "has_report": True, "stub": stub})


def report_md(run_id: str) -> Optional[str]:
    """Text of the run's report.md, or None when the run or the file is absent (not available)."""
    d = run_dir(run_id)
    if d is None or not (d / "report.md").is_file():
        return None
    return (d / "report.md").read_text(encoding="utf-8", errors="replace")


# ------------------------------------------------------------------------------------------- source

def _resolve_contract(path: str) -> Optional[Path]:
    """Only .sol files inside the repo, the code checkout or the artifacts root are served."""
    if not path or not str(path).lower().endswith(".sol"):
        return None
    p = Path(path)
    cands = [p] if p.is_absolute() else [C.repo_root() / p, C.CODE_ROOT / p]
    roots = (C.repo_root(), C.artifacts_root(), C.CODE_ROOT)
    for c in cands:
        try:
            r = c.resolve()
        except OSError:
            continue
        if r.is_file() and any(r.is_relative_to(x) for x in roots):
            return r
    return None


def source(run_id: str) -> Optional[Dict[str, Any]]:
    d = run_dir(run_id)
    if d is None:
        return None
    ctx = Ctx()
    rep = ctx.load(d / "report.json")
    c = (rep or {}).get("contract") or {}
    path = c.get("path")
    if path is None:
        req = _safe_json(d / "console-request.json") or {}
        path = req.get("contract_path")
    resolved = _resolve_contract(path) if path else None
    text = None
    if resolved is None:
        ctx.add_missing(str(path) if path else C.show(d / "report.json") + "#contract.path")
    else:
        text = resolved.read_text(encoding="utf-8", errors="replace")
        ctx.sources.append(C.show(resolved))
    findings = []
    internal = ctx.load(d / "scan" / "findings.json") if (d / "scan" / "findings.json").is_file() else None
    for f in internal or []:
        loc = f.get("location") or {}
        lines = [x for x in (loc.get("lines") or []) if isinstance(x, int)]
        sc = f.get("scanner") or {}
        findings.append({"finding_id": f.get("finding_id"), "category": f.get("category"), "check": sc.get("check"),
                         "scanner": sc.get("name"), "impact": sc.get("impact"), "function": loc.get("function"),
                         "contract": loc.get("contract"), "path": loc.get("path"),
                         "lines": [min(lines), max(lines)] if lines else None})
    sid = c.get("source_id") or ""
    return ctx.wrap({"run_id": run_id, "path": path, "text": text, "solc": c.get("solc"),
                     "sha256": sid.split(":", 1)[1] if ":" in sid else None, "findings": findings})


# ------------------------------------------------------------------------------------------- attempts

def _proposal(d: Path, job_id: Optional[str], n: Optional[int], attempt_id: str, ctx: Ctx) -> Optional[Dict[str, Any]]:
    cands = []
    if job_id and n is not None:
        cands.append(d / "agent" / job_id / f"t{n}" / "proposal" / "proposal.json")
    cands.append(d / "verification" / attempt_id / "inputs" / "proposal" / "proposal.json")
    for p in cands:
        if p.is_file():
            return ctx.load(p)
    return None


def attempts(run_id: str) -> Optional[Dict[str, Any]]:
    d = run_dir(run_id)
    if d is None:
        return None
    ctx = Ctx()
    out = []
    seen = set()
    for jp in sorted(glob.glob(str(d / "jobs" / "*.json"))):
        job = ctx.load(Path(jp)) or {}
        jid = job.get("job_id") or Path(jp).stem
        for t in job.get("tries") or []:
            aid = t.get("attempt_id")
            n = t.get("n")
            rp = d / "verification" / str(aid) / "attempt_result.json"
            res = ctx.load(rp) if aid and C.safe_id(aid) and rp.is_file() else None
            prop = _proposal(d, jid, n, aid, ctx) if aid and C.safe_id(aid) else None
            out.append(_attempt_row(jid, n, aid, t, res, prop, d))
            seen.add(aid)
    # attempts on disk without a job record yet (e.g. a run still in progress)
    for ap in sorted(glob.glob(str(d / "verification" / "*" / "attempt_result.json"))):
        aid = Path(ap).parent.name
        if aid in seen:
            continue
        res = ctx.load(Path(ap)) or {}
        m = TRY_RE.match(aid)
        jid, n = (m.group("job"), int(m.group("n"))) if m else (None, None)
        out.append(_attempt_row(jid, n, aid, {}, res, _proposal(d, jid, n, aid, ctx), d))
    return ctx.wrap({"run_id": run_id, "attempts": out})


def _attempt_row(jid, n, aid, t, res, prop, d: Path) -> Dict[str, Any]:
    res = res or {}
    ref = res.get("evidence_manifest_ref") or {}
    return {"job_id": jid, "try": n, "attempt_id": aid,
            "verdict": res.get("verdict", t.get("verdict")),
            "execution_status": res.get("execution_status", t.get("execution_status")),
            "reason_code": res.get("reason_code", t.get("reason_code")),
            "label": t.get("label"), "feedback": t.get("feedback"),
            "ms": (res.get("resources") or {}).get("wall_time_ms"), "verifier_ms": t.get("verifier_ms"),
            "prompt_tokens": t.get("prompt_tokens"), "completion_tokens": t.get("completion_tokens"),
            "oracle_id": res.get("oracle_id"),
            "manifest_sha256": ref.get("sha256"), "manifest_valid_at_write": ref.get("valid"),
            "has_manifest": bool(aid) and (d / "verification" / str(aid) / "manifest.json").is_file(),
            "property_id": (prop or {}).get("property_id"), "proposal_author": (prop or {}).get("author"),
            "proposal_description": (prop or {}).get("description"),
            "proposal_steps": (prop or {}).get("steps") or [],
            "replays": _replays(d, aid)}


def _replays(d: Path, aid: Optional[str]) -> Optional[Dict[str, Any]]:
    """The two fresh replays as recorded in verification/<attempt>/replay_comparison.json (copied, not
    recomputed): observation digests, digests_match, violated, evidence_complete. None when not recorded."""
    if not aid or not C.safe_id(str(aid)):
        return None
    rc = _safe_json(d / "verification" / str(aid) / "replay_comparison.json")
    if not isinstance(rc, dict):
        return None
    return {k: rc.get(k) for k in ("observation_digests", "digests_match", "violated", "evidence_complete",
                                   "attribution_ok")}


def manifest(run_id: str, attempt_id: str) -> Optional[Dict[str, Any]]:
    d = run_dir(run_id)
    if d is None or not C.safe_id(attempt_id):
        return None
    p = d / "verification" / attempt_id / "manifest.json"
    if not p.is_file():
        return None
    return load_json(p)


def registry(run_id: str) -> Optional[Dict[str, Any]]:
    d = run_dir(run_id)
    if d is None:
        return None
    ctx = Ctx()
    com = ctx.load(d / "report" / "commitments.json")
    ver = ctx.load(d / "report" / "verification.json")
    by_rec = {r.get("record_id"): r for r in (ver or {}).get("records") or []}
    records = []
    for c in com or []:
        v = by_rec.get(c.get("record_id")) or {}
        records.append({"record_id": c.get("record_id"), "finding_id": c.get("finding_id"), "block": c.get("block"),
                        "report_hash": c.get("report_hash"), "manifest_sha256": c.get("manifest_sha256"),
                        "target_id": c.get("target_id"), "tx": c.get("tx"), "registry": c.get("registry"),
                        "issuer": c.get("issuer"), "supersedes": c.get("supersedes"),
                        "ok": ver.get("ok") if isinstance(ver, dict) else None,
                        "bundle_valid": v.get("bundle_valid"), "revoked": v.get("revoked"),
                        "superseded_by": v.get("superseded_by")})
    rv = ctx.load(d / "report" / REGISTRY_VERIFY_FILE) if (d / "report" / REGISTRY_VERIFY_FILE).is_file() else None
    return ctx.wrap({"run_id": run_id, "records": records, "commitments": com, "verification": ver,
                     "console_verify": rv if isinstance(rv, dict) else None})


# ------------------------------------------------------------------------------------------- real checks

_VERIFY_LOCK = threading.Lock()
REGISTRY_VERIFY_FILE = "registry-verify.json"


def verify_registry(run_id: str, timeout_s: float = 300.0) -> Optional[Dict[str, Any]]:
    """Runs `python -m agent.report verify` (the verify_run the pipeline's evidence stage calls). It re-derives
    every hash, re-validates each evidence bundle and reads the run's local registry (anvil state).

    The command writes report/verification.json; the run's recorded file is restored byte for byte afterwards
    (or removed if the run had none), and this check's result goes to report/registry-verify.json with a
    timestamp."""
    d = run_dir(run_id)
    if d is None:
        return None
    cmd = [sys.executable, "-m", "agent.report", "verify", "--run-id", run_id,
           "--artifacts-root", str(C.artifacts_root()), "--registry-dir", str(d / "registry")]
    recorded = d / "report" / "verification.json"
    with _VERIFY_LOCK:
        before = recorded.read_bytes() if recorded.is_file() else None
        try:
            res = _run_check(cmd, timeout_s, parse_json=True)
        finally:
            if before is None:
                if recorded.is_file():
                    recorded.unlink()
            elif not recorded.is_file() or recorded.read_bytes() != before:
                recorded.write_bytes(before)
    res["verified_at"] = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    out = d / "report" / REGISTRY_VERIFY_FILE
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    res["written_to"] = C.show(out)
    return res


def registry_verify_result(d: Path) -> Optional[Dict[str, Any]]:
    """The newest console registry check of a run (report/registry-verify.json), or None."""
    r = _safe_json(d / "report" / REGISTRY_VERIFY_FILE)
    return r if isinstance(r, dict) else None


def validate_manifest(run_id: str, attempt_id: str, timeout_s: float = 120.0) -> Optional[Dict[str, Any]]:
    """Runs `python -m evidence.validate <attempt_dir>` (independent manifest validator, read-only)."""
    d = run_dir(run_id)
    if d is None or not C.safe_id(attempt_id) or not (d / "verification" / attempt_id).is_dir():
        return None
    cmd = [sys.executable, "-m", "evidence.validate", str(d / "verification" / attempt_id)]
    res = _run_check(cmd, timeout_s, parse_json=False)
    lines = res["output"].splitlines()
    res["problems"] = [ln.strip()[2:] for ln in lines if ln.strip().startswith("- ")]
    first = next((ln.strip() for ln in lines if ln.strip()), "")
    res["ok"] = True if (res["exit_code"] == 0 and first == "VALID") else (False if first == "INVALID" else None)
    return res


def _run_check(cmd: List[str], timeout_s: float, *, parse_json: bool) -> Dict[str, Any]:
    started = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    base = {"command": " ".join(["python"] + cmd[1:]), "started_at": started, "records": [], "problems": []}
    try:
        cp = subprocess.run(cmd, cwd=str(C.CODE_ROOT), env=C.child_env(), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=timeout_s, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {**base, "ok": None, "exit_code": None, "status": "timeout",
                "output": f"timed out after {timeout_s} s (unknown, not a failed check)"}
    out = (cp.stdout or "") + (("\n" + cp.stderr) if (cp.stderr or "").strip() else "")
    res: Dict[str, Any] = {**base, "exit_code": cp.returncode, "status": "completed", "output": out.strip()}
    if parse_json:
        try:
            body = json.loads(cp.stdout)
            res.update(ok=body.get("ok"), records=body.get("records") or [], problems=body.get("problems") or [])
        except ValueError:
            # no JSON: the command failed before producing a result -> unknown, not a failed verification
            res["ok"] = None
    return res


# ------------------------------------------------------------------------------------------- replay

def _iso(t: _dt.datetime) -> str:
    return t.astimezone(_dt.timezone.utc).isoformat(timespec="milliseconds")


DETAIL_KEYS = ("findings", "scanner_status", "records", "registry_ok", "jobs", "llm_calls", "tokens", "verifier_ms",
               "model", "warmed", "agent_ms_excl_verifier")


def stage_detail(rec: Dict[str, Any]) -> Dict[str, Any]:
    out = {k: rec.get(k) for k in DETAIL_KEYS if k in rec}
    rk = rec.get("ranker")
    if isinstance(rk, dict):
        out["ranker"] = {"kind": rk.get("kind"), "model_id": rk.get("model_id")}
    return out


def _merge(stage_events: List[Dict[str, Any]], attempt_events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Stage events are already in order. Each attempt goes before the first stage event later than it, but
    inside the agent stage (after its running event, not after its final event)."""
    out = list(stage_events)
    for a in sorted(attempt_events, key=lambda e: e["offset_ms"]):
        idx = [i for i, e in enumerate(out) if e["type"] == "stage" and e.get("stage") == "agent"]
        pos = next((i for i, e in enumerate(out) if e["type"] == "stage" and e["offset_ms"] > a["offset_ms"]),
                   len(out))
        if len(idx) == 2:
            pos = min(max(pos, idx[0] + 1), idx[1])
        out.insert(pos, a)
    return out


def replay(run_id: str) -> Optional[Dict[str, Any]]:
    """Event list of a recorded run, same schema as the live stream, with offset_ms from the run start.

    A run started from the console returns its recorded console-events.jsonl as is. Otherwise the events are
    rebuilt from report.json: stage start = max(started_at - run start, end of the previous stage) (started_at
    has 1 s resolution, ms is exact), stage end = start + ms. Attempts are placed at their attempt_result.json
    modification time, clamped into the agent stage window (time_source says which)."""
    d = run_dir(run_id)
    if d is None:
        return None
    ctx = Ctx()
    ev_path = d / "console-events.jsonl"
    if ev_path.is_file():
        ctx.sources.append(C.show(ev_path))
        events = _with_file_attempts(d, read_events(ev_path), ctx)
        if not any(e.get("type") == "done" for e in events) and (d / "console-interrupted.json").is_file():
            from .audit import interrupted_events   # process gone without a done event: unfinished stages unknown
            ctx.sources.append(C.show(d / "console-interrupted.json"))
            last = max((e.get("offset_ms") or 0 for e in events), default=0)
            events += [{**e, "offset_ms": last} for e in interrupted_events(run_id)]
        return ctx.wrap({"run_id": run_id, "timing_source": "console-events.jsonl", "events": events})
    rep = ctx.load(d / "report.json")
    if rep is None:
        return ctx.wrap({"run_id": run_id, "timing_source": None, "events": []})
    stages = rep.get("stages") or []
    t0 = next((parse_ts(s.get("started_at")) for s in stages if parse_ts(s.get("started_at"))), None)
    if t0 is None:
        ctx.add_missing(C.show(d / "report.json") + "#stages[].started_at")
        return ctx.wrap({"run_id": run_id, "timing_source": None, "events": []})
    events: List[Dict[str, Any]] = []
    prev_end = 0
    agent_window = None
    for s in stages:
        st = parse_ts(s.get("started_at"))
        start = max(int((st - t0).total_seconds() * 1000) if st else prev_end, prev_end)
        end = start + int(s.get("ms") or 0)
        if s.get("status") != "skipped":   # as in the live stream: a skipped stage never ran
            events.append({"type": "stage", "stage": s.get("stage"), "status": "running", "offset_ms": start,
                           "t": _iso(t0 + _dt.timedelta(milliseconds=start))})
        events.append({"type": "stage", "stage": s.get("stage"), "status": s.get("status"), "ms": s.get("ms"),
                       "note": s.get("note"), "error": s.get("error"), "detail": stage_detail(s),
                       "offset_ms": end, "t": _iso(t0 + _dt.timedelta(milliseconds=end))})
        if s.get("stage") == "agent":
            agent_window = (start, end)
        prev_end = end
    attempt_events: List[Dict[str, Any]] = []
    for ap in sorted(glob.glob(str(d / "verification" / "*" / "attempt_result.json"))):
        res = ctx.load(Path(ap)) or {}
        aid = res.get("attempt_id") or Path(ap).parent.name
        m = TRY_RE.match(aid)
        mt = _dt.datetime.fromtimestamp(os.path.getmtime(ap), _dt.timezone.utc)
        off = int((mt - t0).total_seconds() * 1000)
        src = "attempt_result.json modification time"
        if agent_window and not (agent_window[0] <= off <= agent_window[1]):
            off = agent_window[1]
            src = "agent stage end (file time outside the agent stage window)"
        attempt_events.append({"type": "attempt", "job_id": m.group("job") if m else None, "attempt_id": aid,
                               "try": int(m.group("n")) if m else None, "verdict": res.get("verdict"),
                               "execution_status": res.get("execution_status"),
                               "reason_code": res.get("reason_code"), "offset_ms": off, "time_source": src,
                               "t": _iso(t0 + _dt.timedelta(milliseconds=off))})
    events = _merge(events, attempt_events)
    ok = all(s.get("status") in ("ok", "skipped") for s in stages)
    events.append({"type": "done", "run_id": run_id, "exit_code": 0 if ok else 1, "offset_ms": prev_end,
                   "derived": "exit code derived from the stage statuses (pipeline.run main rule)",
                   "t": _iso(t0 + _dt.timedelta(milliseconds=prev_end))})
    return ctx.wrap({"run_id": run_id, "timing_source": "report.json stages (started_at + ms)", "events": events})


def _with_file_attempts(d: Path, events: List[Dict[str, Any]], ctx: Ctx) -> List[Dict[str, Any]]:
    """The live stream sends attempts from verification/*/attempt_result.json; console-events.jsonl holds only the
    runner's events. Attempts not in the file are added at their file time (offset from the first event)."""
    have = {e.get("attempt_id") for e in events if e.get("type") == "attempt"}
    first = next((e for e in events if e.get("t")), None)
    t0 = parse_ts(first.get("t")) if first else None
    if t0 is None:
        return events
    base = int(first.get("offset_ms") or 0)
    extra = []
    for ap in sorted(glob.glob(str(d / "verification" / "*" / "attempt_result.json"))):
        name = Path(ap).parent.name
        if name in have:
            continue
        res = ctx.load(Path(ap)) or {}
        aid = res.get("attempt_id") or name
        if aid in have:
            continue
        m = TRY_RE.match(aid)
        mt = _dt.datetime.fromtimestamp(os.path.getmtime(ap), _dt.timezone.utc)
        off = max(0, int((mt - t0).total_seconds() * 1000) + base)
        extra.append({"type": "attempt", "job_id": m.group("job") if m else None, "attempt_id": aid,
                      "try": int(m.group("n")) if m else None, "verdict": res.get("verdict"),
                      "execution_status": res.get("execution_status"), "reason_code": res.get("reason_code"),
                      "offset_ms": off, "time_source": "attempt_result.json modification time", "t": _iso(mt)})
    if not extra:
        return events
    out = list(events)
    for a in sorted(extra, key=lambda e: e["offset_ms"]):
        pos = next((i for i, e in enumerate(out) if e.get("type") == "done"
                    or (isinstance(e.get("offset_ms"), (int, float)) and e["offset_ms"] > a["offset_ms"])), len(out))
        out.insert(pos, a)
    return out


def read_events(path: Path, start: int = 0) -> List[Dict[str, Any]]:
    out = []
    try:
        data = path.read_bytes()[start:]
    except OSError:
        return out
    for line in data.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


ZIP_MAX_FILE = 20 * 1024 * 1024


def evidence_zip(run_id: str) -> Optional[bytes]:
    """Zip of the run directory as written by the pipeline (report, jobs, agent tries, verifier evidence,
    registry). Files over ZIP_MAX_FILE are left out and listed in ZIP_SKIPPED.txt."""
    import io
    import zipfile
    d = run_dir(run_id)
    if d is None:
        return None
    buf = io.BytesIO()
    skipped = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(d.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(d).as_posix()
            if f.stat().st_size > ZIP_MAX_FILE:
                skipped.append(f"{rel}\t{f.stat().st_size} bytes")
                continue
            zf.write(f, f"{run_id}/{rel}")
        if skipped:
            zf.writestr(f"{run_id}/ZIP_SKIPPED.txt", "files over the size limit, not included:\n" + "\n".join(skipped) + "\n")
    return buf.getvalue()


def stage_estimates(model: Optional[str]) -> Dict[str, Any]:
    """Expected stage time: per stage, the median recorded ms over finished console runs (not stub runs) with the
    same model. An estimate from n past runs, never a measurement of the current run; n is reported per stage."""
    import statistics
    root = C.artifacts_root()
    used: List[str] = []
    per: Dict[str, List[float]] = {}
    for s in list_runs():
        if not s.get("console") or s.get("stub") is not False or not s.get("has_report"):
            continue
        if model and s.get("model") != model:
            continue
        rep = _report(root / s["run_id"])
        if rep is None:
            continue
        used.append(s["run_id"])
        for st in rep.get("stages") or []:
            if st.get("status") == "ok" and isinstance(st.get("ms"), (int, float)):
                per.setdefault(st.get("stage"), []).append(float(st["ms"]))
    return {"model": model, "n": len(used), "runs": used,
            "stages": {k: {"median_ms": int(statistics.median(v)), "n": len(v)} for k, v in per.items()},
            "note": "median of recorded console runs with the same model (stub runs excluded); an estimate, "
                    "not a measurement", "sources": [C.show(root / r / "report.json") for r in used], "missing": []}
