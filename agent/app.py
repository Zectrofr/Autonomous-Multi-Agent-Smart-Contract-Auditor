"""Minimal local results interface (P3.3): upload, status, evidence.

    python -m agent.app [--port 8765]      then open http://127.0.0.1:8765

Standard library only, bound to 127.0.0.1. It reads the same artifacts the
CLI writes. Upload scans a .sol file and says which findings an approved
fixture recipe can test; arbitrary uploads are scanned but never executed.
A placeholder until the planned TypeScript frontend replaces it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from verification.attempt import DEFAULT_ARTIFACTS

from .scan import scan_file, slither_version
from .targets import index, load_targets, match

ROOT = DEFAULT_ARTIFACTS
MAX_UPLOAD = 256 * 1024
_running: dict = {}

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>AMASCA runs</title><style>
body{font:14px system-ui,sans-serif;margin:24px;color:#1b1f24;max-width:1200px}
table{border-collapse:collapse;width:100%;margin:8px 0}td,th{border-bottom:1px solid #ddd;padding:4px 6px;text-align:left;vertical-align:top}
th{background:#f4f5f7}.CONFIRMED{color:#0a7a2f;font-weight:600}.UNCONFIRMED{color:#8a5a00}.none{color:#777}
.pred{color:#555;font-style:italic}code{font-size:12px}section{margin:18px 0}.note{color:#555}
</style></head><body><h1>AMASCA runs</h1>
<p class="note">Predictions (heuristic score, scanner check) are not verdicts. Verdicts come only from the independent verifier.</p>
<section><h2>Upload a contract</h2><input type="file" id="f" accept=".sol"> <button onclick="up()">Scan</button><pre id="up"></pre></section>
<section><h2>Start a run</h2>run id <input id="rid" value="ui-run"> provider <select id="prov"><option>ollama</option><option>anthropic</option></select>
max jobs <input id="mj" value="4" size="2"> tries <input id="mt" value="2" size="2"> <button onclick="start()">Start</button> <span id="st"></span></section>
<section><h2>Runs</h2><div id="runs"></div></section><section id="detail"></section>
<script>
const esc=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
async function runs(){const r=await (await fetch('/api/runs')).json();
 document.getElementById('runs').innerHTML=r.map(x=>`<a href="#" onclick="show('${esc(x.run_id)}');return false">${esc(x.run_id)}</a> <span class=note>${esc(x.state)}</span>`).join('<br>')||'none yet'}
async function show(id){const d=await (await fetch('/api/runs/'+id)).json();let h=`<h2>${esc(id)}</h2>`;
 if(d.verification)h+=`<p>Registry verification: <b>${d.verification.ok?'OK':'FAILED'}</b> ${esc(JSON.stringify(d.verification.problems))}</p>`;
 h+=`<p class=note>${esc(d.report?d.report.disclaimer:'running...')}</p><table><tr><th>#</th><th>finding</th><th>prediction</th><th>tested</th><th>verdict</th><th>reason</th><th>tries</th><th>evidence</th></tr>`;
 for(const e of (d.rows||[])){const v=e.verdict||{};const ev=e.evidence;
  h+=`<tr><td>${e.rank}</td><td>${esc(e.where)}<br><span class=note>${esc(e.category)}</span></td><td class=pred>${esc(e.scanner)} · score ${e.score}</td><td>${esc(e.decision)}${e.job_state?' ('+esc(e.job_state)+')':''}</td>
  <td class="${esc(v.verdict||'none')}">${esc(v.verdict||'—')}</td><td>${esc(v.reason_code||'')}</td><td>${e.tries||0}</td>
  <td>${ev?`<a href="/api/runs/${id}/file?path=${encodeURIComponent(ev.manifest)}">manifest</a><br><code>${esc(ev.manifest_sha256.slice(0,19))}…</code>`:''}</td></tr>`}
 document.getElementById('detail').innerHTML=h+'</table>'}
async function up(){const f=document.getElementById('f').files[0];if(!f)return;
 const r=await fetch('/api/upload',{method:'POST',headers:{'X-Filename':f.name},body:await f.arrayBuffer()});
 document.getElementById('up').textContent=JSON.stringify(await r.json(),null,2)}
async function start(){const b={run_id:rid.value,provider:prov.value,max_jobs:+mj.value,max_tries:+mt.value};
 const r=await (await fetch('/api/runs',{method:'POST',body:JSON.stringify(b)})).json();st.textContent=JSON.stringify(r);runs()}
runs();setInterval(runs,5000);
</script></body></html>"""


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def run_view(run_id: str) -> dict:
    from .pipeline import write_summary
    run_dir = ROOT / run_id
    report = _json(run_dir / "report" / "report.json")
    verification = _json(run_dir / "report" / "verification.json")
    rows = []
    if report:
        for e in report["entries"]:
            loc = e["finding"]["location"]
            rows.append({"rank": e["prediction"]["rank"], "where": f"{loc.get('contract')}.{loc.get('function')}",
                         "category": e["finding"]["category"],
                         "scanner": f"{e['finding']['scanner'].get('name')}/{e['finding']['scanner'].get('check') or '-'}",
                         "score": e["prediction"]["score"], "decision": e["testing"]["decision"],
                         "job_state": e["testing"].get("job_state"), "tries": e["testing"].get("tries"),
                         "verdict": e["verdict"], "evidence": e["evidence"]})
    elif (run_dir / "ranking" / "plan.json").is_file():
        s = write_summary(run_dir, run_id)
        for r in s["rows"]:
            loc = r["location"]
            rows.append({"rank": r["rank"], "where": f"{loc.get('contract')}.{loc.get('function')}",
                         "category": r["category"], "scanner": f"{r['scanner']}/{r['check'] or '-'}",
                         "score": r["score"], "decision": r["decision"], "job_state": r.get("job_state"),
                         "tries": r.get("tries"), "verdict": r.get("outcome"), "evidence": None})
    return {"run_id": run_id, "report": report and {"disclaimer": report["disclaimer"], "counts": report["counts"]},
            "verification": verification, "rows": rows}


