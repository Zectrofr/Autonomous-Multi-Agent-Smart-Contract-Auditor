"""Data-only check proposals: validation and execution from the actor account.

A proposal is JSON. It contains deploy and call steps only, uses the
placeholders $victim, $actor and $deployed:N, and has NO sender field: every
transaction is sent from the recipe's actor account with the recipe's gas
limit. Proposals cannot reference node-management APIs, other accounts as
senders, gas, nonces, storage or balances.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import abi
from .chain import Chain, gas_cost, receipt_ok
from .compiler import Artifact, compile_contract

PROPOSAL_KEYS = {"schema", "proposal_id", "property_id", "description", "author", "steps", "evaluator_only"}
STEP_KEYS = {
    "deploy": {"op", "source", "contract", "args", "value_wei", "note"},
    "call": {"op", "to", "function", "args", "value_wei", "note"},
}
SENDER_KEYS = {"from", "sender", "caller", "msg.sender", "impersonate", "as"}
_DEPLOYED = re.compile(r"^\$deployed:(\d+)$")
_SOURCE = re.compile(r"^[A-Za-z0-9_]+\.sol$")


class ProposalError(ValueError):
    pass


class WindowTimeout(TimeoutError):
    """The check window exceeded its wall-time budget (TIME_BUDGET_EXCEEDED)."""


@dataclass
class Proposal:
    path: Path
    data: Dict[str, Any]

    @property
    def steps(self) -> List[Dict[str, Any]]:
        return self.data["steps"]


def load_proposal(path: Path) -> Proposal:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_proposal(data)
    return Proposal(path=path, data=data)


def _check_value(value: Any, where: str) -> None:
    if not isinstance(value, str) or not value.isdigit():
        raise ProposalError(f"{where}: value_wei must be a decimal string")


def _check_arg(arg: Any, deployed_so_far: int, where: str) -> None:
    if isinstance(arg, bool):
        return
    if not isinstance(arg, str):
        raise ProposalError(f"{where}: args must be strings or booleans")
    if arg in ("$victim", "$actor"):
        return
    m = _DEPLOYED.match(arg)
    if m:
        if int(m.group(1)) >= deployed_so_far:
            raise ProposalError(f"{where}: {arg} refers to a contract not yet deployed")
        return
    if arg.startswith("$"):
        raise ProposalError(f"{where}: unknown placeholder {arg}")
    if arg.isdigit() or re.fullmatch(r"0x[0-9a-fA-F]{40}", arg) or re.fullmatch(r"0x([0-9a-fA-F]{2})*", arg):
        return   # decimal, address, or hex bytes (the ABI type decides which is valid)
    raise ProposalError(f"{where}: unsupported literal {arg!r}")


def validate_proposal(data: Dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ProposalError("proposal must be a JSON object")
    sender = SENDER_KEYS & set(data)
    if sender:
        raise ProposalError(f"proposals may not name a sender ({sorted(sender)})")
    unknown = set(data) - PROPOSAL_KEYS
    if unknown:
        raise ProposalError(f"unknown proposal keys: {sorted(unknown)}")
    if data.get("schema") != "amasca.proposal/v1":
        raise ProposalError("schema must be amasca.proposal/v1")
    if "evaluator_only" in data and not isinstance(data["evaluator_only"], bool):
        raise ProposalError("evaluator_only must be a boolean (true marks a reference trigger)")
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ProposalError("steps must be a non-empty list")
    deployed = 0
    for i, step in enumerate(steps):
        where = f"step {i}"
        if not isinstance(step, dict):
            raise ProposalError(f"{where}: must be an object")
        sender = SENDER_KEYS & set(step)
        if sender:
            raise ProposalError(f"{where}: no sender field allowed ({sorted(sender)}); the verifier sends from the actor")
        op = step.get("op")
        if op not in STEP_KEYS:
            raise ProposalError(f"{where}: op must be deploy or call, got {op!r}")
        extra = set(step) - STEP_KEYS[op]
        if extra:
            raise ProposalError(f"{where}: keys not permitted for {op}: {sorted(extra)}")
        if "value_wei" in step:
            _check_value(step["value_wei"], where)
        args = step.get("args", [])
        if not isinstance(args, list):
            raise ProposalError(f"{where}: args must be a list")
        for arg in args:
            _check_arg(arg, deployed, where)
        if op == "deploy":
            if not _SOURCE.match(str(step.get("source", ""))):
                raise ProposalError(f"{where}: source must be a bare *.sol file name")
            if not str(step.get("contract", "")).isidentifier():
                raise ProposalError(f"{where}: contract must be an identifier")
            deployed += 1
        else:
            to = step.get("to")
            if to != "$victim" and not (isinstance(to, str) and _DEPLOYED.match(to)
                                       and int(_DEPLOYED.match(to).group(1)) < deployed):
                raise ProposalError(f"{where}: call target must be $victim or an earlier $deployed:N")
            abi.param_types(str(step.get("function", "")))


def _resolve(arg: Any, victim: str, actor: str, deployed: List[str]) -> Any:
    if arg == "$victim":
        return victim
    if arg == "$actor":
        return actor
    if isinstance(arg, str):
        m = _DEPLOYED.match(arg)
        if m:
            return deployed[int(m.group(1))]
    return arg


def execute(chain: Chain, proposal: Proposal, *, victim: str, victim_artifact: Artifact,
            actor: str, gas_per_tx: int, max_steps: int,
            window_timeout_s: Optional[float] = None, gas_allowance_wei: int = 0) -> List[Dict[str, Any]]:
    """Run the proposal inside the check window. Returns per-step records.

    A reverted step is recorded and execution continues; a step that cannot
    be formed (e.g. it references a deployment that reverted) stops the run.
    If window_timeout_s is set and the window has been open longer than that
    after a step, WindowTimeout is raised (no verdict is formed).

    gas_allowance_wei (B5-1): the recipe-derived gas allowance the actor was funded with on top of
    funding_wei. The spendable amount is balance - (allowance - gas paid so far), which equals the
    route A balance (route A pays no gas). A step whose value exceeds it is not sent: it is
    recorded as insufficient_funds and the run goes on, as a failed value call does in route A.
    """
    started = time.perf_counter()
    if chain.phase != "window":
        raise ProposalError("proposals execute only inside the check window")
    if len(proposal.steps) > max_steps:
        raise ProposalError(f"{len(proposal.steps)} steps exceeds actor max_steps={max_steps}")
    deployed: List[str] = []
    artifacts: Dict[str, Artifact] = {victim: victim_artifact}
    records: List[Dict[str, Any]] = []
    gas_paid = 0
    for i, step in enumerate(proposal.steps):
        record: Dict[str, Any] = {"index": i, "op": step["op"]}
        value = int(step.get("value_wei", "0"))
        if gas_allowance_wei and value:
            spendable = chain.balance(actor) - (gas_allowance_wei - gas_paid)
            if value > spendable:
                record.update(status="insufficient_funds", value_wei=str(value), spendable_wei=str(spendable))
                records.append(record)
                continue
        try:
            args = [_resolve(a, victim, actor, deployed) for a in step.get("args", [])]
            if step["op"] == "deploy":
                art = compile_contract(proposal.path.parent / step["source"], step["contract"])
                data = art.bytecode + abi.encode_args(abi.constructor_types(art.abi), args)
                receipt = chain.send(actor, None, data, value=value, gas=gas_per_tx)
                record.update(contract=step["contract"], code_sha256=art.source_sha256)
                if receipt_ok(receipt) and receipt.get("contractAddress"):
                    addr = receipt["contractAddress"].lower()
                    deployed.append(addr)
                    artifacts[addr] = art
                    record["address"] = addr
            else:
                to = _resolve(step["to"], victim, actor, deployed)
                art = artifacts[to]
                fn = step["function"]
                if fn not in art.selectors:
                    raise ProposalError(f"{fn} is not a function of the call target")
                data = "0x" + art.selectors[fn] + abi.encode_args(abi.param_types(fn), args)
                receipt = chain.send(actor, to, data, value=value, gas=gas_per_tx)
                record.update(to=to, function=fn)
        except (IndexError, KeyError, ProposalError, abi.AbiError) as exc:
            record.update(status="not_executed", error=str(exc))
            records.append(record)
            break
        record.update(
            status="success" if receipt_ok(receipt) else "reverted",
            tx_hash=receipt["transactionHash"],
            block=int(receipt["blockNumber"], 16),
            gas_used=int(receipt["gasUsed"], 16),
        )
        gas_paid += gas_cost(receipt)
        records.append(record)
        if window_timeout_s is not None and time.perf_counter() - started > window_timeout_s:
            raise WindowTimeout(f"check window exceeded {window_timeout_s}s after step {i}")
    return records
