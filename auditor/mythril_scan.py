"""Bounded Mythril adapter (guide step P2.1): one contract, one pinned Mythril, one terminal status.

    python -m auditor.mythril_scan --contract PATH --solc X [--timeout-s N] [--mode container|host]
                                   [--slither-findings JSON] [--source-id ID --build-id ID] --out DIR

Pin: the official image mythril/myth, tag and digest in auditor/mythril_pins.json (resolved from the
registry; kept out of the verifier's trusted set on purpose, so the lock is not touched).

Container mode: `docker run` of the image by digest, --network none, read-only root fs, tmpfs /tmp,
cap-drop ALL, no-new-privileges, memory / CPU / pids limits. The contract is copied into a fresh staging
directory that is mounted read-only (nothing else of the host is visible). The pinned linux solc for the
requested version (verification/solc_pins.json) is mounted read-only where py-solc-x looks for it
(SOLCX_BINARY_PATH), and `--solv X` is passed, so Mythril never downloads a compiler.
Host mode: `myth` from PATH with `--solv X` (Mythril's own solc resolution; recorded as such).

Time budget (separate from Slither's): Mythril's --execution-timeout / --create-timeout / --solver-timeout
bound the symbolic execution; a hard wall clock (coreutils `timeout` inside the container plus a host-side
kill of the container / process) bounds the whole run.

Terminal statuses (each with timings), never collapsed into one another:
  scanned            Mythril finished and its JSON parsed; findings_count >= 0 (0 is still "scanned")
  timeout            the hard wall clock fired; findings unknown (never zero findings, never a negative)
  build_error        Mythril reports a solc compilation error for the contract
  tool_error         Mythril crashed, was killed early, or gave unparsable / unsuccessful output
  unsupported        the requested solc is not pinned / not fetched, or no `myth` for host mode
  environment_error  the container runtime failed (Docker missing or not answering)
Only "scanned" carries findings. Findings are unverified scanner observations, not labels.

Findings: schema 0.1.0-proposal Finding records; ids from auditor.finding_records.identity (the same
function as the Slither path), over a semantic observation that leaves out solver-chosen values
(tx_sequence, gas), so repeated parses of the same output give the same ids. Category: "SWC-<id>"
(the Slither path's category space), else "mythril:<title>". Scanner entry: name "mythril", version,
rule_id SWC id, raw_record_ref into the kept raw output.

De-duplication against Slither: a Mythril finding merges into a Slither finding with the same
(source_id, location.path, start_line, category); the Slither record keeps its finding_id / build_id and
gains the Mythril scanner observation. Different source_id never merges (no join by file name).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from auditor.finding_records import canonical, identity
from schemas.proposal_validation import validate_proposal

PINS_PATH = Path(__file__).resolve().parent / "mythril_pins.json"
PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
IMAGE = f"{PINS['image']}@{PINS['index_digest']}"
MYTHRIL_VERSION = PINS["mythril_version"]
LIMITS = {"memory": "4g", "cpus": "2", "pids": 512, "tmp_mb": 512}
DEFAULT_TIMEOUT_S = 120
WALL_GRACE_S = 120          # compile + create phase + solver tail on top of --execution-timeout
KILL_GRACE_S = 30           # host-side kill after the in-container timeout
TRANSACTION_COUNT = 2
STATUSES = ("scanned", "timeout", "build_error", "tool_error", "unsupported", "environment_error")
BUILD_ERROR = re.compile(r"Solc experienced a fatal error|CompilerError|ParserError|DeclarationError|TypeError:|"
                         r"SyntaxError:|SolidityVersionMismatch|Source file requires different compiler version",
                         re.I)


class Unsupported(Exception):
    pass


# ------------------------------------------------------------------ command lines
def wall_clock_s(timeout_s: int) -> int:
    return int(timeout_s) + WALL_GRACE_S


def myth_args(target: str, solc: str, timeout_s: int) -> List[str]:
    return ["myth", "analyze", target, "-o", "json", "--solv", solc,
            "--execution-timeout", str(int(timeout_s)), "--create-timeout", str(min(int(timeout_s), 60)),
            "--solver-timeout", str(min(int(timeout_s), 10) * 1000), "-t", str(TRANSACTION_COUNT)]


def container_argv(stage: Path, name: str, solc: str, solc_path: Path, timeout_s: int, cname: str) -> List[str]:
    """Full `docker run` argv: pinned image by digest, no network, read-only mounts, limits."""
    return ["docker", "run", "--rm", "--name", cname, "--read-only",
            "--tmpfs", f"/tmp:rw,exec,size={LIMITS['tmp_mb']}m", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--user", "1000:1000",
            "--memory", LIMITS["memory"], "--memory-swap", LIMITS["memory"], "--cpus", LIMITS["cpus"],
            "--pids-limit", str(LIMITS["pids"]), "--network", "none",
            "--env", "HOME=/tmp", "--env", "MYTHRIL_DIR=/tmp/.mythril", "--env", "SOLCX_BINARY_PATH=/opt/solcx",
            "--mount", f"type=bind,source={Path(stage).resolve()},target=/src,readonly",
            "--mount", f"type=bind,source={Path(solc_path).resolve()},target=/opt/solcx/solc-v{solc},readonly",
            "--workdir", "/tmp", "--entrypoint", "timeout", IMAGE,
            "--kill-after=10", str(wall_clock_s(timeout_s)), *myth_args(f"/src/{name}", solc, timeout_s)]


def host_argv(target: Path, solc: str, timeout_s: int) -> List[str]:
    return myth_args(str(Path(target).resolve()), solc, timeout_s)


# ------------------------------------------------------------------ process runner (mocked in tests)
def _execute(argv: List[str], timeout: float, cname: Optional[str] = None) -> Tuple[Optional[int], str, str, bool]:
    """(returncode, stdout, stderr, timed_out). A host-side timeout kills the container / process."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout)
        return p.returncode, p.stdout, p.stderr, False
    except subprocess.TimeoutExpired as exc:
        if cname:
            try:
                subprocess.run(["docker", "rm", "-f", cname], capture_output=True, timeout=30)
            except (OSError, subprocess.SubprocessError):
                pass
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return None, out, err, True


