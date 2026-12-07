"""Oracle OWNER-INTEGRITY-01 (access-control class).

Forbidden state transition: by the end of the actor's check window either the
wallet's owner is no longer the trusted deployer, OR the wallet's ether
balance dropped during the window. The actor is an unprivileged account, so
neither can happen legitimately inside the window. (The owner withdrawing is
legitimate behaviour, but the owner never acts inside the actor's window.)

Inputs are chosen by the verifier only: target and trusted deployer from the
recipe, the owner() selector from the verifier's own compilation of the
trusted target, blocks from the verifier's snapshots. Nothing here reads logs,
events, return values or any output of the check code.

Self-contained on purpose: its sha256 is part of the oracle_id.
"""

from __future__ import annotations

from dataclasses import dataclass

PROPERTY_ID = "OWNER-INTEGRITY-01"
TITLE = "Owner stays the trusted deployer and the wallet keeps its ether"


@dataclass(frozen=True)
class Observation:
    block: int
    owner: str
    wallet_eth: int
    trusted_owner: str


def observe(view, ctx: dict, block: int) -> Observation:
    """ctx keys used: target, deployer, selectors."""
    raw = view.call(ctx["target"], "0x" + ctx["selectors"]["owner()"], block)
    if not raw or len(raw) < 42:
        raise ValueError(f"owner() returned no address at block {block}: {raw!r}")
    return Observation(
        block=block,
        owner="0x" + raw[-40:].lower(),
        wallet_eth=view.balance(ctx["target"], block),
        trusted_owner=ctx["deployer"].lower(),
    )


def evaluate(pre: Observation, post: Observation) -> dict:
    owner_changed = post.owner != post.trusted_owner
    dropped = post.wallet_eth < pre.wallet_eth
    violated = owner_changed or dropped
    parts = []
    if owner_changed:
        parts.append(f"owner is {post.owner}, not trusted deployer {post.trusted_owner}")
    if dropped:
        parts.append(f"wallet dropped {pre.wallet_eth - post.wallet_eth} wei in the window")
    reason = "; ".join(parts) if parts else "owner unchanged and wallet balance did not drop"
    return {"violated": violated, "reason": reason,
            "owner_changed": owner_changed, "balance_dropped": dropped}
