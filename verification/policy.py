"""Static policy checks on proposal code before any execution.

A proposal whose compiled creation OR runtime bytecode contains the Foundry
cheatcode address is REJECTED / POLICY_REJECTED. This is a bytecode check,
not text filtering; route A additionally checks the Forge trace at runtime
(verification.forge_route), and route B runs on Anvil, which has no cheatcodes.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .compiler import Artifact, compile_contract
from .proposal import Proposal

CHEATCODE_ADDRESS = "7109709ecfa91a80626ff3989d68f67f5b1dd12d"


class PolicyRejected(RuntimeError):
    pass


def compile_proposal(proposal: Proposal) -> List[Tuple[Dict, Artifact]]:
    """Compile every deploy step's contract with the pinned solc (CompileError propagates)."""
    built = []
    for step in proposal.steps:
        if step["op"] == "deploy":
            built.append((step, compile_contract(proposal.path.parent / step["source"], step["contract"])))
    return built


def cheatcode_findings(artifacts: List[Tuple[Dict, Artifact]]) -> List[str]:
    hits = []
    for step, art in artifacts:
        for kind, code in (("creation", art.bytecode), ("runtime", art.runtime_bytecode)):
            if CHEATCODE_ADDRESS in code.lower():
                hits.append(f"{art.contract} ({step['source']}) {kind} bytecode contains the cheatcode address")
    return hits


def check_proposal(proposal: Proposal) -> Tuple[List[Tuple[Dict, Artifact]], Optional[str]]:
    """Returns (compiled deploy artifacts, rejection reason or None)."""
    built = compile_proposal(proposal)
    hits = cheatcode_findings(built)
    return built, ("; ".join(hits) if hits else None)
