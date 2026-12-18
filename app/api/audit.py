"""Live audit runs: demo contract list, model choices, background child process and the SSE event stream."""

from __future__ import annotations

import asyncio
import datetime as _dt
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional

from . import config as C
from .readers import ACCEPTED_REVIEW, Ctx, load_json
from .runs import TRY_RE, read_events

MAX_SOURCE_BYTES = 200 * 1024
PROCS: Dict[str, subprocess.Popen] = {}
KEEPALIVE_S = 10.0
POLL_S = 0.25
IDLE_LIMIT_S = float(os.environ.get("AMASCA_CONSOLE_IDLE_LIMIT_S", "7200"))
MODEL_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,100}$")


class InputError(ValueError):
    pass


# ------------------------------------------------------------------------------------------- demo contracts

def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _leading_comment(p: Path) -> Optional[str]:
    lines = []
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        s = ln.strip()
        if s.startswith("//"):
            lines.append(s.lstrip("/").strip())
        elif s:
            break
    return " ".join(lines) or None


def demo_contracts(ctx: Optional[Ctx] = None) -> List[Dict[str, Any]]:
    """Accepted cases (review status AUTO_VALIDATED / REVIEWED), faulty and patched fixture, plus docs/demo/*.sol.
    expected_note is copied from case.json (description, review) and the case manifest's reference trigger
    outcome, or from the demo file's leading comment."""
    ctx = ctx or Ctx()
    cd = C.cases_dir()
    man = ctx.load(cd / "manifest.json") if (cd / "manifest.json").is_file() else None
    ref = {c.get("case_id"): c for c in (man or {}).get("cases") or []}
    man_run = (man or {}).get("run_id")
    from .readers import reference_rerun
    rr = reference_rerun(ctx)
    out: List[Dict[str, Any]] = []
    for cp in sorted(glob.glob(str(cd / "*" / "case.json"))):
        try:
            case = load_json(Path(cp))
        except (OSError, ValueError):
            continue
        st = (case.get("review") or {}).get("status")
        if st not in ACCEPTED_REVIEW:
            continue
        cid = case.get("case_id") or Path(cp).parent.name
        for side in ("faulty", "patched"):
            sol = Path(cp).parent / f"{side}.sol"
            if not sol.is_file():
                continue
            o = ((ref.get(cid) or {}).get("reference_outcome") or {}).get(side) or {}
            when = f" (case manifest run {man_run}, recorded before review)" if man_run else ""
            ref_txt = (f"Reference trigger on the {side} fixture{when}: "
                       + (f"{o.get('verdict')} / {o.get('reason_code')}" if o.get("verdict")
                          else f"no verdict ({o.get('execution_status')} / {o.get('reason_code')})"
                          if o else "not recorded"))
            out.append({"id": f"{cid}.{side}", "label": f"{cid} ({side} fixture)", "case_id": cid, "side": side,
                        "class": case.get("class"), "review_status": st,
                        "path": sol.relative_to(C.repo_root()).as_posix(), "sha256": _sha256(sol),
                        "bytes": sol.stat().st_size,
                        "description": case.get("description"),
                        "reference_rerun": _rerun_side(rr, cid, side),
                        "earlier_run": None if not man_run else {
                            "run_id": man_run, "verdict": o.get("verdict"),
                            "execution_status": o.get("execution_status"), "reason_code": o.get("reason_code")},
                        "expected_note": f"{case.get('description')}. Case review: {st}. {ref_txt}."})
    for sol in sorted((C.repo_root() / "docs" / "demo").glob("*.sol")):
        out.append({"id": f"demo-{sol.stem}", "label": f"{sol.stem} (docs/demo)", "case_id": None, "side": None,
                    "class": None, "review_status": None,
                    "path": sol.relative_to(C.repo_root()).as_posix(), "sha256": _sha256(sol),
                    "bytes": sol.stat().st_size, "expected_note": _leading_comment(sol)})
    # sb-multiowned first (the main demo case), otherwise as listed
    out.sort(key=lambda d: (0 if d.get("case_id") == "sb-multiowned" else 1 if d["case_id"] is None else 2))
    return out


