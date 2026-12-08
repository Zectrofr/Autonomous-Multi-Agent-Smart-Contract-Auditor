"""X1 fork-replay harness skeleton.

    python -m verification.x1 run --incident <id> [--fork-url URL]

Behaviour today (preparation stage):
  - Loads and validates the shortlist and the named incident.
  - Derives a per-incident X1 recipe (amasca.x1-recipe/v1) that binds the trusted
    oracle for the incident's class and marks the reference PoC evaluator-only.
  - The fork URL is taken from --fork-url or $ARCHIVE_RPC_URL. Without it the harness
    REFUSES cleanly (exit 2) and runs no node: X1.2/X1.3 need an archive endpoint.
  - With a URL, it opens the pinned fork inside the existing container isolation,
    through the read-only RPC proxy, and confirms the victim has code at the block.
    The reference replay and the blind evaluation (X1.2/X1.3) are not implemented
    here; the harness exits with a clear "prepared, not yet implemented" message so
    no run is ever mistaken for a confirmed result.

Nothing here writes to the frozen headline artifacts. Credentials never reach
generated code; only the trusted harness reads the URL.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from .schema import CLASS_PROPERTY, validate_shortlist, validate_x1_recipe

HERE = Path(__file__).resolve().parent
INCIDENTS = HERE / "incidents.json"
FORK_ENV = "ARCHIVE_RPC_URL"

# Read-only methods the proxy forwards for a fork replay. No node-management or
# state-write method is allowed through to generated code.
FORK_READ_METHODS = [
    "eth_chainId", "eth_blockNumber", "eth_getCode", "eth_getBalance",
    "eth_getStorageAt", "eth_getProof", "eth_call", "eth_getTransactionReceipt",
    "eth_getTransactionByHash", "eth_getBlockByNumber", "net_version",
]

DEFAULT_ACTOR_MODEL = {
    "privilege": "unprivileged_eoa",
    "funding_wei": "10000000000000000000",
    "max_steps": 8,
    "gas_per_tx": 8000000,
    "impersonation": False,
    "storage_edits": False,
    "balance_edits": False,
    "node_management": False,
}


class X1Refusal(RuntimeError):
    """A clean refusal (missing archive RPC, etc.): exit code 2, not a crash."""


def load_incidents() -> Dict[str, Any]:
    doc = json.loads(INCIDENTS.read_text(encoding="utf-8"))
    validate_shortlist(doc)
    return doc


def find_incident(doc: Dict[str, Any], incident_id: str) -> Dict[str, Any]:
    for e in doc["incidents"]:
        if e["id"] == incident_id:
            return e
    known = ", ".join(e["id"] for e in doc["incidents"])
    raise X1Refusal(f"unknown incident {incident_id!r}; known: {known}")


def build_recipe(incident: Dict[str, Any]) -> Dict[str, Any]:
    cls = incident["class"]
    recipe = {
        "schema": "amasca.x1-recipe/v1",
        "stratum": "x1",
        "incident_id": incident["id"],
        "class": cls,
        "property_id": CLASS_PROPERTY[cls],
        "chain": incident["chain"],
        "fork_block": incident["fork_block"],
        "victim": incident["victim"],
        "token_of_interest": incident.get("token_of_interest"),
        "actor_model": dict(DEFAULT_ACTOR_MODEL),
        "reference": {
            "evaluator_only": True,
            "poc_path": incident["poc_path"],
            "poc_sha256": incident["poc_sha256"],
            "note": "DeFiHackLabs PoC, referenced by path+sha only; used as a reference trigger, never shown to the agent.",
        },
        "property_sketch": incident["property_sketch"],
    }
    try:
        from verification.properties import PROPERTY_IDS
        validate_x1_recipe(recipe, known_properties=set(PROPERTY_IDS))
    except ImportError:
        validate_x1_recipe(recipe)
    return recipe


def resolve_fork_url(cli_url: Optional[str]) -> str:
    url = cli_url or os.environ.get(FORK_ENV)
    if not url:
        raise X1Refusal(
            f"no archive RPC endpoint: pass --fork-url or set ${FORK_ENV}. "
            "X1.2/X1.3 need archive reads (eth_getProof / historical eth_call) at the pinned "
            "block; see docs/member1/x1-prep-handoff.md for what to provide. The PoC is kept "
            "evaluator-only and credentials are never exposed to generated code."
        )
    if not (url.startswith("http://") or url.startswith("https://")):
        raise X1Refusal("--fork-url must be an http(s) endpoint")
    return url


def run(incident_id: str, fork_url: Optional[str], *, run_id: Optional[str] = None) -> int:
    doc = load_incidents()
    incident = find_incident(doc, incident_id)
    recipe = build_recipe(incident)
    run_id = run_id or f"x1-{incident_id}"
    recipe_digest = hashlib.sha256(json.dumps(recipe, sort_keys=True).encode()).hexdigest()[:12]
    print(f"incident:   {incident_id} ({incident['class']} on {incident['chain']} @ {incident['fork_block']})")
    print(f"property:   {recipe['property_id']}")
    print(f"victim:     {incident['victim']}")
    print(f"reference:  {incident['poc_path']} (evaluator-only, sha256 {incident['poc_sha256'][:12]})")
    print(f"recipe:     amasca.x1-recipe/v1 {recipe_digest} stratum=x1 (kept out of headline results)")

    url = resolve_fork_url(fork_url)   # raises X1Refusal with exit 2 when absent

    # With a URL present: open the pinned fork inside container isolation via the
    # read-only proxy and confirm the victim has code. This is the X1.1 archive-read
    # check; the reference replay (X1.2) and the blind run (X1.3) are not built yet.
    from verification import sandbox
    if sandbox.mode() != "container":
        raise X1Refusal("X1 fork replay requires container isolation (AMASCA_ISOLATION=container); "
                        "a historical fork must not run as an unisolated host process")
    anvil_args = ["--fork-url", url, "--fork-block-number", str(incident["fork_block"])]
    print(f"forking:    {incident['chain']} @ {incident['fork_block']} through the read-only RPC proxy ...")
    from verification.chain import _post
    with sandbox.ContainerAnvil(anvil_args, FORK_READ_METHODS) as node:
        code = _post(node.url, "eth_getCode", [incident["victim"], "latest"])
        has_code = isinstance(code, str) and code not in ("0x", "")
        print(f"victim code at block: {'present' if has_code else 'ABSENT'}")
        if not has_code:
            raise X1Refusal("victim has no code at the pinned block; check the incident's state manifest")
    print("X1.1 archive-read check OK. X1.2 reference replay and X1.3 blind run are prepared "
          "but not yet implemented; no CONFIRMED result is produced.")
    return 3   # prepared, not implemented: distinct from success (0) and refusal (2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m verification.x1", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="prepare/validate a fork replay for one incident")
    r.add_argument("--incident", required=True)
    r.add_argument("--fork-url", default=None, help=f"archive RPC endpoint (else ${FORK_ENV})")
    r.add_argument("--run-id", default=None)
    lst = sub.add_parser("list", help="list the shortlist")
    lst.add_argument("--class", dest="cls", default=None)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            doc = load_incidents()
            for e in sorted(doc["incidents"], key=lambda x: x["rank"]):
                if a.cls and e["class"] != a.cls:
                    continue
                print(f"{e['rank']:2d}  {e['id']:28s} {e['class']:14s} {e['chain']:10s} @{e['fork_block']}")
            return 0
        return run(a.incident, a.fork_url, run_id=a.run_id)
    except X1Refusal as exc:
        print(f"X1 refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
