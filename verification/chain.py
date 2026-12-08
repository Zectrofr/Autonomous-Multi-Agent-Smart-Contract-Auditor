"""Fresh Anvil instance plus a JSON-RPC client with an enforced method policy.

Phases:
  "setup"  trusted verifier work before the check window. Node-management
           calls (anvil_setBalance) are allowed here and are audited.
  "window" the actor's check window. Only the methods in WINDOW_METHODS are
           allowed; any anvil_* / evm_* / hardhat_* / debug_* call, any
           impersonation and any transaction not sent from the actor raises
           PolicyViolation.
  "observe" read-only reads by the oracle (eth_call / eth_getBalance).
  "evidence" post-window collection by the verifier: read methods plus
           debug_traceTransaction / eth_getTransactionByHash /
           eth_getBlockByNumber. Never reachable while the window is open.

Every call is appended to rpc_log (sequence number, phase, method), so the
evidence shows which methods ran in which phase.
"""

from __future__ import annotations

import json
import socket
import subprocess
import time
import urllib.request
from typing import Sequence, Any, Dict, List, Optional

from eth_account import Account

from . import sandbox
from .toolchain import EVM_VERSION, foundry_bin

# Anvil's default test mnemonic accounts are used. Each check gets its own
# process, so no state carries over between tests.
DEFAULT_ACCOUNTS = 10
DEFAULT_ACCOUNT_BALANCE_ETH = 10_000

READ_METHODS = {
    "eth_call", "eth_getBalance", "eth_getCode", "eth_getStorageAt", "eth_blockNumber",
    "eth_getTransactionReceipt", "eth_chainId", "eth_accounts",
    "eth_getTransactionCount", "eth_gasPrice",      # nonce/gas for the actor's signed raw txs
}
# The actor sends signed raw transactions (verifier-held key, no unlocked account). Legacy
# eth_sendTransaction stays allowed for the trusted setup senders only (deployer / honest).
WINDOW_METHODS = READ_METHODS | {"eth_sendTransaction", "eth_sendRawTransaction"}
SETUP_METHODS = WINDOW_METHODS | {"anvil_setBalance", "anvil_setBlockTimestampInterval"}
EVIDENCE_METHODS = READ_METHODS | {"debug_traceTransaction", "eth_getTransactionByHash",
                                   "eth_getBlockByNumber"}
PHASE_METHODS = {"setup": SETUP_METHODS, "window": WINDOW_METHODS, "observe": READ_METHODS,
                 "evidence": EVIDENCE_METHODS}
ALL_METHODS = sorted(set().union(*PHASE_METHODS.values()))
# Deterministic chain time: a fixed genesis timestamp (the same instant route A warps to) and,
# set by recipe.deploy() in the audited setup phase, a fixed 1 s step per block. Wall-clock
# timestamps made gas (and so replay digests) depend on whether two blocks shared a second.
GENESIS_TIMESTAMP = 1_700_000_000
BLOCK_TIMESTAMP_INTERVAL_S = 1
# Route B actor gas (B5-1): the actor's window transactions pay a fixed, recorded gas price, and
# recipe.deploy() funds the actor with funding_wei plus a gas allowance of
# max_steps * gas_per_tx * ACTOR_GAS_PRICE_WEI. Route A (forge prank) pays no gas, so both routes
# leave exactly funding_wei spendable as call value. The rule is the verifier's, never a proposal's.
ACTOR_GAS_PRICE_WEI = 2_000_000_000
ANVIL_ARGS = ["--accounts", str(DEFAULT_ACCOUNTS), "--balance", str(DEFAULT_ACCOUNT_BALANCE_ETH),
              "--hardfork", EVM_VERSION, "--chain-id", "31337", "--timestamp", str(GENESIS_TIMESTAMP), "--silent"]


class PolicyViolation(RuntimeError):
    """A call outside what the current phase permits."""