def _docker_ready() -> Optional[str]:
    try:
        p = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True,
                           text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"docker CLI unusable: {exc}"
    return None if p.returncode == 0 else "Docker engine not running"


def _linux_solc(solc: str) -> Path:
    from verification.toolchain import ToolchainMissing, solc_linux
    try:
        return Path(solc_linux(solc))
    except ToolchainMissing as exc:
        raise Unsupported(str(exc)) from exc


def _host_version() -> str:
    try:
        p = subprocess.run(["myth", "version"], capture_output=True, text=True, timeout=60)
        m = re.search(r"v?(\d+\.\d+\.\d+)", p.stdout + p.stderr)
        return m.group(1) if m else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


# ------------------------------------------------------------------ parsing
def parse_output(stdout: str) -> Optional[dict]:
    """The `-o json` document, or None when the output is not one."""
    text = (stdout or "").strip()
    candidates = [text] + [ln.strip() for ln in reversed(text.splitlines()) if ln.strip().startswith("{")]
    for c in candidates:
        try:
            doc = json.loads(c)
        except ValueError:
            continue
        if isinstance(doc, dict) and "success" in doc and isinstance(doc.get("issues", []), list):
            return doc
    return None


def _swc(issue: dict) -> Optional[str]:
    raw = str(issue.get("swc-id") or "").strip().upper().replace("SWC-", "")
    return f"SWC-{raw}" if raw.isdigit() else None


def observation(issue: dict, source_path: str, target_name: str) -> dict:
    """Semantic Mythril observation: solver-chosen values (tx_sequence, gas) are left out."""
    keep = {k: issue.get(k) for k in ("swc-id", "title", "contract", "function", "severity", "address",
                                      "lineno", "code", "description")}
    keep["filename"] = source_path if issue.get("filename") else None

    def clean(v):
        if isinstance(v, str):
            return v.replace(f"/src/{target_name}", source_path)
        return v
    return {k: clean(v) for k, v in keep.items()}


def findings_from(doc: dict, source_id: str, build_id: str, source_path: str, target_name: str,
                  version: str, raw_ref: str) -> List[dict]:
    out: Dict[str, dict] = {}
    for i, issue in enumerate(doc.get("issues") or []):
        if not isinstance(issue, dict):
            raise ValueError(f"issue {i} is not an object")
        sem = observation(issue, source_path, target_name)
        fid = identity("finding", {"source_id": source_id, "build_id": build_id, "scanner": "mythril",
                                   "scanner_version": version, "observation": sem})
        swc = _swc(issue)
        scanner = {"name": "mythril", "version": version, "rule_id": swc or f"mythril:{issue.get('title') or 'unknown'}",
                   "raw_record_ref": f"{raw_ref}#/issues/{i}"}
        if fid in out:
            if scanner not in out[fid]["scanner"]:
                out[fid]["scanner"].append(scanner)
            continue
        line = issue.get("lineno")
        line = line if type(line) is int and line >= 1 else None
        rec = {"schema_version": "0.1.0-proposal", "finding_id": fid, "source_id": source_id,
               "build_id": build_id, "category": swc or f"mythril:{issue.get('title') or 'unknown'}",
               "location": {"path": source_path, "function": issue.get("function") or None,
                            "start_line": line, "end_line": line},
               "scanner": [scanner]}
        validate_proposal("Finding", rec)
        out[fid] = rec
    return [out[k] for k in sorted(out)]


