"""Independent re-decision from an evidence bundle on disk.

    python -m verification.redecide <attempt_dir>

Runs the validator, then re-derives each route B run from its own files
(oracle.json, attribution.json, receipts.json, traces/, observations.json,
transactions.json) instead of the summary the attempt wrote into the
manifest, and applies the same decision rules. Prints canonical JSON
{"valid", "errors", "verdict", "reason_code", "explanation"}; exit 0 when a
decision was formed, 2 on bad arguments. It never runs a chain.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence.canonical import canonical_bytes, canonical_sha256
from evidence.validate import validate

from .decide import decide


def _load(path: Path) -> Any:
    return json.loads(path.read_bytes().decode("utf-8"))


def _run_from_files(attempt_dir: Path, run: Dict[str, Any]) -> Dict[str, Any]:
    d = attempt_dir / run.get("dir", "")
    out: Dict[str, Any] = {"run": run.get("run"), "violated": None, "attribution_ok": False,
                           "evidence_complete": False, "observation_digest": None}
    try:
        oracle = _load(d / "oracle.json")
        attribution = _load(d / "attribution.json")
        receipts = _load(d / "receipts.json")
        observations = _load(d / "observations.json")
        txs = _load(d / "transactions.json")
    except (OSError, ValueError):
        return out
    n = len(txs.get("tx_hashes", []))
    traces_ok = all((d / "traces" / f"step-{i}.json").is_file() for i in range(n))
    out["violated"] = bool(oracle.get("violated"))
    out["attribution_ok"] = bool(attribution.get("ok"))
    out["attribution_checks"] = attribution.get("checks")
    out["evidence_complete"] = (len(receipts) == n and all(r is not None for r in receipts) and traces_ok)
    out["observation_digest"] = canonical_sha256({
        "observations": observations, "oracle": oracle,
        "steps": [{k: s.get(k) for k in ("index", "op", "status", "function", "contract", "gas_used")}
                  for s in txs.get("steps", [])]})
    return out


def redecide(attempt_dir: Path) -> Dict[str, Any]:
    attempt_dir = Path(attempt_dir)
    errors = validate(attempt_dir)
    try:
        manifest = _load(attempt_dir / "manifest.json")
    except (OSError, ValueError):
        manifest = {}
    routes = manifest.get("routes") or {}
    runs: List[Dict[str, Any]] = [_run_from_files(attempt_dir, r) for r in routes.get("B") or []]
    a = routes.get("A")
    route_a: Optional[Dict[str, Any]] = None if a is None else {"completed": a.get("completed"),
                                                                "violated": a.get("violated")}
    pinned = ((manifest.get("decision") or {}).get("scope") or {}).get("recipe_pinned") is True
    d = decide(runs, route_a, errors, recipe_pinned=pinned)
    return {"valid": not errors, "errors": errors, "verdict": d["verdict"], "reason_code": d["reason_code"],
            "explanation": d["explanation"]}


def main(argv: List[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m verification.redecide <attempt_dir>", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(canonical_bytes(redecide(Path(argv[0]))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
