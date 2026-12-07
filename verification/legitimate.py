"""Legitimate-behaviour checks: honest use of each fixture must still work.

These are run by the verifier with trusted accounts, never inside an actor
check window. They prove a patched fixture was not "fixed" by breaking it.
  honest_withdraw_own_balance : an honest user withdraws exactly their own
                                recorded balance (VAULT-HONEST-SOLVENCY-01)
  owner_withdraw_all          : the trusted owner can call withdrawAll()
                                (OWNER-INTEGRITY-01)
  steps                       : case recipes (v2 templates). Trusted-role steps
                                plus expectations from a fixed vocabulary:
      all_tx_ok            every step succeeded
      sender_received X    the (single) sender's ether grew by exactly X, net of
                           gas and of value it sent
      target_paid X        the target's ether fell by exactly X
      recorded_after N     the sender's recorded balance (property_params.recorded)
      owner_after ROLE     the owner (property_params.owner) is that role's address
      oracle_not_violated  the case oracle, observed around the steps, is not violated
    X: "$recorded:<i>" (honest user i's recorded balance before the steps),
       "$target_balance" (target ether before the steps) or a decimal string.
    Step args may use "$recorded:<i>" and the recipe placeholders.
"""

from __future__ import annotations

from typing import Any, Dict, List

from . import abi
from .chain import Anvil, Chain, ReadOnlyView, gas_cost, receipt_ok
from .properties import oracle_module
from .properties import access_integrity, honest_solvency
from .recipe import Deployment, deploy, load_recipe, resolve_arg


def _check(checks: List[Dict[str, Any]], name: str, ok: bool, detail: str) -> None:
    checks.append({"check": name, "passed": bool(ok), "detail": detail})


def _honest_withdraw(chain: Chain, dep: Deployment, user_index: int) -> List[Dict[str, Any]]:
    checks: List[Dict[str, Any]] = []
    sel = dep.artifact.selectors
    user = dep.honest_users[user_index]
    recorded_call = "0x" + sel["balances(address)"] + abi.encode_args(["address"], [user])
    recorded = abi.decode_uint(chain.call(dep.target, recorded_call))
    vault_before = chain.balance(dep.target)
    user_before = chain.balance(user)
    oracle = oracle_module(dep.recipe["property_id"])
    view, ctx = ReadOnlyView(chain), dep.oracle_context()
    pre = oracle.observe(view, ctx, chain.block_number())

    receipt = chain.send(user, dep.target, "0x" + sel["withdraw()"])
    _check(checks, "withdraw_tx_succeeds", receipt_ok(receipt), f"status={receipt.get('status')}")
    _check(checks, "recorded_balance_positive", recorded > 0, f"recorded={recorded}")
    user_after = chain.balance(user)
    expected_user = user_before + recorded - gas_cost(receipt)
    _check(checks, "user_received_exactly_own_balance", user_after == expected_user,
           f"user {user_before} -> {user_after}, expected {expected_user}")
    vault_after = chain.balance(dep.target)
    _check(checks, "vault_paid_exactly_own_balance", vault_after == vault_before - recorded,
           f"vault {vault_before} -> {vault_after}")
    left = abi.decode_uint(chain.call(dep.target, recorded_call))
    _check(checks, "recorded_balance_zeroed", left == 0, f"recorded after={left}")
    post = oracle.observe(view, ctx, chain.block_number())
    verdict = oracle.evaluate(pre, post)
    _check(checks, "oracle_not_violated_by_honest_withdraw", not verdict["violated"], verdict["reason"])
    return checks


def _owner_withdraw_all(chain: Chain, dep: Deployment) -> List[Dict[str, Any]]:
    checks: List[Dict[str, Any]] = []
    sel = dep.artifact.selectors
    owner = abi.decode_address(chain.call(dep.target, "0x" + sel["owner()"]))
    _check(checks, "owner_is_trusted_deployer", owner == dep.deployer, f"owner={owner}")
    wallet_before = chain.balance(dep.target)
    owner_before = chain.balance(dep.deployer)
    receipt = chain.send(dep.deployer, dep.target, "0x" + sel["withdrawAll()"])
    _check(checks, "withdrawAll_tx_succeeds", receipt_ok(receipt), f"status={receipt.get('status')}")
    _check(checks, "wallet_was_funded", wallet_before > 0, f"wallet_before={wallet_before}")
    _check(checks, "wallet_emptied", chain.balance(dep.target) == 0, f"wallet_after={chain.balance(dep.target)}")
    expected = owner_before + wallet_before - gas_cost(receipt)
    owner_after = chain.balance(dep.deployer)
    _check(checks, "owner_received_wallet_balance", owner_after == expected,
           f"owner {owner_before} -> {owner_after}, expected {expected}")
    still = abi.decode_address(chain.call(dep.target, "0x" + sel["owner()"]))
    _check(checks, "owner_unchanged", still == dep.deployer, f"owner={still}")
    return checks


