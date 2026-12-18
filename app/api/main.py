"""FastAPI application of the AMASCA Console (see app/API.md)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import Response, FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, StreamingResponse

from app import __version__
from . import audit, config as C, readers, runs

WEB_DIST = Path(__file__).resolve().parents[1] / "web" / "dist"

NO_FRONTEND = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>AMASCA Console</title>
<style>body{background:#0B0F17;color:#E2E8F0;font:16px system-ui,sans-serif;margin:64px}code{color:#2DD4BF}</style>
</head><body><h1>AMASCA Console</h1><p>The API is running. The web frontend is not built yet
(<code>app/web/dist</code> is missing). Build it with <code>python -m app.serve --rebuild</code>.</p>
<p>API reference: <code>app/API.md</code>; health: <a href="/api/health" style="color:#2DD4BF">/api/health</a>.</p>
</body></html>"""


def repo_head() -> Dict[str, Any]:
    """HEAD commit read from the .git directory of the code checkout (no git process)."""
    g = C.CODE_ROOT / ".git"
    try:
        if g.is_file():  # worktree: "gitdir: <path>"
            g = Path(g.read_text(encoding="utf-8").split(":", 1)[1].strip())
        head = (g / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref:"):
            ref = head.split(" ", 1)[1].strip()
            p = g / ref
            if not p.is_file() and (g / "commondir").is_file():
                p = (g / (g / "commondir").read_text(encoding="utf-8").strip()).resolve() / ref
            if p.is_file():
                return {"commit": p.read_text(encoding="utf-8").strip(), "ref": ref}
            packed = g / "packed-refs"
            if packed.is_file():
                for ln in packed.read_text(encoding="utf-8").splitlines():
                    if ln.endswith(" " + ref):
                        return {"commit": ln.split(" ", 1)[0], "ref": ref}
            return {"commit": None, "ref": ref}
        return {"commit": head, "ref": None}
    except OSError:
        return {"commit": None, "ref": None}


def _404(what: str):
    raise HTTPException(status_code=404, detail=f"{what} not found")


def create_app() -> FastAPI:
    app = FastAPI(title="AMASCA Console API", version=__version__, docs_url="/api/docs", redoc_url=None,
                  openapi_url="/api/openapi.json")
    # a run left in the active-run lock by an earlier server: keep it if its process is alive, else clear the
    # lock and mark that run interrupted (its unfinished stages are unknown)
    audit.recover_lock()

    @app.get("/api/health")
    def health():
        h = repo_head()
        return {"ok": True, "version": __version__, "repo_head": h["commit"], "repo_ref": h["ref"],
                "artifacts_root": C.show(C.artifacts_root()), "sources": [C.show(C.CODE_ROOT / ".git")],
                "missing": [] if h["commit"] else [C.show(C.CODE_ROOT / ".git/HEAD")]}

    @app.get("/api/overview")
    def overview():
        all_runs = runs.list_runs()
        body = readers.overview(recent_runs=all_runs[:5])
        body["latest_run"] = runs.latest_real_run(all_runs)
        return body

    @app.get("/api/dataset")
    def dataset():
        return readers.dataset()

    @app.get("/api/models")
    def models():
        return readers.models()

    @app.get("/api/models/available")
    def models_available():
        return audit.models_available()

    @app.get("/api/verification")
    def verification():
        return readers.verification()

    @app.get("/api/runs")
    def list_runs():
        return runs.list_runs()

    @app.get("/api/stage-estimates")
    def stage_estimates(model: str | None = None):
        return runs.stage_estimates(model)

    @app.get("/api/runs/{run_id}")
    def run_detail(run_id: str):
        return runs.detail(run_id) or _404("run")

    @app.get("/api/runs/{run_id}/report.md")
    def run_report_md(run_id: str):
        text = runs.report_md(run_id)
        if text is None:
            _404("report.md")
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")

    @app.get("/api/runs/{run_id}/evidence.zip")
    def run_evidence_zip(run_id: str):
        data = runs.evidence_zip(run_id)
        if data is None:
            _404("run")
        return Response(data, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{run_id}-evidence.zip"'})

    @app.get("/api/runs/{run_id}/source")
    def run_source(run_id: str):
        return runs.source(run_id) or _404("run")

    @app.get("/api/runs/{run_id}/attempts")
    def run_attempts(run_id: str):
        return runs.attempts(run_id) or _404("run")

    @app.get("/api/runs/{run_id}/manifest/{attempt_id}")
    def run_manifest(run_id: str, attempt_id: str):
        m = runs.manifest(run_id, attempt_id)
        return m if m is not None else _404("evidence manifest")

    @app.get("/api/runs/{run_id}/registry")
    def run_registry(run_id: str):
        return runs.registry(run_id) or _404("run")

    @app.post("/api/runs/{run_id}/verify-registry")
    def verify_registry(run_id: str):
        return runs.verify_registry(run_id) or _404("run")

    @app.post("/api/runs/{run_id}/validate-manifest/{attempt_id}")
    def validate_manifest(run_id: str, attempt_id: str):
        return runs.validate_manifest(run_id, attempt_id) or _404("attempt")

    @app.get("/api/runs/{run_id}/replay")
    def run_replay(run_id: str):
        return runs.replay(run_id) or _404("run")

    @app.get("/api/demo-contracts")
    def demo_contracts():
        return audit.demo_contracts()

    @app.post("/api/audit")
    def start_audit(body: Dict[str, Any] = Body(...)):
        try:
            return audit.start_audit(body)
        except audit.InputError as exc:
            return JSONResponse(status_code=400, content={"error": str(exc)})
        except audit.ActiveRunError as exc:
            return JSONResponse(status_code=409, content={
                "error": f"A run is in progress ({exc.run_id}); start a new one when it has finished.",
                "active_run_id": exc.run_id})
        except audit.PreflightError as exc:
            replay = next((r["run_id"] for r in runs.list_runs()
                           if r.get("has_report") and r.get("stub") is not True
                           and (r.get("verdict_counts") or {}).get("CONFIRMED")), None)
            return JSONResponse(status_code=503, content={
                "error": "The audit was not started: " + ", ".join(m["component"] for m in exc.missing)
                         + (" is" if len(exc.missing) == 1 else " are") + " not available.",
                "missing": exc.missing, "replay_run_id": replay})

    @app.get("/api/preflight")
    def preflight(model: str | None = None):
        if model is not None and not audit.MODEL_RE.match(model):
            return JSONResponse(status_code=400, content={"error": "model must be a short model name"})
        return audit.service_status(model)

    @app.post("/api/audit/{run_id}/cancel")
    def cancel_audit(run_id: str):
        if not C.safe_id(run_id):
            _404("run")
        res = audit.cancel_run(run_id)
        if res is None:
            return JSONResponse(status_code=404, content={
                "error": "this server did not start that run, or it is not running; nothing was stopped"})
        return res

    @app.get("/api/audit/{run_id}/events")
    def audit_events(run_id: str):
        if not C.safe_id(run_id) or not (C.artifacts_root() / run_id).is_dir():
            _404("run")
        return StreamingResponse(audit.event_stream(run_id), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/{rest:path}")
    def api_unknown(rest: str):
        _404("endpoint")

    @app.get("/{path:path}")
    def spa(path: str):
        if not (WEB_DIST / "index.html").is_file():
            return HTMLResponse(NO_FRONTEND)
        if path:
            f = (WEB_DIST / path).resolve()
            if f.is_file() and f.is_relative_to(WEB_DIST.resolve()):
                return FileResponse(f)
        return FileResponse(WEB_DIST / "index.html")

    return app


app = create_app()