def classify(code: Optional[int], stdout: str, stderr: str, timed_out: bool, elapsed: float,
             wall: float) -> Tuple[str, Optional[dict], str]:
    """(status, parsed document or None, reason)."""
    if timed_out or (code in (124, 137) and elapsed >= wall - 1):
        return "timeout", None, f"hard wall clock {wall:.0f} s exceeded"
    doc = parse_output(stdout)
    if doc is None:
        tail = (stderr or stdout or "").strip().splitlines()[-1:] or ["no output"]
        why = f"exit {code}, killed before finishing (memory limit?)" if code == 137 else f"exit {code}"
        return "tool_error", None, f"no Mythril JSON ({why}): {tail[0][:300]}"
    if doc.get("success") is True and doc.get("error") in (None, ""):
        return "scanned", doc, ""
    err = str(doc.get("error") or "success false without an error message")
    if BUILD_ERROR.search(err):
        return "build_error", doc, err[:600]
    return "tool_error", doc, err[:600]


# ------------------------------------------------------------------ de-duplication
def merge_with_slither(slither: List[dict], mythril: List[dict]) -> Tuple[List[dict], List[dict]]:
    """(merged findings, merge map). Key: (source_id, path, start_line, category); start_line None never merges."""
    merged = [json.loads(json.dumps(f)) for f in slither]
    by_key: Dict[tuple, List[dict]] = {}
    for f in sorted(merged, key=lambda r: r["finding_id"]):
        loc = f["location"]
        if loc.get("start_line") is not None:
            by_key.setdefault((f["source_id"], loc["path"], loc["start_line"], f["category"]), []).append(f)
    mapping = []
    for m in mythril:
        loc = m["location"]
        key = (m["source_id"], loc["path"], loc["start_line"], m["category"])
        hits = by_key.get(key) if loc["start_line"] is not None else None
        if hits:
            target = hits[0]
            for s in m["scanner"]:
                if s not in target["scanner"]:
                    target["scanner"].append(s)
            validate_proposal("Finding", target)
            mapping.append({"mythril_finding_id": m["finding_id"], "merged_into": target["finding_id"],
                            "key": list(key), "slither_candidates": [h["finding_id"] for h in hits]})
        else:
            merged.append(m)
            mapping.append({"mythril_finding_id": m["finding_id"], "merged_into": None, "key": list(key)})
    return merged, mapping


def load_findings(path: Path) -> List[dict]:
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        return []
    try:
        doc = json.loads(text)
        rows = doc if isinstance(doc, list) else doc.get("findings", [])
    except ValueError:
        rows = [json.loads(ln) for ln in text.splitlines() if ln.strip()]
    for r in rows:
        validate_proposal("Finding", r)
    return rows


