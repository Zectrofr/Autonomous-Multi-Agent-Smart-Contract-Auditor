"""Route B: Anvil transaction replay (the confirming route).

One call = one fresh Anvil process:
  setup     trusted deploy + honest setup + audited actor funding
  observe   pre-window oracle observation
  window    proposal steps sent from the actor only (debug_* forbidden here)
  observe   post-window oracle observation
  evidence  verifier collects tx objects, receipts, callTracer traces and the
            full blocks of the window (debug_traceTransaction allowed ONLY now)

Attribution: every transaction mined in the window blocks was sent by the
verifier in the window, from the actor; the oracle's target equals the
recipe's deployed target; the target's on-chain runtime code equals the
verifier's own compilation; and at least one window trace touches the target.

Files are written under out_dir; the caller (verification.attempt) hashes
them into the evidence manifest.
"""

from __future__ import annotations

import dataclasses
import hashlib
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence.canonical import canonical_sha256, write_canonical

from .chain import Anvil, Chain, ReadOnlyView
from .properties import oracle_module
from .proposal import Proposal, execute
from .keystore import actor_signer
from .recipe import Recipe, deploy

ROUTE_B = "B:anvil-replay"


def _touches(node: Dict[str, Any], address: str) -> bool:
    if str(node.get("to", "")).lower() == address or str(node.get("from", "")).lower() == address:
        return True
    return any(_touches(child, address) for child in node.get("calls", []) or [])


def _code_sha256(code_hex: str) -> str:
    return hashlib.sha256(bytes.fromhex(code_hex[2:] if code_hex.startswith("0x") else code_hex)).hexdigest()