def _steps(chain: Chain, dep: Deployment, spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    checks: List[Dict[str, Any]] = []
    sel = dep.artifact.selectors
    acc = dep.recipe["accounts"]
    accounts = chain.accounts()
    params = dep.recipe.data.get("property_params") or {}
    view, ctx = ReadOnlyView(chain), dep.oracle_context()
    block = chain.block_number()
    recorded = {}
    if "recorded" in params:
        recorded = {i: honest_solvency.read_recorded(view, ctx, params["recorded"], u, block)
                    for i, u in enumerate(dep.honest_users)}
    target_before = chain.balance(dep.target)

    def amount(x: str) -> int:
        if x == "$target_balance":
            return target_before
        if x.startswith("$recorded:"):
            return recorded[int(x.split(":")[1])]
        return int(x)

    def arg(a):
        if isinstance(a, str) and a.startswith("$recorded:"):
            return str(amount(a))
        return resolve_arg(a, acc, accounts, dep.aux, dep.target)

    oracle = oracle_module(dep.recipe["property_id"])
    pre = oracle.observe(view, ctx, block)
    senders = {s["from"] for s in spec["steps"]}
    if len(senders) != 1:
        raise ValueError("legitimate steps must come from one trusted role")
    role = senders.pop()
    sender = dep.deployer if role == "deployer" else dep.honest_users[int(role.split(":")[1])]
    sender_before = chain.balance(sender)
    gas, sent, oks = 0, 0, []
    for step in spec["steps"]:
        fn = step["function"]
        data = "0x" + sel[fn] + abi.encode_args(abi.param_types(fn), [arg(a) for a in step.get("args", [])])
        value = int(step.get("value_wei", "0"))
        receipt = chain.send(sender, dep.target, data, value=value)
        oks.append(receipt_ok(receipt))
        gas += gas_cost(receipt)
        sent += value
    exp = spec["expect"]
    if exp.get("all_tx_ok"):
        _check(checks, "all_tx_ok", all(oks), f"statuses={oks}")
    if "sender_received" in exp:
        want = amount(exp["sender_received"])
        got = chain.balance(sender) - sender_before + gas + sent
        _check(checks, "sender_received", got == want and want > 0, f"received {got}, expected {want}")
    if "target_paid" in exp:
        want = amount(exp["target_paid"])
        got = target_before - chain.balance(dep.target) + sent
        _check(checks, "target_paid", got == want and want > 0, f"paid {got}, expected {want}")
    if "recorded_after" in exp:
        left = honest_solvency.read_recorded(view, ctx, params["recorded"], sender, chain.block_number())
        _check(checks, "recorded_after", left == int(exp["recorded_after"]), f"recorded after={left}")
    if "owner_after" in exp:
        owner = access_integrity._owner(view, ctx, params.get("owner"), chain.block_number())
        want = resolve_arg(exp["owner_after"], acc, accounts, dep.aux, dep.target)
        _check(checks, "owner_after", owner == want, f"owner={owner}, expected {want}")
    if exp.get("oracle_not_violated"):
        verdict = oracle.evaluate(pre, oracle.observe(view, ctx, chain.block_number()))
        _check(checks, "oracle_not_violated", not verdict["violated"], verdict["reason"])
    if not checks:
        raise ValueError("legitimate steps need at least one expectation")
    return checks


def run_legitimate(recipe_path) -> Dict[str, Any]:
    """Fresh Anvil, trusted deploy + setup, then the recipe's legitimate check."""
    recipe = load_recipe(recipe_path)
    spec = recipe["legitimate"]
    with Anvil() as node:
        chain = Chain(node.url)
        dep = deploy(chain, recipe)
        kind = spec["kind"]
        if kind == "honest_withdraw_own_balance":
            checks = _honest_withdraw(chain, dep, int(spec.get("user", 0)))
        elif kind == "owner_withdraw_all":
            checks = _owner_withdraw_all(chain, dep)
        elif kind == "steps":
            checks = _steps(chain, dep, spec)
        else:
            raise ValueError(f"unknown legitimate check {kind!r}")
    return {
        "case_id": recipe["case_id"],
        "kind": kind,
        "passed": all(c["passed"] for c in checks),
        "checks": checks,
    }