def _rerun_side(rr: Optional[Dict[str, Any]], case_id: str, side: str) -> Optional[Dict[str, Any]]:
    """This fixture's outcome in the newest reference re-run (same source as /api/verification):
    {run_id, in_rerun, targets, counts{verdict or execution_status: n}}. in_rerun false when the case / side
    is not in that re-run; None when no re-run file exists."""
    if rr is None:
        return None
    recs = (rr["by_case"].get(case_id) or {}).get(side) or []
    counts: Dict[str, int] = {}
    for r in recs:
        k = r.get("verdict") or r.get("execution_status") or "unknown"
        counts[k] = counts.get(k, 0) + 1
    return {"run_id": rr.get("run_id"), "in_rerun": bool(recs), "targets": len(recs), "counts": counts,
            "target_names": [r.get("target") for r in recs]}


def models_available() -> Dict[str, Any]:
    """Provider / model choices read from pipeline.run (its argument parser and default), plus the models
    recorded in past run reports. No claim is made about what is installed locally."""
    from pipeline import run as R
    providers = []
    for act in R.build_parser()._actions:
        if act.dest == "provider":
            providers = list(act.choices or [])
            default_provider = act.default
    seen: Dict[str, set] = {}
    root = C.artifacts_root()
    for p in glob.glob(str(root / "*" / "report.json")):
        try:
            prov = (load_json(Path(p)) or {}).get("provider") or {}
        except (OSError, ValueError):
            continue
        if prov.get("provider") and prov.get("model_id"):
            seen.setdefault(prov["provider"], set()).add(prov["model_id"])
    return {"providers": providers, "default_provider": default_provider,
            "default_models": {"ollama": R.DEFAULT_OLLAMA_MODEL},
            "models_seen_in_runs": {k: sorted(v) for k, v in sorted(seen.items())},
            "top_k_default": next((a.default for a in R.build_parser()._actions if a.dest == "top_k"), None),
            "availability": None,
            "note": "choices come from pipeline.run; whether a model is installed is not checked here",
            "sources": ["pipeline/run.py", C.show(root / "*" / "report.json")], "missing": []}


# ------------------------------------------------------------------------------------------- start a run

def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (s[:16].strip("-") or "contract")


def new_run_id(hint: str) -> str:
    base = "console-" + _dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + _slug(hint)
    rid, n = base, 1
    while (C.artifacts_root() / rid).exists():
        n += 1
        rid = f"{base}-{n}"
    return rid


class PreflightError(RuntimeError):
    """A service the real pipeline needs is not available; nothing was started."""

    def __init__(self, missing: List[Dict[str, str]]):
        super().__init__("; ".join(f"{m['component']}: {m['detail']}" for m in missing))
        self.missing = missing


def _ollama_host() -> str:
    return (os.environ.get("OLLAMA_HOST", "").strip() or "http://localhost:11434").rstrip("/")


def check_ollama(model: str, timeout_s: float = 4.0) -> Optional[str]:
    """None when the Ollama server answers and lists `model`, else why not."""
    import urllib.error
    import urllib.request
    host = _ollama_host()
    try:
        with urllib.request.urlopen(host + "/api/tags", timeout=timeout_s) as r:
            tags = json.loads(r.read().decode("utf-8", "replace"))
    except (OSError, ValueError, urllib.error.URLError) as exc:
        return f"Ollama is not reachable at {host} ({exc.__class__.__name__}); start Ollama"
    names = {m.get("name") for m in (tags.get("models") or []) if isinstance(m, dict)}
    if model not in names and f"{model}:latest" not in names:
        return f"model {model} is not installed in Ollama (ollama pull {model})"
    return None


def check_docker(timeout_s: float = 15.0) -> Optional[str]:
    """None when the Docker engine answers, else why not."""
    try:
        cp = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=timeout_s, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return "the docker command was not found; install and start Docker Desktop"
    except (OSError, subprocess.SubprocessError) as exc:
        return f"Docker did not answer ({exc.__class__.__name__}); start Docker Desktop"
    if cp.returncode != 0:
        return "the Docker engine is not running; start Docker Desktop"
    return None


def preflight(provider: str, model: Optional[str]) -> List[Dict[str, str]]:
    """Services a real run needs: Ollama (with the model) for provider ollama, and Docker unless
    AMASCA_ISOLATION=host. Skipped for stub runs (tests)."""
    if os.environ.get("AMASCA_CONSOLE_STUB") == "1":
        return []
    missing: List[Dict[str, str]] = []
    if provider == "ollama":
        from pipeline import run as R
        why = check_ollama(model or R.DEFAULT_OLLAMA_MODEL)
        if why:
            missing.append({"component": "Ollama", "detail": why})
    if os.environ.get("AMASCA_ISOLATION", "auto").strip().lower() != "host":
        why = check_docker()
        if why:
            missing.append({"component": "Docker", "detail": why})
    return missing