# ------------------------------------------------------------------ one contract
def default_ids(raw: bytes, source_path: str, solc: str) -> Tuple[str, str]:
    sid = identity("source", {"files": [{"path": source_path, "sha256": hashlib.sha256(raw).hexdigest(),
                                         "size": len(raw)}]})
    bid = identity("build", {"source_id": sid, "compiler_version": solc,
                             "builder": "mythril-internal solc (--solv)", "evm_version": None})
    return sid, bid


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def scan(contract: Path, solc: str, out: Path, *, timeout_s: int = DEFAULT_TIMEOUT_S, mode: str = "container",
         source_id: Optional[str] = None, build_id: Optional[str] = None, source_path: Optional[str] = None,
         slither_findings: Optional[List[dict]] = None) -> dict:
    """Run Mythril once on one contract and write record.json (+ findings) under out. Never raises for
    tool behaviour: every outcome is one of STATUSES."""
    contract, out = Path(contract), Path(out)
    if mode not in ("container", "host"):
        raise ValueError("mode must be container or host")
    if not re.fullmatch(r"\d+\.\d+\.\d+", solc) or not 1 <= int(timeout_s) <= 3600:
        raise ValueError("solc must be X.Y.Z and timeout-s in 1..3600")
    out.mkdir(parents=True, exist_ok=True)
    raw = contract.read_bytes()
    source_path = source_path or contract.name
    dsid, dbid = default_ids(raw, source_path, solc)
    source_id, build_id = source_id or dsid, build_id or dbid
    wall = wall_clock_s(timeout_s)
    rec = {"scanner": "mythril", "mode": mode, "contract": source_path,
           "contract_sha256": hashlib.sha256(raw).hexdigest(), "source_id": source_id, "build_id": build_id,
           "solc": solc, "execution_timeout_s": int(timeout_s), "hard_wall_s": wall,
           "transaction_count": TRANSACTION_COUNT, "status": None, "reason": "", "findings_count": None,
           "started_at": _now(), "timings": {}}
    if mode == "container":
        rec.update(image=IMAGE, image_tag=f"{PINS['image']}:{PINS['tag']}", version=MYTHRIL_VERSION,
                   network="none", limits=dict(LIMITS))
    t0 = time.monotonic()
    try:
        if mode == "container":
            solc_path = _linux_solc(solc)
            why = _docker_ready()
            if why:
                rec.update(status="environment_error", reason=why)
                return _finish(rec, out, t0)
            stage = out / "stage"
            shutil.rmtree(stage, ignore_errors=True)
            stage.mkdir()
            shutil.copyfile(contract, stage / contract.name)
            cname = "amasca-mythril-" + os.urandom(5).hex()
            argv = container_argv(stage, contract.name, solc, solc_path, timeout_s, cname)
            rec["command"] = argv
            code, so, se, timed_out = _execute(argv, wall + KILL_GRACE_S, cname)
            target_name = contract.name
        else:
            if shutil.which("myth") is None:
                raise Unsupported("host mode: `myth` is not on PATH")
            rec["version"] = _host_version()
            rec["solc_resolution"] = "mythril --solv (py-solc-x on the host)"
            argv = ["timeout", str(wall), *host_argv(contract, solc, timeout_s)] if shutil.which("timeout") and os.name != "nt" \
                else host_argv(contract, solc, timeout_s)
            rec["command"] = argv
            code, so, se, timed_out = _execute(argv, wall)
            target_name = contract.name
    except Unsupported as exc:
        rec.update(status="unsupported", reason=str(exc)[:600])
        return _finish(rec, out, t0)
    except OSError as exc:
        rec.update(status="environment_error", reason=f"{type(exc).__name__}: {exc}"[:600])
        return _finish(rec, out, t0)
    rec["timings"]["mythril_s"] = round(time.monotonic() - t0, 3)
    rec["exit_code"] = code
    raw_out = (so or "").encode("utf-8")
    raw_ref = f"raw/mythril-{hashlib.sha256(raw_out).hexdigest()}.json"
    (out / "raw").mkdir(exist_ok=True)
    (out / raw_ref).write_bytes(raw_out)
    (out / "stderr.txt").write_text((se or "")[-20000:], encoding="utf-8")
    rec["raw_output_ref"] = raw_ref
    status, doc, reason = classify(code, so, se, timed_out, rec["timings"]["mythril_s"], wall)
    rec.update(status=status, reason=reason)
    if status == "scanned":
        try:
            found = findings_from(doc, source_id, build_id, source_path, target_name, rec["version"], raw_ref)
        except ValueError as exc:
            rec.update(status="tool_error", reason=f"unusable issue records: {exc}"[:600])
            return _finish(rec, out, t0)
        rec.update(findings_count=len(found), raw_issues=len(doc.get("issues") or []))
        (out / "findings.jsonl").write_bytes(b"".join(canonical(f) + b"\n" for f in found))
        if slither_findings is not None:
            merged, mapping = merge_with_slither(slither_findings, found)
            (out / "merged-findings.jsonl").write_bytes(b"".join(canonical(f) + b"\n" for f in merged))
            (out / "merge-map.json").write_bytes(canonical(mapping))
            rec["merge"] = {"slither_findings": len(slither_findings), "mythril_findings": len(found),
                            "merged_into_slither": sum(1 for m in mapping if m["merged_into"]),
                            "kept_separate": sum(1 for m in mapping if not m["merged_into"]),
                            "result_findings": len(merged)}
    return _finish(rec, out, t0)


def _finish(rec: dict, out: Path, t0: float) -> dict:
    rec["timings"]["total_s"] = round(time.monotonic() - t0, 3)
    rec["finished_at"] = _now()
    assert rec["status"] in STATUSES
    (out / "record.json").write_text(json.dumps(rec, indent=2, sort_keys=True), encoding="utf-8")
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--contract", type=Path, required=True)
    ap.add_argument("--solc", required=True, help="solc version X.Y.Z (must be pinned)")
    ap.add_argument("--timeout-s", type=int, default=DEFAULT_TIMEOUT_S, help="Mythril --execution-timeout")
    ap.add_argument("--mode", choices=("container", "host"), default="container")
    ap.add_argument("--slither-findings", type=Path, help="Slither Finding records (JSON list or JSONL)")
    ap.add_argument("--source-id")
    ap.add_argument("--build-id")
    ap.add_argument("--source-path", help="location.path for the Findings (default: the file name)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    slither = load_findings(a.slither_findings) if a.slither_findings else None
    rec = scan(a.contract, a.solc, a.out, timeout_s=a.timeout_s, mode=a.mode, source_id=a.source_id,
               build_id=a.build_id, source_path=a.source_path, slither_findings=slither)
    print(json.dumps({k: rec.get(k) for k in ("status", "reason", "findings_count", "merge", "timings")},
                     indent=2))
    return 0 if rec["status"] == "scanned" else 2


if __name__ == "__main__":
    sys.exit(main())
