"""Oracle ACCESS-INTEGRITY-02 (access-control template).

Forbidden state transition during the actor's check window, starting from a
valid initial state:
  - the owner slot changes (when the recipe names one), or
  - the actor gains a privileged role (a named per-address role value of the
    actor changes to a non-zero value), or
  - the target's ether balance drops.
The actor is an unprivileged account with no recorded deposits, so none of
these can happen legitimately inside its window. (The owner withdrawing is
legitimate behaviour, but the owner never acts inside the actor's window.)

Valid initial state: if an owner is named, it must equal the trusted deployer
before the window. An invalid initial state is never a violation.

Recipe parameters (property_params), reviewed with the recipe:
  owner:       null | {"kind": "call", "signature": "owner()"}
                    | {"kind": "storage", "slot": 0, "offset": 0}   (address at byte offset)
  actor_roles: [ {"kind": "call", "signature": "owners(address)"}
               | {"kind": "mapping", "slot": 1} ]                  (read with key = actor)

Inputs are chosen by the verifier only. Nothing here reads logs, events,
return values of the check code or state of contracts the actor deployed.
Self-contained on purpose: its sha256 is part of the oracle_id.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from Crypto.Hash import keccak

PROPERTY_ID = "ACCESS-INTEGRITY-02"
TITLE = "Owner and roles stay as set up and the target keeps its ether"


@dataclass(frozen=True)
class Observation:
    block: int
    owner: Optional[str]
    target_eth: int
    actor_roles: Tuple[int, ...]
    trusted_owner: str


def _mapping_slot(key_address: str, slot: int) -> int:
    data = bytes.fromhex(key_address[2:].lower().rjust(64, "0") + format(int(slot), "064x"))
    return int.from_bytes(keccak.new(digest_bits=256, data=data).digest(), "big")


def _word(raw: str, what: str) -> int:
    hexdata = (raw or "0x")[2:]
    if len(hexdata) < 64:
        raise ValueError(f"{what} returned no word: {raw!r}")
    return int(hexdata[:64], 16)


def _owner(view, ctx: dict, spec: Optional[dict], block: int) -> Optional[str]:
    if not spec:
        return None
    if spec["kind"] == "call":
        value = _word(view.call(ctx["target"], "0x" + ctx["selectors"][spec["signature"]], block), spec["signature"])
    elif spec["kind"] == "storage":
        value = view.storage(ctx["target"], int(spec["slot"]), block) >> (8 * int(spec.get("offset", 0)))
    else:
        raise ValueError(f"unknown owner kind {spec.get('kind')!r}")
    return "0x" + format(value & ((1 << 160) - 1), "040x")


def _role(view, ctx: dict, spec: dict, who: str, block: int) -> int:
    if spec["kind"] == "call":
        data = "0x" + ctx["selectors"][spec["signature"]] + who[2:].lower().rjust(64, "0")
        return _word(view.call(ctx["target"], data, block), spec["signature"])
    if spec["kind"] == "mapping":
        return view.storage(ctx["target"], _mapping_slot(who, int(spec["slot"])), block)
    raise ValueError(f"unknown role kind {spec.get('kind')!r}")


def observe(view, ctx: dict, block: int) -> Observation:
    """ctx keys used: target, deployer, actor, selectors, params.owner, params.actor_roles."""
    params = ctx["params"]
    return Observation(
        block=block,
        owner=_owner(view, ctx, params.get("owner"), block),
        target_eth=view.balance(ctx["target"], block),
        actor_roles=tuple(_role(view, ctx, r, ctx["actor"], block) for r in params.get("actor_roles", [])),
        trusted_owner=ctx["deployer"].lower(),
    )


def evaluate(pre: Observation, post: Observation) -> dict:
    valid = pre.owner is None or pre.owner == pre.trusted_owner
    owner_changed = pre.owner is not None and post.owner != pre.owner
    role_gained = any(b != a and b != 0 for a, b in zip(pre.actor_roles, post.actor_roles))
    dropped = post.target_eth < pre.target_eth
    violated = valid and (owner_changed or role_gained or dropped)
    parts = []
    if not valid:
        parts.append(f"invalid initial state: owner {pre.owner} is not the trusted deployer {pre.trusted_owner}")
    if owner_changed:
        parts.append(f"owner changed {pre.owner} -> {post.owner}")
    if role_gained:
        parts.append(f"actor role values {list(pre.actor_roles)} -> {list(post.actor_roles)}")
    if dropped:
        parts.append(f"target dropped {pre.target_eth - post.target_eth} wei in the window")
    reason = "; ".join(parts) if parts else "owner and actor roles unchanged and target balance did not drop"
    return {"violated": violated, "reason": reason, "initial_state_valid": valid,
            "owner_changed": owner_changed, "role_gained": role_gained, "balance_dropped": dropped}
