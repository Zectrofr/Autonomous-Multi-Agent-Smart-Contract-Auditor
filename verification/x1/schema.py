"""Validation for the X1 incident shortlist and per-incident recipes.

No network, no filesystem beyond the files passed in: these are pure checks so
the unit tests can run them offline.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

CLASSES = {"reentrancy", "access-control"}
# the two classes map to the P1 trusted oracles (checked at run time against
# verification.properties, not here, so this module stays import-light)
CLASS_PROPERTY = {
    "reentrancy": "HONEST-DEPOSITOR-SOLVENCY-02",
    "access-control": "ACCESS-INTEGRITY-02",
}
CHAINS = {"mainnet", "bsc", "polygon", "avalanche", "arbitrum", "optimism", "base"}
_ADDR = re.compile(r"^0x[0-9a-fA-F]{40}$")
_HASH = re.compile(r"^0x[0-9a-fA-F]{64}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_ID = re.compile(r"^x1-[a-z0-9]+(?:-[a-z0-9]+)*$")

REQUIRED = ("id", "rank", "class", "chain", "fork_block", "victim", "poc_path", "poc_sha256",
            "incident_date", "property_sketch", "self_contained_note")


class SchemaError(ValueError):
    pass


def validate_incident(e: Dict[str, Any]) -> None:
    for key in REQUIRED:
        if key not in e:
            raise SchemaError(f"incident missing {key!r}")
    if not _ID.match(str(e["id"])):
        raise SchemaError(f"bad incident id {e['id']!r}")
    if e["class"] not in CLASSES:
        raise SchemaError(f"{e['id']}: class must be one of {sorted(CLASSES)}")
    if e["chain"] not in CHAINS:
        raise SchemaError(f"{e['id']}: unknown chain {e['chain']!r}")
    if not isinstance(e["fork_block"], int) or e["fork_block"] <= 0:
        raise SchemaError(f"{e['id']}: fork_block must be a positive int")
    if not _ADDR.match(str(e["victim"])):
        raise SchemaError(f"{e['id']}: victim must be a 20-byte address")
    for opt in ("token_of_interest",):
        v = e.get(opt)
        if v is not None and not _ADDR.match(str(v)):
            raise SchemaError(f"{e['id']}: {opt} must be an address or null")
    tx = e.get("attack_tx")
    if tx is not None and not _HASH.match(str(tx)):
        raise SchemaError(f"{e['id']}: attack_tx must be a 32-byte hash or null")
    if not _SHA.match(str(e["poc_sha256"])):
        raise SchemaError(f"{e['id']}: poc_sha256 must be a sha256 hex digest")
    if not str(e["poc_path"]).startswith("src/test/") or ".." in str(e["poc_path"]):
        raise SchemaError(f"{e['id']}: poc_path must be a repo-relative src/test path")
    if not isinstance(e["rank"], int) or e["rank"] <= 0:
        raise SchemaError(f"{e['id']}: rank must be a positive int")


def validate_shortlist(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    if doc.get("schema") != "amasca.x1-incidents/v1":
        raise SchemaError("schema must be amasca.x1-incidents/v1")
    src = doc.get("source") or {}
    for key in ("repository", "revision", "license"):
        if not src.get(key):
            raise SchemaError(f"source.{key} is required (provenance)")
    incidents = doc.get("incidents")
    if not isinstance(incidents, list) or not incidents:
        raise SchemaError("incidents must be a non-empty list")
    ids, ranks = set(), set()
    for e in incidents:
        validate_incident(e)
        if e["id"] in ids:
            raise SchemaError(f"duplicate incident id {e['id']}")
        if e["rank"] in ranks:
            raise SchemaError(f"duplicate rank {e['rank']}")
        ids.add(e["id"])
        ranks.add(e["rank"])
    return incidents


# ----------------------------------------------------------------- recipe
RECIPE_REQUIRED = ("schema", "incident_id", "class", "property_id", "chain", "fork_block",
                   "victim", "actor_model", "reference", "stratum")


def validate_x1_recipe(recipe: Dict[str, Any], *, known_properties=None) -> None:
    """A per-incident X1 recipe. known_properties, when given, is the set of oracle
    ids the trusted set exposes (verification.properties.PROPERTY_IDS)."""
    for key in RECIPE_REQUIRED:
        if key not in recipe:
            raise SchemaError(f"x1 recipe missing {key!r}")
    if recipe["schema"] != "amasca.x1-recipe/v1":
        raise SchemaError("schema must be amasca.x1-recipe/v1")
    if recipe["stratum"] != "x1":
        raise SchemaError("stratum must be 'x1' (never merged into headline results)")
    cls = recipe["class"]
    if cls not in CLASSES:
        raise SchemaError(f"class must be one of {sorted(CLASSES)}")
    if recipe["property_id"] != CLASS_PROPERTY[cls]:
        raise SchemaError(f"class {cls} must use property {CLASS_PROPERTY[cls]}")
    if known_properties is not None and recipe["property_id"] not in known_properties:
        raise SchemaError(f"property {recipe['property_id']} is not a trusted oracle")
    ref = recipe["reference"]
    if not isinstance(ref, dict) or ref.get("evaluator_only") is not True:
        raise SchemaError("reference must be evaluator_only: true (the PoC is never shown to the agent)")
    if not isinstance(recipe["actor_model"], dict) or not recipe["actor_model"]:
        raise SchemaError("actor_model must be a non-empty object (predeclared, unprivileged)")
    if recipe["actor_model"].get("impersonation"):
        raise SchemaError("actor_model.impersonation must be false: no unauthorized test-time privilege")
