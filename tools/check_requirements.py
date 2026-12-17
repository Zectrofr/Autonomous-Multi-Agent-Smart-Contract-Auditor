"""Check that every third-party package the pipeline imports is declared in a requirements file.

AST scan (module level and inside functions) of the first-party source folders. Standard-library modules
(sys.stdlib_module_names) and first-party packages are skipped; every other top-level import name is mapped to
its distribution name and must appear in requirements.txt, triage/requirements-ml.txt or app/requirements-app.txt
(the console: fastapi, uvicorn, httpx).

    python tools/check_requirements.py          # prints the import -> distribution table, exit 1 if undeclared
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN_DIRS = ("agent", "verification", "evidence", "pipeline", "data", "triage", "auditor", "schemas", "app",
             "dashboard", "eval", "exploits", "tests", "tools")
REQUIREMENT_FILES = ("requirements.txt", "triage/requirements-ml.txt", "app/requirements-app.txt")

# Import name -> distribution name, where they differ.
IMPORT_TO_DIST = {
    "eth_account": "eth-account",
    "eth_utils": "eth-utils",
    "eth_abi": "eth-abi",
    "eth_hash": "eth-hash",
    "eth_keys": "eth-keys",
    "eth_typing": "eth-typing",
    "Crypto": "pycryptodome",
    "yaml": "PyYAML",
    "sklearn": "scikit-learn",
    "torch_geometric": "torch-geometric",
    "slither": "slither-analyzer",
    "crytic_compile": "crytic-compile",
    "solc_select": "solc-select",
    "web3": "web3",
}


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def first_party() -> set[str]:
    """Top-level folders plus every module or package inside the scanned folders (tests import their
    sibling helpers, e.g. support.py, after putting their own folder on sys.path)."""
    names = {p.name for p in ROOT.iterdir() if p.is_dir() and not p.name.startswith(".")}
    names |= {p.stem for p in ROOT.glob("*.py")}
    for d in SCAN_DIRS:
        for path in (ROOT / d).rglob("*.py"):
            names.add(path.stem)
            names.add(path.parent.name)
    return names


def scan_imports() -> dict[str, set[str]]:
    """Top-level import name -> set of files (relative) that import it."""
    found: dict[str, set[str]] = {}
    for d in SCAN_DIRS:
        base = ROOT / d
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            if "docker" in path.relative_to(ROOT).parts:
                continue  # scripts that run inside a container image, not in the venv
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    if node.level or not node.module:
                        continue
                    mods = [node.module]
                else:
                    continue
                for m in mods:
                    found.setdefault(m.split(".")[0], set()).add(path.relative_to(ROOT).as_posix())
    return found


def declared() -> set[str]:
    out: set[str] = set()
    for rel in REQUIREMENT_FILES:
        for line in (ROOT / rel).read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if not line or line.startswith("-"):
                continue
            m = re.match(r"[A-Za-z0-9_.\-]+", line)
            if m:
                out.add(_norm(m.group(0)))
    return out


def third_party() -> dict[str, tuple[str, set[str]]]:
    """Import name -> (distribution name, files) for every non-stdlib, non-first-party import."""
    skip = set(sys.stdlib_module_names) | first_party() | {"__future__"}
    return {name: (IMPORT_TO_DIST.get(name, name), files)
            for name, files in scan_imports().items() if name not in skip}


def missing() -> dict[str, tuple[str, set[str]]]:
    decl = declared()
    return {n: v for n, v in third_party().items() if _norm(v[0]) not in decl}


def main() -> int:
    decl = declared()
    rows = third_party()
    for name in sorted(rows, key=str.lower):
        dist, files = rows[name]
        ok = "ok" if _norm(dist) in decl else "MISSING"
        print(f"{ok:8} {name:18} -> {dist:18} ({len(files)} files, e.g. {sorted(files)[0]})")
    bad = missing()
    if bad:
        print(f"{len(bad)} imported distribution(s) not declared in {', '.join(REQUIREMENT_FILES)}")
        return 1
    print(f"all {len(rows)} third-party imports declared")
    return 0


if __name__ == "__main__":
    sys.exit(main())