class RpcError(RuntimeError):
    pass


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Anvil:
    """A disposable local node. Use as a context manager.

    In container mode (verification.sandbox) this returns a sandbox.ContainerAnvil
    instead: the same surface (url, argv), with the node isolated behind the
    RPC allowlist proxy.
    """

    def __new__(cls, port: Optional[int] = None, extra_methods: Sequence[str] = ()):
        # extra_methods: trusted callers only (the local registry needs anvil_dumpState /
        # anvil_loadState to persist its chain). Attempts never pass any.
        if sandbox.mode() == "container":
            return sandbox.ContainerAnvil(ANVIL_ARGS, sorted(set(ALL_METHODS) | set(extra_methods)))
        return super().__new__(cls)

    def __init__(self, port: Optional[int] = None, extra_methods: Sequence[str] = ()):
        self.port = port or _free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.proc: Optional[subprocess.Popen] = None
        self.argv: List[str] = []

    def __enter__(self) -> "Anvil":
        self.argv = [foundry_bin("anvil"), "--port", str(self.port), "--host", "127.0.0.1", *ANVIL_ARGS]
        self.proc = subprocess.Popen(self.argv, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        deadline = time.time() + 30
        while time.time() < deadline:
            if self.proc.poll() is not None:
                err = self.proc.stderr.read().decode(errors="replace") if self.proc.stderr else ""
                raise RpcError(f"anvil exited early: {err.strip()}")
            try:
                _post(self.url, "eth_chainId", [])
                return self
            except OSError:
                time.sleep(0.1)
        self.__exit__(None, None, None)
        raise RpcError("anvil did not start within 30s")

    def __exit__(self, *exc) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)
        if self.proc and self.proc.stderr:
            self.proc.stderr.close()


_request_id = 0


