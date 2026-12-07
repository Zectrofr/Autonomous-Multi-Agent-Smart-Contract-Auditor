"""TEMPORARY P3 STOPGAP ADAPTER: to be replaced by Member 2's scanner (auditor/)
and ranker (triage/) through the shared Finding / RankedCandidate records.

Scan stage: run Slither on targets and turn its detectors into Finding records.

Uses the pinned solc 0.8.28. A scan that fails is reported as a failed stage
for that file (with the error); it never produces invented findings.
Fixture seeds are a second, clearly named finding source: one Finding per
approved recipe, scanner name "fixture-seed".
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

from evidence.canonical import canonical_sha256
from verification.recipe import REPO_ROOT
from verification.toolchain import EVM_VERSION, SOLC_VERSION, solc_bin

from . import records
from .targets import Target, source_id

SLITHER_TIMEOUT_S = 180

# Slither check -> finding category. Anything else keeps its check name as category.
CATEGORY = {
    "reentrancy-eth": "reentrancy",
    "reentrancy-no-eth": "reentrancy",
    "reentrancy-benign": "reentrancy",
    "reentrancy-events": "reentrancy",
    "reentrancy-unlimited-gas": "reentrancy",
    "arbitrary-send-eth": "access-control",
    "suicidal": "access-control",
    "unprotected-upgrade": "access-control",
    "protected-vars": "access-control",
    "tx-origin": "access-control",
    "low-level-calls": "low-level-call",
    "missing-zero-check": "input-validation",
    "events-access": "events",
}


def build_id(src_id: str) -> str:
    return "build:sha256:" + canonical_sha256({"source_id": src_id, "solc": SOLC_VERSION,
                                                "evm_version": EVM_VERSION})


def _rel(path: Path) -> str:
    path = Path(path).resolve()
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def slither_version() -> str:
    out = subprocess.run([sys.executable, "-m", "slither", "--version"], capture_output=True, text=True,
                         timeout=60)
    return out.stdout.strip() or "unknown"


def _anchor(elements: List[dict]) -> Dict[str, Any]:
    """Prefer the function element; fall back to the first element with lines."""
    order = {"function": 0, "node": 1, "variable": 2, "contract": 3}
    best = None
    for el in elements:
        sm = el.get("source_mapping") or {}
        if not sm.get("lines"):
            continue
        if best is None or order.get(el.get("type"), 9) < order.get(best.get("type"), 9):
            best = el
    if best is None:
        return {"contract": None, "function": None, "lines": []}
    parent = (best.get("type_specific_fields") or {}).get("parent") or {}
    if best.get("type") == "function":
        contract, function = parent.get("name"), best.get("name")
    elif parent.get("type") == "function":
        contract = ((parent.get("type_specific_fields") or {}).get("parent") or {}).get("name")
        function = parent.get("name")
    else:
        contract, function = parent.get("name") or best.get("name"), None
    lines = best["source_mapping"]["lines"]
    return {"contract": contract, "function": function, "lines": [min(lines), max(lines)]}


def scan_file(path: Path, version: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Returns (findings, stage record). The stage record says ok/failed and why."""
    path = Path(path)
    stage = {"path": _rel(path), "source_id": source_id(path), "scanner": "slither", "version": version}
    try:
        proc = subprocess.run([sys.executable, "-m", "slither", str(path), "--solc", solc_bin(),
                               "--json", "-"], capture_output=True, text=True, timeout=SLITHER_TIMEOUT_S,
                              cwd=REPO_ROOT)
        doc = json.loads(proc.stdout)
    except subprocess.TimeoutExpired:
        return [], {**stage, "status": "failed", "error": f"slither exceeded {SLITHER_TIMEOUT_S}s"}
    except (json.JSONDecodeError, OSError) as exc:
        return [], {**stage, "status": "failed", "error": f"no slither JSON: {exc}"}
    if not doc.get("success"):
        return [], {**stage, "status": "failed", "error": str(doc.get("error"))[:2000]}
    out = []
    src_id = stage["source_id"]
    for det in (doc.get("results") or {}).get("detectors", []):
        check = det.get("check", "unknown")
        loc = {"path": _rel(path), **_anchor(det.get("elements") or [])}
        out.append(records.finding(
            source_id=src_id, build_id=build_id(src_id), location=loc,
            category=CATEGORY.get(check, check),
            scanner={"name": "slither", "version": version, "check": check,
                     "impact": det.get("impact"), "confidence": det.get("confidence")}))
    return out, {**stage, "status": "ok", "findings": len(out)}


def seed_findings(targets: List[Target]) -> List[Dict[str, Any]]:
    """One declared finding per approved fixture recipe (scanner: fixture-seed)."""
    out = []
    for t in targets:
        # finding_id form: fixture:<category>:<Contract>.<function>
        fn = t.seed_finding_id.rsplit(".", 1)[-1] if "." in t.seed_finding_id else None
        out.append(records.finding(
            finding_id=t.seed_finding_id, source_id=t.source_id, build_id=build_id(t.source_id),
            location={"path": _rel(t.source_path), "contract": t.contract, "function": fn, "lines": []},
            category=t.category,
            scanner={"name": "fixture-seed", "version": "1", "check": None, "impact": None,
                     "confidence": None, "recipe_case_id": t.case_id}))
    return out