def check_foundry() -> Optional[str]:
    """None when forge and anvil are on the PATH the pipeline child gets (foundry bin added), else why not."""
    import shutil
    path = C.child_env().get("PATH")
    absent = [t for t in ("forge", "anvil") if shutil.which(t, path=path) is None]
    if absent:
        return " and ".join(absent) + " not found on PATH (install foundry; ~/.foundry/bin is added)"
    return None


def service_status(model: Optional[str] = None) -> Dict[str, Any]:
    """GET /api/preflight: the same checks as POST /api/audit, each {ok: true|false|null, detail}.
    ok null = not checked / not needed (unknown), never shown as a failure or a pass."""
    from concurrent.futures import ThreadPoolExecutor
    from pipeline import run as R
    model = model or R.DEFAULT_OLLAMA_MODEL
    host = _ollama_host()
    needs_docker = os.environ.get("AMASCA_ISOLATION", "auto").strip().lower() != "host"
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_o = ex.submit(check_ollama, model)
        f_d = ex.submit(check_docker) if needs_docker else None
        f_f = ex.submit(check_foundry)
        why_o, why_d, why_f = f_o.result(), (f_d.result() if f_d else None), f_f.result()
    return {
        "ollama": {"ok": why_o is None, "model": model, "host": host,
                   "detail": why_o or f"answers at {host}; model {model} is installed"},
        "docker": ({"ok": why_d is None, "detail": why_d or "Docker engine answers"} if needs_docker else
                   {"ok": None, "detail": "not checked: AMASCA_ISOLATION=host (runs without containers)"}),
        "foundry": {"ok": why_f is None, "detail": why_f or "forge and anvil found on PATH"},
        "checked_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "stub": os.environ.get("AMASCA_CONSOLE_STUB") == "1",
        "active_run_id": active_run(),
        "note": "same checks as POST /api/audit (foundry is checked here only); ok null = not checked",
        "sources": [host + "/api/tags", "docker info", "PATH (forge, anvil)"], "missing": []}


# run_id -> stub flag of runs started by this server process
RUN_STUB: Dict[str, bool] = {}
# runs being cancelled: the event stream waits for the cancelled / done events instead of reporting a crash
CANCELLING: set = set()


def active_run() -> Optional[str]:
    """The run id of a non-stub run started by this server that is still running, else None."""
    for rid, proc in list(PROCS.items()):
        if not RUN_STUB.get(rid, False) and proc.poll() is None:
            return rid
    return None


class ActiveRunError(RuntimeError):
    def __init__(self, run_id: str):
        super().__init__(f"run {run_id} is in progress")
        self.run_id = run_id


def _kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=60)
    else:
        import signal
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()


def cancel_run(run_id: str) -> Optional[Dict[str, Any]]:
    """Stop the child process tree of a console run started by this server, then append a `cancelled` event
    and a `done` event (exit_code null). Stages that had not finished stay without an outcome (unknown).
    None when the run is not known to this server; {cancelled: false, reason} when it had already finished."""
    proc = PROCS.get(run_id)
    d = C.artifacts_root() / run_id
    if proc is None or not d.is_dir():
        return None
    ev_path = d / "console-events.jsonl"
    if proc.poll() is not None:
        return {"run_id": run_id, "cancelled": False, "reason": f"the run had already ended (exit code "
                f"{proc.returncode})"}
    CANCELLING.add(run_id)
    try:
        return _cancel(run_id, proc, ev_path)
    finally:
        CANCELLING.discard(run_id)


def _cancel(run_id: str, proc: subprocess.Popen, ev_path: Path) -> Dict[str, Any]:
    _kill_tree(proc)
    first = read_events(ev_path)[:1] if ev_path.is_file() else []
    off = None
    if first and first[0].get("t"):
        try:
            start = _dt.datetime.fromisoformat(first[0]["t"]).timestamp()
            off = max(0, int((time.time() - start) * 1000) + int(first[0].get("offset_ms") or 0))
        except ValueError:
            off = None
    # the child may have written done itself just before it was stopped
    if any(e.get("type") == "done" for e in (read_events(ev_path) if ev_path.is_file() else [])):
        return {"run_id": run_id, "cancelled": False, "reason": "the run ended before it could be stopped"}
    unfinished = _unfinished_stages(ev_path)
    with open(ev_path, "a", encoding="utf-8", newline="\n") as fh:
        for ev in ({"type": "cancelled", "message": "cancelled from the console; stages that had not finished "
                    "have no outcome (unknown)", "unfinished": unfinished},
                   {"type": "done", "run_id": run_id, "exit_code": None, "cancelled": True}):
            ev = {**ev, "t": _now(), **({"offset_ms": off} if off is not None else {})}
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return {"run_id": run_id, "cancelled": True, "unfinished_stages": unfinished, "exit_code": proc.returncode}