def _post(url: str, method: str, params: list) -> Any:
    global _request_id
    _request_id += 1
    body = json.dumps({"jsonrpc": "2.0", "id": _request_id, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        doc = json.loads(resp.read())
    if "error" in doc:
        raise RpcError(f"{method}: {doc['error']}")
    return doc["result"]


class Chain:
    """Policy-enforcing RPC client. All verifier traffic goes through here."""

    def __init__(self, url: str):
        self.url = url
        self.phase = "setup"
        self.actor: Optional[str] = None
        self.actor_signer = None            # set by the replay driver: the actor signs its own raw txs
        self.audit: List[Dict[str, Any]] = []   # every privileged/setup call
        self.rpc_log: List[Dict[str, Any]] = []
        self.window_txs: List[str] = []         # tx hashes sent inside the window
        self.window_opened_seq: Optional[int] = None
        self.window_closed_seq: Optional[int] = None
        self._seq = 0
        self._window_used = False

    # -- policy -----------------------------------------------------------
    def enter_window(self, actor: str) -> None:
        if self._window_used:
            raise PolicyViolation("a chain has exactly one check window")
        self._window_used = True
        self.phase = "window"
        self.actor = actor.lower()
        self.window_opened_seq = self._seq

    def enter_observe(self) -> None:
        if self.phase == "window":
            self.window_closed_seq = self._seq
        self.phase = "observe"

    def enter_evidence(self) -> None:
        if self.phase == "window":
            raise PolicyViolation("close the window (enter_observe) before collecting evidence")
        self.phase = "evidence"

    def _allowed(self, method: str) -> set:
        return PHASE_METHODS[self.phase]

    def rpc(self, method: str, params: list) -> Any:
        if method not in self._allowed(method):
            raise PolicyViolation(f"{method} is not permitted in phase {self.phase!r}")
        if method == "eth_sendTransaction" and self.phase == "window":
            sender = str(params[0].get("from", "")).lower()
            if sender != self.actor:
                raise PolicyViolation(f"window transaction from {sender}, only the actor {self.actor} may send")
        if method == "eth_sendRawTransaction" and self.phase == "window":
            try:
                recovered = Account.recover_transaction(params[0]).lower()
            except Exception as exc:
                raise PolicyViolation(f"window raw transaction could not be recovered: {exc}")
            if recovered != self.actor:
                raise PolicyViolation(f"window raw transaction signed by {recovered}, "
                                      f"only the actor {self.actor} may send")
        self._seq += 1
        self.rpc_log.append({"seq": self._seq, "phase": self.phase, "method": method})
        if self.phase == "setup" and method.startswith("anvil_"):
            self.audit.append({"seq": self._seq, "phase": self.phase, "method": method, "params": params})
        result = _post(self.url, method, params)
        if method in ("eth_sendTransaction", "eth_sendRawTransaction") and self.phase == "window":
            self.window_txs.append(result)
        return result

    # -- helpers ----------------------------------------------------------
    def accounts(self) -> List[str]:
        return [a.lower() for a in self.rpc("eth_accounts", [])]

    def block_number(self) -> int:
        return int(self.rpc("eth_blockNumber", []), 16)

    def balance(self, address: str, block: Any = "latest") -> int:
        tag = hex(block) if isinstance(block, int) else block
        return int(self.rpc("eth_getBalance", [address, tag]), 16)

    def call(self, to: str, data: str, block: Any = "latest") -> str:
        tag = hex(block) if isinstance(block, int) else block
        return self.rpc("eth_call", [{"to": to, "data": data}, tag])

    def storage(self, address: str, slot: int, block: Any = "latest") -> int:
        tag = hex(block) if isinstance(block, int) else block
        return int(self.rpc("eth_getStorageAt", [address, hex(slot), tag]), 16)

    def send(self, sender: str, to: Optional[str], data: str = "0x", value: int = 0,
             gas: int = 3_000_000) -> Dict[str, Any]:
        """Send a transaction from an unlocked dev account; return its receipt.

        Anvil automines, so the receipt is available immediately. A reverted
        transaction returns a receipt with status 0x0; it is not an exception.
        """
        if self.phase == "window" and self.actor_signer is not None and sender.lower() == self.actor:
            # the actor signs its own transaction; no unlocked dev account is used in the window
            raw = self._sign_actor_tx(to, data, value, gas)
            tx_hash = self.rpc("eth_sendRawTransaction", [raw])
        else:
            tx = {"from": sender, "data": data, "value": hex(value), "gas": hex(gas)}
            if self.phase == "window" and sender.lower() == self.actor:
                tx["gasPrice"] = hex(ACTOR_GAS_PRICE_WEI)     # same fixed actor gas price (B5-1)
            if to is not None:
                tx["to"] = to
            tx_hash = self.rpc("eth_sendTransaction", [tx])
        receipt = None
        deadline = time.time() + 30
        while receipt is None and time.time() < deadline:
            receipt = self.rpc("eth_getTransactionReceipt", [tx_hash])
            if receipt is None:
                time.sleep(0.02)
        if receipt is None:
            raise RpcError(f"no receipt for {tx_hash}")
        return receipt

    def set_balance(self, address: str, wei: int) -> None:
        self.rpc("anvil_setBalance", [address, hex(wei)])

    def _sign_actor_tx(self, to: Optional[str], data: str, value: int, gas: int) -> str:
        tx = {"value": value, "gas": gas, "gasPrice": ACTOR_GAS_PRICE_WEI,
              "nonce": int(self.rpc("eth_getTransactionCount", [self.actor, "pending"]), 16),
              "chainId": int(self.rpc("eth_chainId", []), 16), "data": data}
        if to is not None:
            tx["to"] = to
        raw = self.actor_signer.sign(tx)
        return raw if raw.startswith("0x") else "0x" + raw


def receipt_ok(receipt: Dict[str, Any]) -> bool:
    return receipt.get("status") == "0x1"


def gas_cost(receipt: Dict[str, Any]) -> int:
    return int(receipt["gasUsed"], 16) * int(receipt["effectiveGasPrice"], 16)


class ReadOnlyView:
    """The only object an oracle receives: balance and eth_call at a block."""

    def __init__(self, chain: Chain):
        self._chain = chain

    def balance(self, address: str, block: int) -> int:
        return self._chain.balance(address, block)

    def call(self, to: str, data: str, block: int) -> str:
        return self._chain.call(to, data, block)

    def storage(self, address: str, slot: int, block: int) -> int:
        return self._chain.storage(address, slot, block)
