"""Start the AMASCA Console.

    python -m app.serve [--port 8765] [--no-browser] [--rebuild]

Builds the web frontend (app/web -> app/web/dist) when dist is missing, older than app/web/src, or --rebuild is
given (npm ci / npm install only when node_modules is missing, then npm run build), then serves the API and the
frontend on http://127.0.0.1:<port> and opens the browser. Without Node.js, or without app/web, the API still
starts and / shows a short notice.

The build runs in its own process group with stdin closed (Windows: CREATE_NEW_PROCESS_GROUP), so a console
control event raised inside the npm / node tree cannot stop the server process. Every status line is flushed, and a
console control event (Ctrl+C / Ctrl+Break) that stops the server is reported with exit code 130 instead of ending
the process silently.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
WEB = APP_DIR / "web"
DIST = WEB / "dist"
SRC = WEB / "src"


def _newest_mtime(root: Path) -> float:
    newest = 0.0
    for p in root.rglob("*"):
        if p.is_file():
            newest = max(newest, p.stat().st_mtime)
    return newest


def needs_build(rebuild: bool) -> bool:
    if not (WEB / "package.json").is_file():
        return False
    if rebuild or not (DIST / "index.html").is_file():
        return True
    if SRC.is_dir():
        extra = [WEB / n for n in ("index.html", "package.json", "vite.config.ts", "tailwind.config.ts",
                                   "tailwind.config.js") if (WEB / n).is_file()]
        src_time = max([_newest_mtime(SRC)] + [p.stat().st_mtime for p in extra])
        return src_time > _newest_mtime(DIST)
    return False


def _say(*parts) -> None:
    print(*parts, flush=True)


def _build_kwargs() -> dict:
    """Isolate the build: own process group on Windows, no inherited stdin."""
    kw = {"stdin": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    return kw


def _npm() -> str | None:
    return shutil.which("npm.cmd" if os.name == "nt" else "npm") or shutil.which("npm")


def build_frontend() -> bool:
    if shutil.which("node") is None or _npm() is None:
        _say("Node.js / npm not found on PATH. Install the Node.js LTS release from https://nodejs.org/ and run "
              "`python -m app.serve --rebuild` again. Starting the API without a rebuilt frontend.")
        return False
    npm = _npm()
    steps = []
    if not (WEB / "node_modules").is_dir():
        steps.append([npm, "ci"] if (WEB / "package-lock.json").is_file() else [npm, "install"])
    steps.append([npm, "run", "build"])
    for cmd in steps:
        _say("app.serve: running", " ".join(Path(cmd[0]).name if i == 0 else c for i, c in enumerate(cmd)),
              "in", WEB)
        rc = subprocess.call(cmd, cwd=str(WEB), shell=(os.name == "nt"), **_build_kwargs())
        _say(f"app.serve: `{' '.join(cmd[1:])}` exited with code {rc}")
        if rc != 0:
            _say(f"app.serve: `{' '.join(cmd[1:])}` failed with exit code {rc}; starting the API anyway.")
            return False
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.serve", description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--rebuild", action="store_true")
    a = ap.parse_args(argv)
    if not (WEB / "package.json").is_file():
        _say("app.serve: app/web is not present yet; serving the API only (/ shows a notice).")
    elif needs_build(a.rebuild):
        build_frontend()
    import uvicorn
    url = f"http://127.0.0.1:{a.port}/"
    if not a.no_browser:
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(url)), daemon=True).start()
    _say(f"AMASCA Console: {url}  (Ctrl+C to stop)")
    try:
        uvicorn.run("app.api.main:app", host="127.0.0.1", port=a.port, log_level="info")
    except KeyboardInterrupt:
        _say("app.serve: stopped by a console control event (Ctrl+C / Ctrl+Break)")
        return 130
    _say("app.serve: server stopped")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        _say("app.serve: stopped by a console control event before the server started")
        sys.exit(130)
