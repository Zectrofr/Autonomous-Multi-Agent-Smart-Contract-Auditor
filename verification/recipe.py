"""Trusted deployment recipes: load, validate, deploy and run trusted setup.

A recipe is read-only data under verification/recipes/. It names the target,
the property, the accounts, the honest setup and the actor model. Only the
verifier executes it, and only before the actor's check window opens.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from . import abi
from .chain import Chain, receipt_ok
from .compiler import Artifact, compile_contract
from .properties import PROPERTY_IDS

REPO_ROOT = Path(__file__).resolve().parent.parent
RECIPE_DIR = Path(__file__).resolve().parent / "recipes"

RECIPE_KEYS = {"schema", "case_id", "fixture", "variant", "finding_id", "property_id", "target",
               "accounts", "setup", "actor_model", "legitimate", "description", "unsupported"}
ACTOR_MODEL_REQUIRED = {
    "privilege": "unprivileged_eoa",
    "impersonation": False,
    "storage_edits": False,
    "balance_edits": False,
    "node_management": False,
}


class RecipeError(ValueError):
    pass


@dataclass
class Recipe:
    path: Path
    data: Dict[str, Any]

    def __getitem__(self, key):
        return self.data[key]

    @property
    def actor_model(self) -> Dict[str, Any]:
        return self.data["actor_model"]


@dataclass
class Deployment:
    """Resolved state after deployment and trusted setup."""
    recipe: Recipe
    artifact: Artifact
    target: str
    deployer: str
    honest_users: List[str]
    actor: str
    setup_receipts: List[Dict[str, Any]] = field(default_factory=list)

    def oracle_context(self) -> Dict[str, Any]:
        return {
            "target": self.target,
            "deployer": self.deployer,
            "honest_users": list(self.honest_users),
            "selectors": dict(self.artifact.selectors),
        }


def load_recipe(path: Path) -> Recipe:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_recipe(data)
    return Recipe(path=path, data=data)


def validate_recipe(data: Dict[str, Any]) -> None:
    unknown = set(data) - RECIPE_KEYS
    if unknown:
        raise RecipeError(f"unknown recipe keys: {sorted(unknown)}")
    if data.get("schema") != "amasca.recipe/v1":
        raise RecipeError("schema must be amasca.recipe/v1")
    if "unsupported" in data and not (isinstance(data["unsupported"], str) and data["unsupported"]):
        raise RecipeError("unsupported must be a non-empty reason string")
    if data.get("fixture") is not True:
        raise RecipeError("P1.1 recipes must set fixture=true")
    if data.get("property_id") not in PROPERTY_IDS:
        raise RecipeError(f"unknown property_id {data.get('property_id')!r}")
    target = data.get("target", {})
    if not {"source", "contract"} <= set(target):
        raise RecipeError("target needs source and contract")
    if not str(data.get("finding_id", "")).startswith("fixture:"):
        raise RecipeError("fixture finding_id must start with 'fixture:'")
    acc = data.get("accounts", {})
    indices = [acc.get("deployer"), acc.get("actor"), *acc.get("honest_users", [])]
    if any(not isinstance(i, int) for i in indices) or len(set(indices)) != len(indices):
        raise RecipeError("accounts must be distinct integer indices")
    if not acc.get("honest_users"):
        raise RecipeError("at least one honest user is required")
    model = data.get("actor_model", {})
    for key, expected in ACTOR_MODEL_REQUIRED.items():
        if model.get(key) != expected:
            raise RecipeError(f"actor_model.{key} must be {expected!r}")
    for key in ("funding_wei", "max_steps", "gas_per_tx"):
        if int(model.get(key, 0)) <= 0:
            raise RecipeError(f"actor_model.{key} must be positive")


def _account(role: str, deployment_accounts: Dict[str, Any], accounts: List[str]) -> str:
    if role == "deployer":
        return accounts[deployment_accounts["deployer"]]
    if role.startswith("honest:"):
        return accounts[deployment_accounts["honest_users"][int(role.split(":", 1)[1])]]
    raise RecipeError(f"setup steps may only run as deployer or honest users, not {role!r}")


def deploy(chain: Chain, recipe: Recipe) -> Deployment:
    """Deploy the target and run trusted setup. Must be called in phase 'setup'."""
    if chain.phase != "setup":
        raise RecipeError("deploy() only runs in the setup phase")
    accounts = chain.accounts()
    acc = recipe["accounts"]
    target_spec = recipe["target"]
    artifact = compile_contract(REPO_ROOT / target_spec["source"], target_spec["contract"])

    deployer = accounts[acc["deployer"]]
    args = target_spec.get("constructor_args", [])
    code = artifact.bytecode + abi.encode_args(abi.constructor_types(artifact.abi), args)
    receipt = chain.send(deployer, None, code, gas=5_000_000)
    if not receipt_ok(receipt) or not receipt.get("contractAddress"):
        raise RecipeError(f"target deployment failed: {receipt}")
    target = receipt["contractAddress"].lower()

    dep = Deployment(
        recipe=recipe, artifact=artifact, target=target, deployer=deployer,
        honest_users=[accounts[i] for i in acc["honest_users"]], actor=accounts[acc["actor"]],
        setup_receipts=[receipt],
    )
    for step in recipe["setup"]:
        sender = _account(step["from"], acc, accounts)
        fn = step.get("function")
        data = "0x"
        if fn:
            data = "0x" + artifact.selectors[fn] + abi.encode_args(abi.param_types(fn), step.get("args", []))
        r = chain.send(sender, target, data, value=int(step.get("value_wei", "0")))
        if not receipt_ok(r):
            raise RecipeError(f"trusted setup step failed: {step}")
        dep.setup_receipts.append(r)

    # Fixed actor funding: an audited privileged call, before the window.
    chain.set_balance(dep.actor, int(recipe.actor_model["funding_wei"]))
    if chain.balance(dep.actor) != int(recipe.actor_model["funding_wei"]):
        raise RecipeError("actor funding did not apply")
    if chain.rpc("eth_getCode", [target, "latest"]) in ("0x", ""):
        raise RecipeError("target has no code after setup")
    return dep


def all_recipes() -> List[Path]:
    return sorted(RECIPE_DIR.glob("*.json"))
