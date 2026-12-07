"""Oracle HONEST-DEPOSITOR-SOLVENCY-02 (re-entrancy template).

Same forbidden transition as VAULT-HONEST-SOLVENCY-01, for any target that
records per-user ether balances: during the actor's check window the target
LOSES ether AND ends the window holding less ether than the sum of the honest
users' recorded balances. Either condition alone is not a violation.

Where the recorded balance lives is a recipe parameter (property_params.recorded),
reviewed with the recipe:
  {"kind": "call",    "signature": "balances(address)", "word": 0}
      eth_call of a public getter on the target; `word` picks a 32-byte word of
      the return data (struct getters return several)
  {"kind": "mapping", "slot": 0, "word": 0}
      eth_getStorageAt of mapping(address => ...) at storage slot `slot`;
      `word` is the struct member offset

Inputs are chosen by the verifier only: target and honest users from the
recipe, selectors from the verifier's own compilation, blocks from its own
snapshots. Nothing here reads logs, events, return values of the check code
or any state of contracts the actor deployed.

Self-contained on purpose: its sha256 is part of the oracle_id.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from Crypto.Hash import keccak

PROPERTY_ID = "HONEST-DEPOSITOR-SOLVENCY-02"
TITLE = "Target stays solvent for honest depositors across the actor's check window"


@dataclass(frozen=True)
class Observation:
    block: int
    target_eth: int
    honest_recorded: Tuple[Tuple[str, int], ...]

    @property
    def honest_total(self) -> int:
        return sum(amount for _, amount in self.honest_recorded)


def mapping_slot(key_address: str, slot: int) -> int:
    data = bytes.fromhex(key_address[2:].lower().rjust(64, "0") + format(int(slot), "064x"))
    return int.from_bytes(keccak.new(digest_bits=256, data=data).digest(), "big")


def read_recorded(view, ctx: dict, spec: dict, user: str, block: int) -> int:
    word = int(spec.get("word", 0))
    if spec["kind"] == "call":
        data = "0x" + ctx["selectors"][spec["signature"]] + user[2:].lower().rjust(64, "0")
        raw = view.call(ctx["target"], data, block)
        hexdata = (raw or "0x")[2:]
        chunk = hexdata[64 * word: 64 * (word + 1)]
        if len(chunk) != 64:
            raise ValueError(f"{spec['signature']} returned {len(hexdata) // 64} words, need word {word}")
        return int(chunk, 16)
    if spec["kind"] == "mapping":
        return view.storage(ctx["target"], mapping_slot(user, int(spec["slot"])) + word, block)
    raise ValueError(f"unknown recorded-balance kind {spec.get('kind')!r}")


def observe(view, ctx: dict, block: int) -> Observation:
    """ctx keys used: target, honest_users, selectors, params.recorded."""
    spec = ctx["params"]["recorded"]
    recorded = tuple((u.lower(), read_recorded(view, ctx, spec, u, block)) for u in ctx["honest_users"])
    return Observation(block=block, target_eth=view.balance(ctx["target"], block), honest_recorded=recorded)


def evaluate(pre: Observation, post: Observation) -> dict:
    lost = post.target_eth < pre.target_eth
    insolvent = post.target_eth < post.honest_total
    violated = lost and insolvent
    if violated:
        reason = (f"target lost {pre.target_eth - post.target_eth} wei in the window and holds "
                  f"{post.target_eth} wei < honest recorded {post.honest_total} wei")
    elif insolvent:
        reason = "target under-funded but lost no ether in the window"
    elif lost:
        reason = "target lost ether in the window but still covers honest balances"
    else:
        reason = "target did not lose ether and covers honest balances"
    return {"violated": violated, "reason": reason, "lost_in_window": lost, "insolvent_for_honest": insolvent}