def _unfinished_stages(ev_path: Path) -> List[str]:
    from pipeline import run as R
    done = {e.get("stage") for e in (read_events(ev_path) if ev_path.is_file() else [])
            if e.get("type") == "stage" and e.get("status") not in (None, "running")}
    return [s for s in R.STAGES if s not in done]


def start_audit(body: Dict[str, Any]) -> Dict[str, Any]:
    provider = body.get("provider") or "ollama"
    from pipeline import run as R
    choices = next((a.choices for a in R.build_parser()._actions if a.dest == "provider"), None) or []
    if provider not in choices:
        raise InputError(f"provider must be one of {list(choices)}")
    model = body.get("model")
    if model is not None and (not isinstance(model, str) or not MODEL_RE.match(model)):
        raise InputError("model must be a short model name (letters, digits, . _ : / -)")
    try:
        top_k = int(body.get("top_k") if body.get("top_k") is not None else 5)
    except (TypeError, ValueError):
        raise InputError("top_k must be an integer")
    if not 1 <= top_k <= 50:
        raise InputError("top_k must be between 1 and 50")
    cid, text = body.get("contract_id"), body.get("source_text")
    if bool(cid) == bool(text):
        raise InputError("give exactly one of contract_id or source_text")
    if cid and cid not in {d["id"] for d in demo_contracts()}:
        raise InputError(f"unknown contract_id {cid!r}; pick one from /api/demo-contracts")
    stub_run = os.environ.get("AMASCA_CONSOLE_STUB") == "1"
    busy = active_run()
    if busy and not stub_run:
        raise ActiveRunError(busy)
    missing = preflight(provider, model)
    if missing:
        raise PreflightError(missing)
    if cid:
        demo = {d["id"]: d for d in demo_contracts()}
        if cid not in demo:
            raise InputError(f"unknown contract_id {cid!r}; pick one from /api/demo-contracts")
        run_id = new_run_id(cid)
        contract = (C.repo_root() / demo[cid]["path"]).resolve()
        run_dir = C.artifacts_root() / run_id
        run_dir.mkdir(parents=True)
    else:
        if not isinstance(text, str):
            raise InputError("source_text must be a string")
        name = body.get("filename") or "contract.sol"
        name = Path(str(name)).name
        if not name.lower().endswith(".sol"):
            raise InputError("only .sol files are accepted")
        raw = text.encode("utf-8")
        if len(raw) > MAX_SOURCE_BYTES:
            raise InputError(f"source is {len(raw)} bytes; the limit is {MAX_SOURCE_BYTES} bytes")
        if not raw.strip():
            raise InputError("source_text is empty")
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
        run_id = new_run_id(Path(safe).stem)
        run_dir = C.artifacts_root() / run_id
        (run_dir / "input").mkdir(parents=True)
        contract = run_dir / "input" / safe
        contract.write_bytes(raw)
    try:
        cpath = contract.relative_to(C.repo_root()).as_posix()
    except ValueError:
        cpath = contract.as_posix()
    req = {"run_id": run_id, "requested_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
           "contract_id": cid, "contract_path": cpath, "contract_sha256": _sha256(contract),
           "provider": provider, "model": model, "top_k": top_k,
           "stub": os.environ.get("AMASCA_CONSOLE_STUB") == "1"}
    (run_dir / "console-request.json").write_bytes(json.dumps(req, indent=1).encode("utf-8"))
    cmd = [sys.executable, "-m", "app.api.run_child", "--contract", str(contract), "--run-id", run_id,
           "--provider", provider, "--top-k", str(top_k), "--artifacts-root", str(C.artifacts_root())]
    if model:
        cmd += ["--model", model]
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    log = open(run_dir / "console-child.log", "ab")
    try:
        proc = subprocess.Popen(cmd, cwd=str(C.CODE_ROOT), env=C.child_env(), stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, creationflags=flags,
                                start_new_session=(os.name != "nt"))
    finally:
        log.close()
    PROCS[run_id] = proc
    RUN_STUB[run_id] = req["stub"]
    return {"run_id": run_id, "pid": proc.pid, "contract_path": cpath, "stub": req["stub"]}


