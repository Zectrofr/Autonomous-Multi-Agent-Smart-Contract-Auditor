"""P1.1 check runner: trusted deploy -> pre snapshot -> actor window -> oracle.

Every call starts a fresh Anvil process (route B, Anvil transaction replay
style), so no state is shared between checks.

Verdict policy for P1.1 (spec p.4): CONFIRMED needs, among other things, a
successful fresh replay with an evidence manifest, which is P1.2. So this
runner NEVER returns CONFIRMED. A single-run violation is UNCONFIRMED /
EVIDENCE_INCOMPLETE (the replay evidence does not exist yet) with the
internal state "pending_replay". A patched fixture resisting the sequence is
UNCONFIRMED / NO_VIOLATION_ESTABLISHED - one resisted sequence is not
VERIFIED_NEGATIVE_SCOPE. Only codes from verdicts.py are emitted.
"""

from __future__ import annotations

import dataclasses
from typing import Any, Dict

from .chain import Anvil, Chain, ReadOnlyView
from .properties import oracle_id, oracle_module
from .proposal import ProposalError, execute, load_proposal
from .recipe import deploy, load_recipe
from .toolchain import EVM_VERSION, SOLC_VERSION
from .trusted_set import trusted_set_sha256
from . import verdicts as V

ROUTE = "B:anvil-transactions (P1.1 harness, no evidence manifest yet)"


def run_check(recipe_path, proposal_path) -> Dict[str, Any]:
    recipe = load_recipe(recipe_path)
    proposal = load_proposal(proposal_path)
    if proposal.data.get("property_id") != recipe["property_id"]:
        raise ProposalError("proposal targets a different property than the recipe")
    model = recipe.actor_model
    oracle = oracle_module(recipe["property_id"])
    the_oracle_id = oracle_id(recipe["property_id"])

    with Anvil() as node:
        chain = Chain(node.url)
        dep = deploy(chain, recipe)
        view, ctx = ReadOnlyView(chain), dep.oracle_context()

        chain.enter_observe()
        pre = oracle.observe(view, ctx, chain.block_number())

        chain.enter_window(dep.actor)
        steps = execute(chain, proposal, victim=dep.target, victim_artifact=dep.artifact,
                        actor=dep.actor, gas_per_tx=int(model["gas_per_tx"]),
                        max_steps=int(model["max_steps"]),
                        gas_allowance_wei=int(dep.actor_funding["gas_allowance_wei"]))

        chain.enter_observe()
        post = oracle.observe(view, ctx, chain.block_number())
        result = oracle.evaluate(pre, post)
        setup_audit = list(chain.audit)
        anvil_argv = node.argv[1:]

    violated = bool(result["violated"])
    reason_code = V.EVIDENCE_INCOMPLETE if violated else V.NO_VIOLATION_ESTABLISHED
    V.check_pair(V.UNCONFIRMED, reason_code)
    return {
        "case_id": recipe["case_id"],
        "variant": recipe["variant"],
        "finding_id": recipe["finding_id"],
        "property_id": recipe["property_id"],
        "oracle_id": the_oracle_id,
        "trusted_set_sha256": trusted_set_sha256(recipe["property_id"], recipe.path),
        "proposal_id": proposal.data["proposal_id"],
        "route": ROUTE,
        "environment": {"solc": SOLC_VERSION, "evm": EVM_VERSION, "anvil_args": anvil_argv},
        "target": dep.target,
        "target_source_sha256": dep.artifact.source_sha256,
        "actor": dep.actor,
        "setup_audit": setup_audit,
        "steps": steps,
        "pre": dataclasses.asdict(pre),
        "post": dataclasses.asdict(post),
        "property_violated": violated,
        "oracle_reason": result["reason"],
        "verdict": V.UNCONFIRMED,
        "reason_code": reason_code,
        "internal_state": V.INTERNAL_PENDING_REPLAY if violated else V.INTERNAL_NO_VIOLATION_OBSERVED,
    }
