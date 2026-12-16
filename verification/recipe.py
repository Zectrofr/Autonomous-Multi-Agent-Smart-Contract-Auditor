"""Trusted deployment recipes: load, validate, deploy and run trusted setup.

A recipe is read-only data. It names the target, the property, the accounts,
the honest setup and the actor model. Only the verifier executes it, and only
before the actor's check window opens.

  amasca.recipe/v1  the P1 fixtures under verification/recipes/
  amasca.recipe/v2  benchmark cases under verification/cases/<case>/, rendered
                    from a template (verification/templates/) plus a small case
                    JSON. Adds: target.solc / target.evm_version / target.value_wei,
                    aux deployments (helper contracts the deployer creates first),
                    property_params, family_id and a review block.
A v2 recipe starts UNREVIEWED. It can run, but reviewed() is False until
review.status is REVIEWED with a named reviewer, or AUTO_VALIDATED by the automated
validator (verification.auto_validate, reviewer "automated-validation-v1"), and the
attempt treats it as unpinned (never CONFIRMED) until it is also in trusted_set.lock.json.

Argument placeholders in constructor args and setup steps (recipes only):
  $deployer  $honest:<i>  $aux:<name>  $target
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import abi
from .chain import ACTOR_GAS_PRICE_WEI, BLOCK_TIMESTAMP_INTERVAL_S, Chain, receipt_ok
from .compiler import Artifact, compile_contract
from .properties import PROPERTY_IDS

REPO_ROOT = Path(__file__).resolve().parent.parent
RECIPE_DIR = Path(__file__).resolve().parent / "recipes"

RECIPE_KEYS = {"schema", "case_id", "fixture", "variant", "finding_id", "property_id", "target",
               "accounts", "setup", "actor_model", "legitimate", "description", "unsupported"}
RECIPE_V2_KEYS = RECIPE_KEYS | {"template", "family_id", "aux", "property_params", "review", "time", "generation"}
# Per-step timestamp policy (recipe-declared, never from a proposal): every check-window step
# runs step_delay_s seconds after the previous one, in both routes.
MAX_STEP_DELAY_S = 365 * 24 * 3600
TARGET_KEYS = {"source", "contract", "constructor_args", "solc", "evm_version", "value_wei"}
REVIEW_STATUSES = ("UNREVIEWED", "REVIEWED", "AUTO_VALIDATED")
# AUTO_VALIDATED is set only by verification.auto_validate (case recipes) and always names this validator.
AUTO_VALIDATOR = "automated-validation-v1"
# AUTO_VALIDATED for a GENERATED recipe (kind "generated") is set only by verification.generated_validate and
# always names this validator, never a person. A case recipe may never carry it; a generated one may never
# carry AUTO_VALIDATOR (v1).
AUTO_VALIDATOR_V2 = "automated-validation-v2"
GENERATOR_VERSION = "generated-recipes-v1"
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
    actor_funding: Dict[str, str] = field(default_factory=dict)

    aux: Dict[str, str] = field(default_factory=dict)

    def oracle_context(self) -> Dict[str, Any]:
        return {
            "target": self.target,
            "deployer": self.deployer,
            "actor": self.actor,
            "honest_users": list(self.honest_users),
            "selectors": dict(self.artifact.selectors),
            "params": dict(self.recipe.data.get("property_params") or {}),
        }


def load_recipe(path: Path) -> Recipe:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_recipe(data)
    return Recipe(path=path, data=data)


def is_generated(data: Optional[Dict[str, Any]]) -> bool:
    """True for a generated recipe (a generation block with kind "generated")."""
    gen = (data or {}).get("generation") or {}
    return gen.get("kind") == "generated"


GENERATION_KEYS = {"kind", "template", "generator_version", "corpus", "inferences", "control"}
GENERATION_CORPUS_KEYS = {"source_id", "split", "family_id", "finding_ids", "category"}


def validate_generation(gen: Any) -> None:
    """A generation block: kind "generated", a template id, the generator version, the corpus provenance
    (source_id + split + family_id + finding ids, never a file or contract name) and the recorded inferences."""
    if not isinstance(gen, dict):
        raise RecipeError("generation must be an object")
    unknown = set(gen) - GENERATION_KEYS
    if unknown:
        raise RecipeError(f"unknown generation keys: {sorted(unknown)}")
    if gen.get("kind") != "generated":
        raise RecipeError("generation.kind must be 'generated'")
    if not gen.get("template"):
        raise RecipeError("generation.template is required")
    if not gen.get("generator_version"):
        raise RecipeError("generation.generator_version is required")
    corpus = gen.get("corpus")
    if not isinstance(corpus, dict) or not {"source_id", "split", "family_id"} <= set(corpus):
        raise RecipeError("generation.corpus needs source_id, split, family_id")
    if set(corpus) - GENERATION_CORPUS_KEYS:
        raise RecipeError(f"unknown generation.corpus keys: {sorted(set(corpus) - GENERATION_CORPUS_KEYS)}")
    if not isinstance(gen.get("inferences"), dict) or not gen["inferences"]:
        raise RecipeError("generation.inferences must record how each slot was filled")


def review_accepted(review: Optional[Dict[str, Any]], generation: Optional[Dict[str, Any]] = None) -> bool:
    """A review block that lets a recipe confirm: REVIEWED by a named person, or AUTO_VALIDATED by the
    automated validator. A GENERATED recipe (generation.kind == "generated") is accepted by the v2 validator
    (automated-validation-v2) only; a case recipe by the v1 validator only. Pass the recipe's generation block
    so the right validator is required for each kind."""
    review = review or {}
    who = str(review.get("reviewer") or "").strip()
    generated = (generation or {}).get("kind") == "generated"
    if review.get("status") == "REVIEWED":
        return bool(who) and who not in (AUTO_VALIDATOR, AUTO_VALIDATOR_V2)
    if review.get("status") == "AUTO_VALIDATED":
        return who == (AUTO_VALIDATOR_V2 if generated else AUTO_VALIDATOR)
    return False


def reviewed(recipe: "Recipe") -> bool:
    """v1 fixture recipes were reviewed in P1; a v2 recipe needs an accepted review block."""
    if recipe.data.get("schema") == "amasca.recipe/v1":
        return True
    return review_accepted(recipe.data.get("review"), recipe.data.get("generation"))


def step_delay_s(recipe: "Recipe") -> Optional[int]:
    """The recipe's per-step delay, or None (no time policy: one block per step, 1 s apart in
    route B, one timestamp for the whole window in route A)."""
    return (recipe.data.get("time") or {}).get("step_delay_s")


def actor_funding(recipe: "Recipe") -> Dict[str, str]:
    """Route B actor funding (B5-1): funding_wei is the spendable amount in both routes. Route B
    adds a fixed gas allowance so the actor's signed transactions can pay gas at the fixed actor
    gas price; route A (forge prank) pays no gas and gets funding_wei only."""
    model = recipe.actor_model
    allowance = int(model["max_steps"]) * int(model["gas_per_tx"]) * ACTOR_GAS_PRICE_WEI
    return {"funding_wei": str(int(model["funding_wei"])), "gas_allowance_wei": str(allowance),
            "gas_price_wei": str(ACTOR_GAS_PRICE_WEI),
            "route_b_balance_wei": str(int(model["funding_wei"]) + allowance)}


def solc_of(recipe: "Recipe") -> Optional[str]:
    return recipe["target"].get("solc")


def validate_recipe(data: Dict[str, Any]) -> None:
    schema = data.get("schema")
    if schema not in ("amasca.recipe/v1", "amasca.recipe/v2"):
        raise RecipeError("schema must be amasca.recipe/v1 or amasca.recipe/v2")
    unknown = set(data) - (RECIPE_KEYS if schema == "amasca.recipe/v1" else RECIPE_V2_KEYS)
    if unknown:
        raise RecipeError(f"unknown recipe keys: {sorted(unknown)}")
    if "unsupported" in data and not (isinstance(data["unsupported"], str) and data["unsupported"]):
        raise RecipeError("unsupported must be a non-empty reason string")
    if data.get("property_id") not in PROPERTY_IDS:
        raise RecipeError(f"unknown property_id {data.get('property_id')!r}")
    target = data.get("target", {})
    if not {"source", "contract"} <= set(target):
        raise RecipeError("target needs source and contract")
    if schema == "amasca.recipe/v1":
        if data.get("fixture") is not True:
            raise RecipeError("P1.1 recipes must set fixture=true")
        if not str(data.get("finding_id", "")).startswith("fixture:"):
            raise RecipeError("fixture finding_id must start with 'fixture:'")
        if set(target) - {"source", "contract", "constructor_args"}:
            raise RecipeError("v1 target allows source, contract, constructor_args")
    else:
        if set(target) - TARGET_KEYS:
            raise RecipeError(f"unknown target keys: {sorted(set(target) - TARGET_KEYS)}")
        gen = is_generated(data)
        prefix = "gen:" if gen else "case:"
        if not str(data.get("finding_id", "")).startswith(prefix):
            raise RecipeError(f"{'generated' if gen else 'case'} finding_id must start with {prefix!r}")
        if not str(data.get("family_id", "")).startswith("fam:"):
            raise RecipeError("v2 recipes need family_id fam:<...>")
        if gen:
            validate_generation(data["generation"])
        review = data.get("review")
        if not isinstance(review, dict) or review.get("status") not in REVIEW_STATUSES:
            raise RecipeError(f"review.status must be one of {REVIEW_STATUSES}")
        who = str(review.get("reviewer") or "").strip()
        want_validator = AUTO_VALIDATOR_V2 if gen else AUTO_VALIDATOR
        other_validator = AUTO_VALIDATOR if gen else AUTO_VALIDATOR_V2
        if review["status"] == "AUTO_VALIDATED" and who != want_validator:
            raise RecipeError(f"AUTO_VALIDATED on a {'generated' if gen else 'case'} recipe needs reviewer "
                              f"{want_validator!r}")
        if review["status"] == "REVIEWED" and who in (AUTO_VALIDATOR, AUTO_VALIDATOR_V2):
            raise RecipeError(f"{who!r} is not a person: use status AUTO_VALIDATED")
        if not gen and other_validator == AUTO_VALIDATOR_V2 and who == AUTO_VALIDATOR_V2:
            raise RecipeError(f"{AUTO_VALIDATOR_V2!r} validates generated recipes only")
        if "time" in data:
            tp = data["time"]
            if not isinstance(tp, dict) or set(tp) != {"step_delay_s"}                     or not isinstance(tp["step_delay_s"], int) or not 1 <= tp["step_delay_s"] <= MAX_STEP_DELAY_S:
                raise RecipeError(f"time must be {{\"step_delay_s\": 1..{MAX_STEP_DELAY_S}}}")
        for aux in data.get("aux", []):
            if set(aux) - {"name", "contract", "constructor_args"} or not str(aux.get("name", "")).isidentifier():
                raise RecipeError(f"bad aux deployment {aux}")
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


def resolve_arg(value: Any, acc: Dict[str, Any], accounts: List[str], aux: Dict[str, str],
                target: Optional[str] = None) -> Any:
    """Recipe placeholders -> addresses. Literals pass through."""
    if not (isinstance(value, str) and value.startswith("$")):
        return value
    if value == "$deployer" or value.startswith("$honest:"):
        return _account(value[1:], acc, accounts)
    if value.startswith("$aux:") and value[5:] in aux:
        return aux[value[5:]]
    if value == "$target" and target:
        return target
    raise RecipeError(f"unknown or unavailable recipe placeholder {value!r}")


def deploy(chain: Chain, recipe: Recipe) -> Deployment:
    """Deploy the target and run trusted setup. Must be called in phase 'setup'."""
    if chain.phase != "setup":
        raise RecipeError("deploy() only runs in the setup phase")
    # Deterministic block time (audited node-management call, before anything is deployed).
    chain.rpc("anvil_setBlockTimestampInterval", [BLOCK_TIMESTAMP_INTERVAL_S])
    accounts = chain.accounts()
    acc = recipe["accounts"]
    target_spec = recipe["target"]
    src = REPO_ROOT / target_spec["source"]
    version, evm = target_spec.get("solc"), target_spec.get("evm_version")
    artifact = compile_contract(src, target_spec["contract"], version, evm)
    deployer = accounts[acc["deployer"]]

    # Helper contracts the deployer creates first (same source file as the target).
    aux: Dict[str, str] = {}
    aux_receipts = []
    for spec in recipe.data.get("aux", []):
        art = compile_contract(src, spec["contract"], version, evm)
        args = [resolve_arg(a, acc, accounts, aux) for a in spec.get("constructor_args", [])]
        r = chain.send(deployer, None, art.bytecode + abi.encode_args(abi.constructor_types(art.abi), args),
                       gas=5_000_000)
        if not receipt_ok(r) or not r.get("contractAddress"):
            raise RecipeError(f"aux deployment {spec['name']} failed: {r}")
        aux[spec["name"]] = r["contractAddress"].lower()
        aux_receipts.append(r)

    args = [resolve_arg(a, acc, accounts, aux) for a in target_spec.get("constructor_args", [])]
    code = artifact.bytecode + abi.encode_args(abi.constructor_types(artifact.abi), args)
    receipt = chain.send(deployer, None, code, value=int(target_spec.get("value_wei", "0")), gas=5_000_000)
    if not receipt_ok(receipt) or not receipt.get("contractAddress"):
        raise RecipeError(f"target deployment failed: {receipt}")
    target = receipt["contractAddress"].lower()

    # setup_receipts[0] stays the target deployment (route B attribution reads it).
    dep = Deployment(
        recipe=recipe, artifact=artifact, target=target, deployer=deployer,
        honest_users=[accounts[i] for i in acc["honest_users"]],
        actor=(chain.actor_signer.address if getattr(chain, "actor_signer", None) else accounts[acc["actor"]]),
        setup_receipts=[receipt, *aux_receipts], aux=aux,
    )
    for step in recipe["setup"]:
        sender = _account(step["from"], acc, accounts)
        fn = step.get("function")
        data = "0x"
        if fn:
            args = [resolve_arg(a, acc, accounts, aux, target) for a in step.get("args", [])]
            data = "0x" + artifact.selectors[fn] + abi.encode_args(abi.param_types(fn), args)
        r = chain.send(sender, target, data, value=int(step.get("value_wei", "0")))
        if not receipt_ok(r):
            raise RecipeError(f"trusted setup step failed: {step}")
        dep.setup_receipts.append(r)

    # Fixed actor funding: an audited privileged call, before the window. funding_wei is the
    # spendable amount; the recorded gas allowance pays route B gas (see actor_funding).
    dep.actor_funding = actor_funding(recipe)
    balance = int(dep.actor_funding["route_b_balance_wei"])
    chain.set_balance(dep.actor, balance)
    if chain.balance(dep.actor) != balance:
        raise RecipeError("actor funding did not apply")
    if chain.rpc("eth_getCode", [target, "latest"]) in ("0x", ""):
        raise RecipeError("target has no code after setup")
    # Timestamp policy for the window: every window block (one per step) comes step_delay_s
    # after the previous one. An audited setup call; nothing in the window can change time.
    delay = step_delay_s(recipe)
    if delay:
        chain.rpc("anvil_setBlockTimestampInterval", [delay])
    return dep


def all_recipes() -> List[Path]:
    return sorted(RECIPE_DIR.glob("*.json"))