def upload(name: str, body: bytes) -> dict:
    if not name.endswith(".sol") or len(body) > MAX_UPLOAD:
        return {"error": "send one .sol file up to 256 KiB"}
    digest = hashlib.sha256(body).hexdigest()
    path = ROOT / "uploads" / f"{digest}.sol"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    findings, stage = scan_file(path, slither_version())
    idx = index(load_targets())
    rows = []
    for f in findings:
        t = match(f, idx)
        rows.append({"finding_id": f["finding_id"], "category": f["category"], "check": f["scanner"]["check"],
                     "location": f["location"], "testable": bool(t), "recipe": t.case_id if t else None})
    return {"source_id": f"sha256:{digest}", "scan": stage, "findings": rows,
            "note": "Only byte-identical approved fixtures can be tested in P3; other uploads are scanned only."}


def start_run(body: dict) -> dict:
    from .demo import run_demo
    from .providers import make_provider
    run_id = str(body.get("run_id", ""))
    from verification.attempt import _SAFE_ID
    if not _SAFE_ID.match(run_id):
        return {"error": "bad run id"}
    if run_id in _running and _running[run_id].is_alive():
        return {"error": "already running"}

    def work():
        try:
            run_demo(run_id, make_provider(body.get("provider", "ollama")), artifacts_root=ROOT,
                     max_jobs=int(body.get("max_jobs", 4)), budget={"max_tries": int(body.get("max_tries", 2))})
        except Exception as exc:  # noqa: BLE001 - surfaced in the run directory
            (ROOT / run_id).mkdir(parents=True, exist_ok=True)
            (ROOT / run_id / "ui_error.txt").write_text(str(exc), encoding="utf-8")
    t = threading.Thread(target=work, daemon=True)
    _running[run_id] = t
    t.start()
    return {"started": run_id}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj=None, ctype="application/json", raw: bytes = None):
        data = raw if raw is not None else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        parts = [p for p in u.path.split("/") if p]
        if not parts:
            return self._send(200, raw=PAGE.encode(), ctype="text/html; charset=utf-8")
        if parts == ["api", "runs"]:
            out = []
            for d in sorted(ROOT.glob("*/ranking/plan.json")):
                rid = d.parent.parent.name
                state = "running" if rid in _running and _running[rid].is_alive() else (
                    "reported" if (d.parent.parent / "report" / "report.json").is_file() else "partial")
                out.append({"run_id": rid, "state": state})
            return self._send(200, out)
        if len(parts) == 3 and parts[:2] == ["api", "runs"]:
            return self._send(200, run_view(parts[2]))
        if len(parts) == 4 and parts[:2] == ["api", "runs"] and parts[3] == "file":
            run_dir = (ROOT / parts[2]).resolve()
            rel = parse_qs(u.query).get("path", [""])[0]
            target = (run_dir / rel).resolve()
            if run_dir not in target.parents or not target.is_file():
                return self._send(404, {"error": "not found"})
            return self._send(200, raw=target.read_bytes(), ctype="text/plain; charset=utf-8")
        return self._send(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_UPLOAD:
            return self._send(413, {"error": "too large"})
        body = self.rfile.read(n)
        if self.path == "/api/upload":
            return self._send(200, upload(self.headers.get("X-Filename", ""), body))
        if self.path == "/api/runs":
            return self._send(200, start_run(json.loads(body or b"{}")))
        return self._send(404, {"error": "not found"})

    def log_message(self, *args):
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m agent.app")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"AMASCA results view on http://127.0.0.1:{a.port}")
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