def run_once(recipe: Recipe, proposal: Proposal, out_dir: Path, run_index: int,
             window_timeout_s: Optional[float] = None) -> Dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=False)
    model = recipe.actor_model
    oracle = oracle_module(recipe["property_id"])
    t0 = time.perf_counter()

    with Anvil() as node:
        chain = Chain(node.url)
        chain.actor_signer = actor_signer()      # the actor signs its own window transactions
        dep = deploy(chain, recipe)
        view, ctx = ReadOnlyView(chain), dep.oracle_context()

        chain.enter_observe()
        pre_block = chain.block_number()
        pre = oracle.observe(view, ctx, pre_block)
        target_code_pre = chain.rpc("eth_getCode", [dep.target, hex(pre_block)])

        chain.enter_window(dep.actor)
        steps = execute(chain, proposal, victim=dep.target, victim_artifact=dep.artifact,
                        actor=dep.actor, gas_per_tx=int(model["gas_per_tx"]),
                        max_steps=int(model["max_steps"]),
                        gas_allowance_wei=int(dep.actor_funding["gas_allowance_wei"]), window_timeout_s=window_timeout_s)

        chain.enter_observe()
        post_block = chain.block_number()
        post = oracle.observe(view, ctx, post_block)
        evaluation = oracle.evaluate(pre, post)

        # ---- post-window evidence phase -----------------------------------
        chain.enter_evidence()
        transactions, receipts, traces, trace_errors = [], [], [], []
        for i, tx_hash in enumerate(chain.window_txs):
            transactions.append(chain.rpc("eth_getTransactionByHash", [tx_hash]))
            receipts.append(chain.rpc("eth_getTransactionReceipt", [tx_hash]))
            try:
                trace = chain.rpc("debug_traceTransaction", [tx_hash, {"tracer": "callTracer"}])
            except Exception as exc:  # recorded; makes the evidence incomplete
                trace = None
                trace_errors.append(f"tx {i}: {exc}")
            traces.append(trace)
        window_blocks = [chain.rpc("eth_getBlockByNumber", [hex(b), True])
                         for b in range(pre_block + 1, post_block + 1)]
        setup_receipts = list(dep.setup_receipts)
        anvil_argv = list(node.argv[1:])
        rpc_log = list(chain.rpc_log)
        setup_audit = list(chain.audit)
        window_opened, window_closed = chain.window_opened_seq, chain.window_closed_seq

    # ---- attribution ------------------------------------------------------
    sent = {h.lower() for h in chain.window_txs}
    mined = [(int(b["number"], 16), tx["hash"].lower(), tx["from"].lower(), (tx.get("to") or "").lower())
             for b in window_blocks for tx in b["transactions"]]
    deployment = setup_receipts[0]
    expected_runtime = dep.artifact.runtime_bytecode.lower()
    checks = {
        "every_window_tx_from_actor": all(t["from"].lower() == dep.actor for t in transactions),
        "every_mined_window_tx_sent_by_verifier": all(h in sent for _, h, _, _ in mined),
        "every_sent_tx_mined_in_window": sent == {h for _, h, _, _ in mined},
        "mined_window_txs_from_actor": all(f == dep.actor for _, _, f, _ in mined),
        "target_is_recipe_deployment": (deployment.get("contractAddress") or "").lower() == dep.target,
        "oracle_reads_recipe_target": ctx["target"] == dep.target,
        "target_runtime_code_matches_build": target_code_pre.lower() == expected_runtime,
        "window_trace_touches_target": any(t is not None and _touches(t, dep.target) for t in traces),
        "no_privileged_rpc_in_window": all(
            not e["method"].startswith(("anvil_", "evm_", "hardhat_", "debug_"))
            for e in rpc_log if e["phase"] == "window"),
        "setup_audit_before_window": all(a["seq"] <= window_opened for a in setup_audit),
    }
    attribution = {"ok": all(checks.values()), "checks": checks, "target": dep.target,
                   "actor": dep.actor, "target_runtime_sha256": _code_sha256(target_code_pre)}

    observations = {"pre_block": pre_block, "post_block": post_block,
                    "pre": dataclasses.asdict(pre), "post": dataclasses.asdict(post)}
    normalized = {
        "observations": observations,
        "oracle": evaluation,
        "steps": [{k: s.get(k) for k in ("index", "op", "status", "function", "contract", "gas_used")}
                  for s in steps],
    }
    evidence_complete = (len(receipts) == len(chain.window_txs) and all(r is not None for r in receipts)
                         and all(t is not None for t in traces) and not trace_errors)

    files = {
        "setup": write_canonical(out_dir / "setup.json", {
            "anvil_argv": anvil_argv, "accounts": {"deployer": dep.deployer, "honest_users": dep.honest_users,
                                                   "actor": dep.actor},
            "target": dep.target, "setup_receipts": setup_receipts, "actor_funding": dep.actor_funding,
            "setup_audit": setup_audit, "window_opened_at_rpc_seq": window_opened,
            "window_closed_at_rpc_seq": window_closed}),
        "rpc_log": write_canonical(out_dir / "rpc_log.json", rpc_log),
        "transactions": write_canonical(out_dir / "transactions.json",
                                        {"steps": steps, "tx_hashes": chain.window_txs,
                                         "transactions": transactions}),
        "receipts": write_canonical(out_dir / "receipts.json", receipts),
        "window_blocks": write_canonical(out_dir / "window_blocks.json", window_blocks),
        "observations": write_canonical(out_dir / "observations.json", observations),
        "oracle": write_canonical(out_dir / "oracle.json", evaluation),
        "attribution": write_canonical(out_dir / "attribution.json", attribution),
    }
    for i, trace in enumerate(traces):
        files[f"trace_{i}"] = write_canonical(out_dir / "traces" / f"step-{i}.json", trace)

    return {
        "route": ROUTE_B,
        "run": run_index,
        "dir": out_dir,
        "window_tx_count": len(chain.window_txs),
        "violated": bool(evaluation["violated"]),
        "oracle_reason": evaluation["reason"],
        "attribution_ok": attribution["ok"],
        "attribution_checks": checks,
        "evidence_complete": evidence_complete,
        "trace_errors": trace_errors,
        "observation_digest": canonical_sha256(normalized),
        "normalized": normalized,
        "setup_audit": setup_audit,
        "actor_funding": dep.actor_funding,
        "anvil_argv_without_port": [a for i, a in enumerate(anvil_argv)
                                    if not (a == "--port" or (i > 0 and anvil_argv[i - 1] == "--port"))],
        "wall_time_ms": int((time.perf_counter() - t0) * 1000),
    }
