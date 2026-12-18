"""Clean-clone check (guide P8.2): fresh clone -> venv -> install -> offline test suites -> offline verifier demo.

Usage (from any directory; the script never touches the checkout it is started from):

    python scripts/clean_clone_check.py [--source <path or URL>] [--branch main] [--ml]
                                        [--report-dir DIR] [--keep] [--python EXE]

Steps (each one is recorded with status, duration and the tail of its real output):

  1. git clone --branch <branch> <source> into a new temp dir
  2. create a venv with --python (default: this interpreter)
  3. pip install -r requirements.txt   (+ triage/requirements-ml.txt with --ml)
  4. python -m verification.solc_fetch, then `git diff --stat verification/solc_pins.json` must be empty
  5. python -m verification.lock --check
  6. the unittest suites of docs/reproduction.md section 13 that need no GPU and no Ollama
     (tests/ml only with --ml, since it needs the ML packages)
  7. offline verifier demo of docs/reproduction.md section 8 (faulty + patched, then evidence.validate)

Isolation: the offline demo always runs with AMASCA_ISOLATION=host (no Docker needed). The unittest suites run with
--suite-isolation (default host). Two tests in tests/agents (test_p5_job_outcome.PendingStopsJob) use the case
sb-unprotected0, pinned to solc 0.4.15, whose Windows host binary is a prerelease build the verifier refuses
(ENVIRONMENT_FAILURE): run them with --suite-isolation auto (Docker Desktop running, pinned images present) for a
full pass. The report records the mode of every step.
Foundry is found as the code finds it (AMASCA_FOUNDRY_BIN, PATH, ~/.foundry/bin).

Output: <report-dir>/clean-clone-report.json and clean-clone-report.md. A failed step does not stop later
independent steps; steps that need an earlier one (venv, install) are recorded as SKIPPED with the reason.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_SOURCE = str(Path(__file__).resolve().parents[1])
TAIL_LINES = 25
CORE_SUITES = ["tests/integration", "tests/pipeline", "tests/blockchain", "tests/agents", "tests/data",
               "tests/evaluation"]
ML_SUITE = "tests/ml"
TORCH_CPU_INDEX = "https://download.pytorch.org/whl/cpu"


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tail(text: str, n: int = TAIL_LINES) -> str:
    lines = [ln for ln in text.replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines[-n:])


class Runner:
    def __init__(self, env: dict[str, str], log_dir: Path):
        self.env = env
        self.log_dir = log_dir
        self.steps: list[dict] = []

    def run(self, name: str, cmd: list[str], cwd: Path, timeout_s: int, ok_check=None) -> dict:
        start = time.monotonic()
        rec: dict = {"step": name, "command": " ".join(cmd), "cwd": str(cwd), "started_utc": _now()}
        try:
            proc = subprocess.run(cmd, cwd=str(cwd), env=self.env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=timeout_s, stdin=subprocess.DEVNULL)
            out = proc.stdout.decode("utf-8", errors="replace")
            rec["exit_code"] = proc.returncode
            ok = proc.returncode == 0
            if ok and ok_check is not None:
                ok, why = ok_check(out)
                if not ok:
                    rec["check_failed"] = why
            rec["status"] = "PASS" if ok else "FAIL"
        except subprocess.TimeoutExpired as exc:
            out = (exc.stdout or b"").decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else ""
            rec["exit_code"] = None
            rec["status"] = "TIMEOUT"
        except OSError as exc:
            out = f"could not start: {exc}"
            rec["exit_code"] = None
            rec["status"] = "FAIL"
        rec["duration_s"] = round(time.monotonic() - start, 1)
        log = self.log_dir / f"{len(self.steps) + 1:02d}-{name.replace('/', '_').replace(' ', '_')}.log"
        log.write_text(out, encoding="utf-8")
        rec["log"] = str(log)
        rec["output_tail"] = _tail(out)
        self.steps.append(rec)
        print(f"[{rec['status']}] {name} ({rec['duration_s']} s)", flush=True)
        return rec

    def skip(self, name: str, reason: str) -> dict:
        rec = {"step": name, "status": "SKIPPED", "reason": reason, "duration_s": 0.0, "output_tail": ""}
        self.steps.append(rec)
        print(f"[SKIPPED] {name}: {reason}", flush=True)
        return rec


def _force_remove(func, path, _exc) -> None:
    """rmtree error hook: git object files are read-only on Windows."""
    try:
        os.chmod(path, 0o700)
        func(path)
    except OSError:
        pass


def _venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _write_reports(report: dict, report_dir: Path) -> None:
    (report_dir / "clean-clone-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [
        "# Clean-clone check report", "",
        f"- started: {report['started_utc']}  finished: {report['finished_utc']}",
        f"- source: `{report['source']}`  branch: `{report['branch']}`  commit: `{report.get('commit')}`",
        f"- clone dir: `{report['clone_dir']}` (kept: {report['kept']})",
        f"- base python: `{report['base_python']}`  platform: {report['platform']}",
        f"- isolation: demo `AMASCA_ISOLATION=host`, test suites `AMASCA_ISOLATION={report['suite_isolation']}`"
        f"  ML extras: {report['ml']}",
        f"- overall: **{report['overall']}**", "",
        "| # | step | status | duration (s) |", "|---|---|---|---|",
    ]
    for i, s in enumerate(report["steps"], 1):
        lines.append(f"| {i} | {s['step']} | {s['status']} | {s['duration_s']} |")
    for i, s in enumerate(report["steps"], 1):
        lines += ["", f"## {i}. {s['step']} ({s['status']})", ""]
        if s.get("command"):
            lines.append(f"`{s['command']}`")
        if s.get("reason"):
            lines.append(f"reason: {s['reason']}")
        if s.get("check_failed"):
            lines.append(f"check failed: {s['check_failed']}")
        if s.get("output_tail"):
            lines += ["", "```", s["output_tail"], "```"]
    (report_dir / "clean-clone-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--source", default=DEFAULT_SOURCE, help="local repo path or remote URL to clone")
    p.add_argument("--branch", default="main")
    p.add_argument("--ml", action="store_true", help="also install triage/requirements-ml.txt and run tests/ml")
    p.add_argument("--report-dir", type=Path, default=None, help="default: <temp root>/report")
    p.add_argument("--python", default=sys.executable, help="interpreter used to create the venv (3.11)")
    p.add_argument("--keep", action="store_true", help="keep the clone and venv after the run")
    p.add_argument("--skip-solc-fetch", action="store_true")
    p.add_argument("--suite-isolation", choices=["host", "auto", "container"], default="host",
                   help="AMASCA_ISOLATION for the unittest suites (the demo always uses host)")
    a = p.parse_args(argv)

    root = Path(tempfile.mkdtemp(prefix="amasca-clean-"))
    clone = root / "AMASCA"
    report_dir = (a.report_dir or root / "report").resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    log_dir = report_dir / "logs"
    log_dir.mkdir(exist_ok=True)

    env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME")}
    env["AMASCA_ISOLATION"] = "host"
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("OMP_NUM_THREADS", "1")
    r = Runner(env, log_dir)
    report: dict = {"schema": "amasca.clean-clone-check/v1", "started_utc": _now(), "source": a.source,
                    "branch": a.branch, "clone_dir": str(clone), "base_python": a.python,
                    "platform": platform.platform(), "isolation": "host (demo)",
                    "suite_isolation": a.suite_isolation, "ml": a.ml, "kept": a.keep}

    c = r.run("git clone", ["git", "clone", "--branch", a.branch, a.source, str(clone)], root, 1800)
    if c["status"] != "PASS":
        report["overall"] = "FAIL"
        report["finished_utc"] = _now()
        report["steps"] = r.steps
        _write_reports(report, report_dir)
        return 1
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=clone, stdout=subprocess.PIPE, text=True)
    report["commit"] = head.stdout.strip()

    venv = clone / ".venv"
    vpy = str(_venv_python(venv))
    v = r.run("create venv", [a.python, "-m", "venv", str(venv)], clone, 600,
              ok_check=lambda out: (Path(vpy).exists(), "venv python missing"))
    have_env = v["status"] == "PASS"
    if have_env:
        r.run("pip upgrade", [vpy, "-m", "pip", "install", "--upgrade", "pip"], clone, 900)
        i = r.run("pip install requirements.txt", [vpy, "-m", "pip", "install", "-r", "requirements.txt"],
                  clone, 3600)
        have_env = i["status"] == "PASS"
    else:
        r.skip("pip install requirements.txt", "venv not created")
    have_ml = False
    if a.ml:
        if have_env:
            m = r.run("pip install triage/requirements-ml.txt",
                      [vpy, "-m", "pip", "install", "-r", "triage/requirements-ml.txt",
                       "--extra-index-url", TORCH_CPU_INDEX], clone, 3600)
            have_ml = m["status"] == "PASS"
        else:
            r.skip("pip install triage/requirements-ml.txt", "core install failed")

    py = [vpy]
    if have_env:
        if a.skip_solc_fetch:
            r.skip("solc_fetch", "--skip-solc-fetch given")
        else:
            r.run("solc_fetch", py + ["-m", "verification.solc_fetch"], clone, 1800)
            r.run("solc_pins.json unchanged", ["git", "diff", "--stat", "verification/solc_pins.json"], clone, 60,
                  ok_check=lambda out: (out.strip() == "", "solc_pins.json changed"))
        r.run("verification.lock --check", py + ["-m", "verification.lock", "--check"], clone, 600,
              ok_check=lambda out: ("LOCK OK" in out, "no 'LOCK OK' in output"))
        suites = list(CORE_SUITES)
        r.env = dict(env, AMASCA_ISOLATION=a.suite_isolation)
        for s in suites:
            r.run(f"unittest {s}", py + ["-m", "unittest", "discover", "-s", s], clone, 3600)
        if a.ml:
            if have_ml:
                r.run(f"unittest {ML_SUITE}", py + ["-m", "unittest", "discover", "-s", ML_SUITE], clone, 3600)
            else:
                r.skip(f"unittest {ML_SUITE}", "ML install failed")
        else:
            r.skip(f"unittest {ML_SUITE}", "needs triage/requirements-ml.txt (pass --ml)")

        # Offline verifier demo (docs/reproduction.md section 8), host isolation.
        r.env = env
        for run_id, recipe, expect in (
            ("clean-demo-faulty", "verification/recipes/reentrancy-faulty.json", "CONFIRMED"),
            ("clean-demo-patched", "verification/recipes/reentrancy-patched.json", "UNCONFIRMED"),
        ):
            def _check(out: str, expect=expect) -> tuple[bool, str]:
                ok = re.search(r'"verdict"\s*:\s*"%s"' % expect, out) is not None
                return ok, f"expected verdict {expect} not found in output"
            r.run(f"demo {run_id}", py + ["-m", "verification.run", "--recipe", recipe, "--proposal",
                                          "verification/reference/reentrancy-drain.json", "--run-id", run_id],
                  clone, 1800, ok_check=_check)
            vdir = clone / "artifacts" / run_id / "verification"
            attempts = sorted(d for d in vdir.iterdir() if d.is_dir()) if vdir.is_dir() else []
            if len(attempts) == 1:
                r.run(f"evidence.validate {run_id}", py + ["-m", "evidence.validate", str(attempts[0])], clone,
                      600, ok_check=lambda out: (out.strip().endswith("VALID") and "INVALID" not in out,
                                                 "not VALID"))
            else:
                r.skip(f"evidence.validate {run_id}", f"expected 1 attempt dir under {vdir}, found {len(attempts)}")
    else:
        r.skip("tests and offline demo", "no usable venv")

    statuses = [s["status"] for s in r.steps]
    report["overall"] = "PASS" if all(s in ("PASS", "SKIPPED") for s in statuses) else "FAIL"
    report["finished_utc"] = _now()
    report["steps"] = r.steps
    if not a.keep:
        shutil.rmtree(clone, onerror=_force_remove)
        report["clone_removed"] = not clone.exists()
    _write_reports(report, report_dir)
    print(f"overall: {report['overall']}  report: {report_dir / 'clean-clone-report.md'}", flush=True)
    return 0 if report["overall"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
