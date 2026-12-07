"""TEMPORARY P3 STOPGAP ADAPTER: to be replaced by Member 2's scanner (auditor/)
and ranker (triage/) through the shared Finding / RankedCandidate records.

Scan stage: run Slither on targets and turn its detectors into Finding records.

Each file is scanned with the solc its recipe pins. In container mode Slither runs in a pinned
local image (agent/docker/slither.Dockerfile) with no network and the pinned Linux solc mounted
read-only; otherwise host Slither uses the verified host solc (a prerelease host build is refused).
Every file gets a scan status: failed (with the error), zero_findings, or findings. A failed scan
never produces invented findings.

Seeds are a second, clearly named finding source: one Finding per approved recipe, scanner name
"fixture-seed" (P1 fixtures) or "case-seed" (case recipes). Seeds carry only what the recipe
already declares (category, contract); the scanner columns in the report come from Slither alone.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from evidence.canonical import canonical_sha256
from verification.recipe import REPO_ROOT
from verification import sandbox
from verification.toolchain import EVM_VERSION, SOLC_VERSION, ToolchainMissing, evm_version_for, host_solc_for_build

from . import records
from .targets import Target, source_id

SLITHER_TIMEOUT_S = 180
SLITHER_IMAGE = "amasca/slither:0.11.6"
# Local build of agent/docker/slither.Dockerfile (base image pinned by digest inside it).
SLITHER_IMAGE_ID = "sha256:d0f16b27016b9de8e0c9c36a3f71642b8903762e8ec6ea4e138eb2a3c22b8543"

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


def build_id(src_id: str, solc: str = SOLC_VERSION) -> str:
    return "build:sha256:" + canonical_sha256({"source_id": src_id, "solc": solc,
                                                "evm_version": evm_version_for(solc)})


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


def container_scanner() -> Optional[str]:
    """None if the pinned Slither image can run here, else the reason it cannot."""
    if sandbox.mode() != "container":
        return "isolation mode is host"
    proc = subprocess.run(["docker", "image", "inspect", SLITHER_IMAGE, "--format", "{{.Id}}"],
                          capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        return f"{SLITHER_IMAGE} not built (docker build -t {SLITHER_IMAGE} -f agent/docker/slither.Dockerfile agent/docker)"
    if proc.stdout.strip() != SLITHER_IMAGE_ID:
        return f"{SLITHER_IMAGE} is {proc.stdout.strip()}, pinned {SLITHER_IMAGE_ID}"
    return None


def scanner_record() -> Dict[str, Any]:
    reason = container_scanner()
    if reason is None:
        return {"mode": "container", "image": SLITHER_IMAGE, "image_id": SLITHER_IMAGE_ID,
                "version": "0.11.6", "network": "none"}
    return {"mode": "host", "version": slither_version(), "why_not_container": reason}


def _run_slither(path: Path, solc: str, rec: Dict[str, Any]) -> subprocess.CompletedProcess:
    if rec["mode"] == "container":
        name = sandbox._name("slither")
        argv = [*sandbox._hardening(name), "--network", "none", *sandbox._ro(path.parent.resolve(), "/src"),
                *sandbox._ro(Path(sandbox.solc_linux(solc)), "/opt/solc/solc"), "-w", "/tmp",
                "--entrypoint", "timeout", SLITHER_IMAGE, str(SLITHER_TIMEOUT_S), "slither",
                f"/src/{path.name}", "--solc", "/opt/solc/solc", "--json", "-"]
        return sandbox._run_bounded(argv, name, SLITHER_TIMEOUT_S + 30)
    return subprocess.run([sys.executable, "-m", "slither", str(path), "--solc", host_solc_for_build(solc),
                           "--json", "-"], capture_output=True, text=True, timeout=SLITHER_TIMEOUT_S,
                          cwd=REPO_ROOT)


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


def scan_file(path: Path, version, solc: str = SOLC_VERSION) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Returns (findings, stage record). status: failed | zero_findings | findings.

    version: the scanner record from scanner_record() (a plain version string is accepted for
    the host path, as before).
    """
    path = Path(path)
    rec = version if isinstance(version, dict) else {"mode": "host", "version": version}
    stage = {"path": _rel(path), "source_id": source_id(path), "scanner": "slither",
             "version": rec["version"], "scanner_mode": rec["mode"], "solc": solc}
    try:
        proc = _run_slither(path, solc, rec)
        doc = json.loads(proc.stdout)
    except subprocess.TimeoutExpired:
        return [], {**stage, "status": "failed", "error": f"slither exceeded {SLITHER_TIMEOUT_S}s"}
    except (ToolchainMissing, sandbox.SandboxError) as exc:
        return [], {**stage, "status": "failed", "error": str(exc)[:2000]}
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
            source_id=src_id, build_id=build_id(src_id, solc), location=loc,
            category=CATEGORY.get(check, check),
            scanner={"name": "slither", "version": rec["version"], "check": check,
                     "impact": det.get("impact"), "confidence": det.get("confidence")}))
    return out, {**stage, "status": "findings" if out else "zero_findings", "findings": len(out)}


def seed_findings(targets: List[Target]) -> List[Dict[str, Any]]:
    """One declared finding per approved recipe (scanner: fixture-seed or case-seed)."""
    out = []
    for t in targets:
        # fixture finding_id form: fixture:<category>:<Contract>.<function>; case ids carry no function
        fn = t.seed_finding_id.rsplit(".", 1)[-1] if t.kind == "fixture" and "." in t.seed_finding_id else None
        out.append(records.finding(
            finding_id=t.seed_finding_id, source_id=t.source_id, build_id=build_id(t.source_id, t.solc),
            location={"path": _rel(t.source_path), "contract": t.contract, "function": fn, "lines": []},
            category=t.category,
            scanner={"name": f"{t.kind}-seed", "version": "1", "check": None, "impact": None,
                     "confidence": None, "recipe_case_id": t.case_id}))
    return out
