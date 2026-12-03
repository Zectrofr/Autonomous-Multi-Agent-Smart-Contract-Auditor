"""Oracle VAULT-HONEST-SOLVENCY-01 (re-entrancy class).

Forbidden state transition: during the actor's check window the vault LOSES
ether AND ends the window holding less ether than the sum of the honest users'
recorded balances. Either condition alone is not a violation: honest users
withdrawing makes the vault lose ether while staying solvent, and an
under-funded vault that lost nothing in the window was not broken by the actor.

Inputs are chosen by the verifier only: the target address and honest-user
addresses come from the trusted recipe, the selector for balances(address)
from the verifier's own compilation of the trusted target, and the blocks from
the verifier's pre/post snapshots. Nothing here reads logs, events, return
values or any output of the check code.

This file is self-contained on purpose: its sha256 is part of the oracle_id,
so any edit to the logic yields a new oracle_id.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

PROPERTY_ID = "VAULT-HONEST-SOLVENCY-01"
TITLE = "Vault stays solvent for honest users across the actor's check window"


@dataclass(frozen=True)
class Observation:
    block: int
    vault_eth: int
    honest_recorded: Tuple[Tuple[str, int], ...]   # (user, balances(user))

    @property
    def honest_total(self) -> int:
        return sum(amount for _, amount in self.honest_recorded)


def observe(view, ctx: dict, block: int) -> Observation:
    """Read chain state at `block` through a read-only view.

    ctx keys used: target (address), honest_users (list of addresses),
    selectors (verifier-compiled methodIdentifiers of the target).
    """
    selector = ctx["selectors"]["balances(address)"]
    recorded = []
    for user in ctx["honest_users"]:
        data = "0x" + selector + user[2:].lower().rjust(64, "0")
        raw = view.call(ctx["target"], data, block)
        recorded.append((user.lower(), int(raw, 16) if raw not in ("", "0x") else 0))
    return Observation(
        block=block,
        vault_eth=view.balance(ctx["target"], block),
        honest_recorded=tuple(recorded),
    )


def evaluate(pre: Observation, post: Observation) -> dict:
    lost = post.vault_eth < pre.vault_eth
    insolvent = post.vault_eth < post.honest_total
    violated = lost and insolvent
    if violated:
        reason = (f"vault lost {pre.vault_eth - post.vault_eth} wei in the window and holds "
                  f"{post.vault_eth} wei < honest recorded {post.honest_total} wei")
    elif insolvent:
        reason = "vault under-funded but lost no ether in the window"
    elif lost:
        reason = "vault lost ether in the window but still covers honest balances"
    else:
        reason = "vault did not lose ether and covers honest balances"
    return {"violated": violated, "reason": reason,
            "lost_in_window": lost, "insolvent_for_honest": insolvent}
