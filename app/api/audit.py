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
                        "expected_note": f"{case.get('description')}. Case review: {st}. {ref_txt}."})
    for sol in sorted((C.repo_root() / "docs" / "demo").glob("*.sol")):
        out.append({"id": f"demo-{sol.stem}", "label": f"{sol.stem} (docs/demo)", "case_id": None, "side": None,
                    "class": None, "review_status": None,
                    "path": sol.relative_to(C.repo_root()).as_posix(), "sha256": _sha256(sol),
                    "bytes": sol.stat().st_size, "expected_note": _leading_comment(sol)})
    # sb-multiowned first (the main demo case), otherwise as listed
    out.sort(key=lambda d: (0 if d.get("case_id") == "sb-multiowned" else 1 if d["case_id"] is None else 2))
    return out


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
            if proc is not None and proc.poll() is not None:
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
