"""Paths used by the console API.

Every path is resolved at call time so tests can point the API at fixture trees:
  AMASCA_CONSOLE_REPO       repo root holding verification/cases and docs/demo (default: this checkout)
  AMASCA_CONSOLE_ARTIFACTS  artifacts root (default: <repo>/artifacts)
  AMASCA_CONSOLE_CORPUS     corpus root with index_stats.json / provenance.json (default: <repo>/../corpus)
CODE_ROOT is always this checkout: it is where `python -m app.api.run_child` and the pipeline are imported from.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

CODE_ROOT = Path(__file__).resolve().parents[2]
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,199}$")


def repo_root() -> Path:
    v = os.environ.get("AMASCA_CONSOLE_REPO")
    return Path(v).resolve() if v else CODE_ROOT


def artifacts_root() -> Path:
    v = os.environ.get("AMASCA_CONSOLE_ARTIFACTS")
    return Path(v).resolve() if v else repo_root() / "artifacts"


def corpus_root() -> Path:
    v = os.environ.get("AMASCA_CONSOLE_CORPUS")
    return Path(v).resolve() if v else repo_root().parent / "corpus"


def cases_dir() -> Path:
    return repo_root() / "verification" / "cases"


def foundry_bin() -> Path:
    return Path(os.path.expanduser("~")) / ".foundry" / "bin"


def child_env() -> dict:
    """Environment for subprocesses: foundry on PATH, code root importable, AMASCA_ISOLATION inherited
    (default auto)."""
    env = dict(os.environ)
    fb = str(foundry_bin())
    if fb not in env.get("PATH", "").split(os.pathsep):
        env["PATH"] = fb + os.pathsep + env.get("PATH", "")
    env["PYTHONPATH"] = str(CODE_ROOT) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.setdefault("AMASCA_ISOLATION", "auto")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def safe_id(value: str) -> bool:
    return bool(value) and bool(SAFE_ID.match(value)) and ".." not in value


def show(path: Path) -> str:
    """A path as reported in `sources` / `missing` (posix form)."""
    return Path(path).as_posix()