# ------------------------------------------------------------------------------------------- SSE

def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="milliseconds")


def _sse(ev: Dict[str, Any]) -> str:
    return "data: " + json.dumps(ev, default=str, ensure_ascii=False) + "\n\n"


def _offset_from(start_iso: Optional[str], path: Path, base_offset_ms: int) -> Optional[int]:
    """Offset (ms from run start) of a file, from its modification time and the first event's time."""
    if not start_iso:
        return None
    try:
        start = _dt.datetime.fromisoformat(start_iso).timestamp()
        return max(0, int((path.stat().st_mtime - start) * 1000) + base_offset_ms)
    except (OSError, ValueError):
        return None


def _attempt_event(path: Path) -> Optional[Dict[str, Any]]:
    try:
        res = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None  # still being written; picked up on the next poll
    aid = res.get("attempt_id") or path.parent.name
    m = TRY_RE.match(aid)
    return {"type": "attempt", "job_id": m.group("job") if m else None, "attempt_id": aid,
            "try": int(m.group("n")) if m else None, "verdict": res.get("verdict"),
            "execution_status": res.get("execution_status"), "reason_code": res.get("reason_code"), "t": _now()}


async def event_stream(run_id: str) -> AsyncIterator[str]:
    """Tails console-events.jsonl and verification/*/attempt_result.json; ends after the done event."""
    d = C.artifacts_root() / run_id
    ev_path = d / "console-events.jsonl"
    pos = 0
    buf = b""
    seen_attempts: set = set()
    last_send = time.monotonic()
    last_activity = time.monotonic()
    done = None
    exited_polls = 0
    start_iso: Optional[str] = None
    start_offset = 0
    yield ": stream open\n\n"
    while True:
        out: List[Dict[str, Any]] = []
        if ev_path.is_file():
            try:
                with open(ev_path, "rb") as fh:
                    fh.seek(pos)
                    chunk = fh.read()
            except OSError:
                chunk = b""
            if chunk:
                pos += len(chunk)
                buf += chunk
                *lines, buf = buf.split(b"\n")
                for ln in lines:
                    if not ln.strip():
                        continue
                    try:
                        ev = json.loads(ln.decode("utf-8", errors="replace"))
                    except ValueError:
                        continue
                    if start_iso is None and ev.get("t"):
                        start_iso, start_offset = ev["t"], int(ev.get("offset_ms") or 0)
                    if ev.get("type") == "attempt":
                        seen_attempts.add(ev.get("attempt_id"))
                    if ev.get("type") == "done":
                        done = ev
                        continue
                    out.append(ev)
        for ap in sorted(glob.glob(str(d / "verification" / "*" / "attempt_result.json"))):
            name = Path(ap).parent.name
            if name in seen_attempts:
                continue
            ev = _attempt_event(Path(ap))
            if ev is not None:
                off = _offset_from(start_iso, Path(ap), start_offset)
                if off is not None:
                    ev["offset_ms"] = off
                seen_attempts.add(name)
                seen_attempts.add(ev["attempt_id"])
                out.append(ev)
        if done is None and not out:
            proc = PROCS.get(run_id)
            if proc is not None and proc.poll() is not None and run_id not in CANCELLING:
                exited_polls += 1
                if exited_polls >= 4:
                    # the child exited without writing done (crash / killed): the outcome is unknown
                    out.append({"type": "error", "message": f"run process exited with code {proc.returncode} "
                                "without a done event; the run outcome is unknown", "t": _now()})
                    done = {"type": "done", "run_id": run_id, "exit_code": proc.returncode, "t": _now()}
        for ev in out:
            yield _sse(ev)
        if out:
            last_send = last_activity = time.monotonic()
        if done is not None:
            yield _sse(done)
            return
        if time.monotonic() - last_activity > IDLE_LIMIT_S:
            yield _sse({"type": "error", "message": f"no new event for {IDLE_LIMIT_S:.0f} s; stream closed "
                        "(the run may still be going; outcome unknown)", "t": _now()})
            return
        if time.monotonic() - last_send > KEEPALIVE_S:
            yield ": keepalive\n\n"
            last_send = time.monotonic()
        await asyncio.sleep(POLL_S)
