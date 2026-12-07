"""trusted_set_sha256: one hash over every trusted input of a check.

Members (role -> file), all repo-relative POSIX paths:
  oracle            verification/properties/<oracle>.py
  property_registry verification/properties/__init__.py
  recipe            the recipe JSON
  fixture_source    the recipe's target source
  trusted_code      chain.py and the harness / replay code listed in TRUSTED_CODE

Entry = {"role", "path", "sha256"} over raw file bytes. The set hash is
sha256(canonical JSON of the entries sorted by path). oracle_id is unchanged
and still hashes only the oracle file.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

from evidence.canonical import canonical_sha256, sha256_file

from .properties import oracle_path

REPO_ROOT = Path(__file__).resolve().parent.parent

TRUSTED_CODE = (
    "verification/chain.py",
    "verification/harness.py",
    "verification/recipe.py",
    "verification/proposal.py",
    "verification/compiler.py",
    "verification/abi.py",
    "verification/verdicts.py",
    "verification/replay.py",
    "verification/forge_route.py",
    "verification/forge/foundry.toml",
    "verification/policy.py",
    "verification/decide.py",
    "verification/attempt.py",
    "evidence/canonical.py",
    "evidence/manifest.py",
    "evidence/validate.py",
    "verification/trusted_set.py",
    "verification/lock.py",
    "verification/redecide.py",
    "verification/toolchain.py",
    "verification/solc_pins.json",
    "verification/sandbox.py",
    "verification/keystore.py",
    "verification/rpc_proxy.py",
)


def _rel(path: Path) -> str:
    return Path(path).resolve().relative_to(REPO_ROOT).as_posix()


def trusted_set_entries(property_id: str, recipe_path: Path) -> List[Dict[str, str]]:
    recipe_path = Path(recipe_path).resolve()
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    if recipe.get("property_id") != property_id:
        raise ValueError("recipe property_id does not match")
    members = [
        ("oracle", oracle_path(property_id)),
        ("property_registry", REPO_ROOT / "verification/properties/__init__.py"),
        ("recipe", recipe_path),
        ("fixture_source", REPO_ROOT / recipe["target"]["source"]),
    ] + [("trusted_code", REPO_ROOT / rel) for rel in TRUSTED_CODE]
    entries = [{"role": role, "path": _rel(p), "sha256": sha256_file(p)} for role, p in members]
    return sorted(entries, key=lambda e: e["path"])


def set_sha256(entries: List[Dict[str, str]]) -> str:
    return canonical_sha256(sorted(entries, key=lambda e: e["path"]))


def trusted_set_sha256(property_id: str, recipe_path: Path) -> str:
    return set_sha256(trusted_set_entries(property_id, recipe_path))
