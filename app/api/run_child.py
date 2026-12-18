"""Background child process for one console audit run.

    python -m app.api.run_child --contract PATH --run-id ID [--provider ollama] [--model M] [--top-k 5]
                                [--artifacts-root DIR]

Wraps pipeline.run by patching pipeline.run.Runner.stage in this process only: before each stage it appends
{type:"stage", status:"running"} and after it the stage's final record to <artifacts>/<run_id>/console-events.jsonl.
A final {type:"done", exit_code} is always written. With AMASCA_CONSOLE_STUB=1 the pipeline runs with stub
heavy stages (no Docker, no model, no chain): same events and file layout, used by the tests.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Dict, Optional

CODE_ROOT = Path(__file__).resolve().parents[2]
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

DETAIL_KEYS = ("findings", "scanner_status", "scanner_error", "records", "registry_ok", "jobs", "llm_calls", "tokens", "verifier_ms",
               "model", "warmed", "agent_ms_excl_verifier")


class EventLog:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.t0 = time.perf_counter()
        self.lock = threading.Lock()

    def emit(self, event: Dict[str, Any]) -> None:
        ev = {**event, "t": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="milliseconds"),
              "offset_ms": int((time.perf_counter() - self.t0) * 1000)}
        line = json.dumps(ev, default=str, ensure_ascii=False) + "\n"
        with self.lock:
            with open(self.path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())


def _detail(rec: Dict[str, Any]) -> Dict[str, Any]:
    out = {k: rec.get(k) for k in DETAIL_KEYS if k in rec}
    rk = rec.get("ranker")
    if isinstance(rk, dict):
        out["ranker"] = {"kind": rk.get("kind"), "model_id": rk.get("model_id")}
    return out


def patch_runner(log: EventLog) -> None:
    """Replace pipeline.run.Runner.stage (this process only) with a wrapper that logs stage events."""
    from pipeline import run as R
    original = R.Runner.stage

    def stage(self, name, fn, *, skip=None):
        if not skip:
            log.emit({"type": "stage", "stage": name, "status": "running"})
        out = original(self, name, fn, skip=skip)
        rec = next((s for s in reversed(self.stages) if s["stage"] == name), {})
        log.emit({"type": "stage", "stage": name, "status": rec.get("status"), "ms": rec.get("ms"),
                  "note": rec.get("note"), "error": rec.get("error"), "detail": _detail(rec),
                  "started_at": rec.get("started_at")})
        return out

    R.Runner.stage = stage
    # Stage records are updated after the stage returns (e.g. scan findings, evidence registry_ok): the
    # update() calls run after our final event, so emit a short follow-up with the enriched detail.
    original_get = R.Runner.get

    def get(self, name):
        rec = original_get(self, name)
        return _Notify(rec, log, name)

    R.Runner.get = get


class _Notify(dict):
    """dict proxy returned by Runner.get: forwards update()/item assignment and logs a 'detail' event."""

    def __init__(self, rec, log, name):
        super().__init__()
        self._rec, self._log, self._name = rec, log, name

    def update(self, *a, **kw):
        self._rec.update(*a, **kw)
        # same schema as the final stage event, repeated with the detail the runner added after the stage
        self._log.emit({"type": "stage", "stage": self._name, "status": self._rec.get("status"),
                        "ms": self._rec.get("ms"), "note": self._rec.get("note"), "error": self._rec.get("error"),
                        "detail": _detail(self._rec), "started_at": self._rec.get("started_at"), "update": True})

    def __setitem__(self, k, v):
        self._rec[k] = v

    def __getitem__(self, k):
        return self._rec[k]

    def get(self, k, default=None):
        return self._rec.get(k, default)


def run_stub(contract: Path, run_id: str, root: Path, top_k: int) -> int:
    from pipeline import run as R
    from .stub_stages import StubStages, stub_targets
    rep = R.run(contract, run_id=run_id, top_k=top_k, provider=None, stages=StubStages(), artifacts_root=root,
                targets=stub_targets(contract), budget={"max_tries": 2, "time_s": 10}, generate=False)
    return 0 if all(s["status"] in ("ok", "skipped") for s in rep["stages"]) else 1


def run_real(a: argparse.Namespace, root: Path) -> int:
    from pipeline import run as R
    argv = ["--contract", str(a.contract), "--run-id", a.run_id, "--top-k", str(a.top_k),
            "--provider", a.provider, "--artifacts-root", str(root)]
    if a.model:
        argv += ["--model", a.model]
    return int(R.main(argv))


def _release_lock(root: Path, run_id: str) -> None:
    """Remove artifacts/console-active-run.json when it names this run (the console's one-run guard)."""
    p = root / "console-active-run.json"
    try:
        if json.loads(p.read_text(encoding="utf-8")).get("run_id") == run_id:
            p.unlink()
    except (OSError, ValueError, AttributeError):
        pass


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.api.run_child")
    ap.add_argument("--contract", required=True, type=Path)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--provider", default="ollama")
    ap.add_argument("--model", default=None)
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--artifacts-root", type=Path, default=None)
    a = ap.parse_args(argv)
    from verification.attempt import DEFAULT_ARTIFACTS
    root = (a.artifacts_root or DEFAULT_ARTIFACTS).resolve()
    log = EventLog(root / a.run_id / "console-events.jsonl")
    stub = os.environ.get("AMASCA_CONSOLE_STUB") == "1"
    meta = {"run_id": a.run_id, "stub": stub, "pid": os.getpid(), "contract": str(a.contract),
            "provider": None if stub else a.provider, "model": None if stub else a.model, "top_k": a.top_k,
            "started_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")}
    (root / a.run_id / "console-child.json").write_bytes(json.dumps(meta, indent=1).encode("utf-8"))
    code = 2
    try:
        patch_runner(log)
        code = run_stub(a.contract, a.run_id, root, a.top_k) if stub else run_real(a, root)
    except BaseException as exc:  # noqa: BLE001 - reported as an error event; the run outcome stays unknown
        log.emit({"type": "error", "message": f"{type(exc).__name__}: {str(exc)[:2000]}",
                  "traceback": traceback.format_exc()[-4000:]})
        code = 2
    finally:
        log.emit({"type": "done", "run_id": a.run_id, "exit_code": code})
        _release_lock(root, a.run_id)
    return code


if __name__ == "__main__":
    sys.exit(main())
