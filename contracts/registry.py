"""Local AuditRegistry: deploy, commit, read, persist (P3.3).

The registry lives on a local Anvil node whose state is saved between runs
(anvil_dumpState / anvil_loadState) under artifacts/registry/. Account 0 is
the admin, account 1 the authorized issuer (local dev accounts; signed raw
transactions are backlog B1-2). Registry signing happens here, outside the
verification workers.

    python -m contracts.registry info
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from evidence.canonical import canonical_sha256, sha256_file
from verification.chain import Anvil, _post, receipt_ok
from verification.compiler import compile_contract
from verification.recipe import REPO_ROOT

SOURCE = Path(__file__).with_name("AuditRegistry.sol")
DEFAULT_DIR = REPO_ROOT / "artifacts" / "registry"
VERDICT_CODE = {None: 0, "CONFIRMED": 1, "UNCONFIRMED": 2, "VERIFIED_NEGATIVE_SCOPE": 3}
CODE_VERDICT = {v: k for k, v in VERDICT_CODE.items()}
GAS = 3_000_000

SIG_COMMIT = "commit(bytes32,bytes32,bytes32,bytes32,uint8,uint256)"
SIG_GET = "get(uint256)"
SIG_LATEST = "latest(address,bytes32)"
SIG_COUNT = "count()"
SIG_REVOKE = "revoke(uint256,bytes32)"
SIG_SET_ISSUER = "setIssuer(address,bool)"
SIG_REVOKED = "revoked(uint256)"
SIG_SUPERSEDED_BY = "supersededBy(uint256)"


class RegistryError(RuntimeError):
    pass


def _word(value: Any) -> str:
    if isinstance(value, bool):
        return f"{int(value):064x}"
    if isinstance(value, int):
        return f"{value:064x}"
    s = str(value).lower()
    if s.startswith("sha256:"):
        s = s[7:]
    if s.startswith("0x"):
        s = s[2:]
    if len(s) == 40:                       # address
        return s.rjust(64, "0")
    if len(s) == 64:                       # bytes32
        return s
    raise RegistryError(f"cannot encode {value!r}")


def _words(data: str) -> List[str]:
    data = data[2:] if data.startswith("0x") else data
    return [data[i:i + 64] for i in range(0, len(data), 64)]


# The registry persists its local chain between runs: in container mode its node must also
# allow the state dump/load calls (never granted to verification attempts).
REGISTRY_NODE_METHODS = ("anvil_dumpState", "anvil_loadState")


class LocalRegistry:
    """Context manager: starts Anvil, restores saved state, deploys on first use, saves state on exit."""

    def __init__(self, state_dir: Optional[Path] = None):
        self.dir = Path(state_dir) if state_dir else DEFAULT_DIR
        self.info_path = self.dir / "registry.json"
        self.state_path = self.dir / "anvil_state.hex"
        self.anvil: Optional[Anvil] = None
        self.info: Dict[str, Any] = {}
        self.art = compile_contract(SOURCE, "AuditRegistry")

    # ---- lifecycle ---------------------------------------------------------
    def __enter__(self) -> "LocalRegistry":
        self.anvil = Anvil(extra_methods=REGISTRY_NODE_METHODS).__enter__()
        try:
            accounts = self.rpc("eth_accounts", [])
            self.admin, self.issuer = accounts[0].lower(), accounts[1].lower()
            if self.state_path.is_file():
                if not self.info_path.is_file():
                    raise RegistryError(f"{self.state_path} exists without {self.info_path}")
                self.rpc("anvil_loadState", [self.state_path.read_text(encoding="utf-8").strip()])
                self.info = json.loads(self.info_path.read_text(encoding="utf-8"))
                code = self.rpc("eth_getCode", [self.info["address"], "latest"])
                if canonical_sha256(code.lower()) != self.info["runtime_code_sha256"]:
                    raise RegistryError("restored registry code does not match registry.json")
            else:
                self._deploy()
        except Exception:
            self.anvil.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc) -> None:
        try:
            if self.anvil and self.info:
                state = self.rpc("anvil_dumpState", [])
                self.dir.mkdir(parents=True, exist_ok=True)
                tmp = self.state_path.with_suffix(".tmp")
                tmp.write_text(state, encoding="utf-8")
                os.replace(tmp, self.state_path)
        finally:
            if self.anvil:
                self.anvil.__exit__(None, None, None)

    def rpc(self, method: str, params: list) -> Any:
        return _post(self.anvil.url, method, params)

    def _send(self, sender: str, to: Optional[str], data: str) -> Dict[str, Any]:
        tx = {"from": sender, "data": data, "gas": hex(GAS)}
        if to:
            tx["to"] = to
        h = self.rpc("eth_sendTransaction", [tx])
        deadline = time.time() + 30
        while time.time() < deadline:            # anvil automines; the receipt can lag a moment
            receipt = self.rpc("eth_getTransactionReceipt", [h])
            if receipt is not None:
                return receipt
            time.sleep(0.02)
        raise RegistryError(f"no receipt for {h}")

    def _calldata(self, sig: str, *args: Any) -> str:
        return "0x" + self.art.selectors[sig] + "".join(_word(a) for a in args)

    def _call(self, sig: str, *args: Any) -> List[str]:
        return _words(self.rpc("eth_call", [{"to": self.info["address"], "data": self._calldata(sig, *args)},
                                            "latest"]))

    def _deploy(self) -> None:
        r = self._send(self.admin, None, self.art.bytecode)
        if not receipt_ok(r):
            raise RegistryError("registry deployment reverted")
        address = r["contractAddress"].lower()
        self.info = {"address": address, "chain_id": int(self.rpc("eth_chainId", []), 16),
                     "admin": self.admin, "issuer": self.issuer, "source": SOURCE.relative_to(REPO_ROOT).as_posix(),
                     "source_sha256": self.art.source_sha256, "deploy_tx": r["transactionHash"]}
        r2 = self._send(self.admin, address, self._calldata(SIG_SET_ISSUER, self.issuer, True))
        if not receipt_ok(r2):
            raise RegistryError("setIssuer reverted")
        self.info["runtime_code_sha256"] = canonical_sha256(self.rpc("eth_getCode", [address, "latest"]).lower())
        self.dir.mkdir(parents=True, exist_ok=True)
        self.info_path.write_text(json.dumps(self.info, indent=2, sort_keys=True), encoding="utf-8")

    # ---- API ---------------------------------------------------------------
    def commit(self, *, target_id: str, runtime_code_hash: str, manifest_hash: str, report_hash: str,
               verdict: Optional[str], sender: Optional[str] = None,
               supersede: bool = True) -> Tuple[int, Dict[str, Any]]:
        """Commit a record. With supersede=True a previous record for the target is superseded explicitly."""
        sender = sender or self.issuer
        prev = self.latest(sender, target_id) if supersede else 0
        data = self._calldata(SIG_COMMIT, target_id, runtime_code_hash, manifest_hash, report_hash,
                              VERDICT_CODE[verdict], prev)
        r = self._send(sender, self.info["address"], data)
        if not receipt_ok(r):
            raise RegistryError(f"commit reverted (tx {r['transactionHash']})")
        return self.count(), {"tx": r["transactionHash"], "block": int(r["blockNumber"], 16), "supersedes": prev}

    def revoke(self, record_id: int, reason_hash: str, sender: Optional[str] = None) -> Dict[str, Any]:
        r = self._send(sender or self.issuer, self.info["address"], self._calldata(SIG_REVOKE, record_id, reason_hash))
        if not receipt_ok(r):
            raise RegistryError(f"revoke reverted (tx {r['transactionHash']})")
        return {"tx": r["transactionHash"]}

    def count(self) -> int:
        return int(self._call(SIG_COUNT)[0], 16)

    def latest(self, issuer: str, target_id: str) -> int:
        return int(self._call(SIG_LATEST, issuer, target_id)[0], 16)

    def get(self, record_id: int) -> Dict[str, Any]:
        w = self._call(SIG_GET, record_id)
        if len(w) < 8:
            raise RegistryError(f"record {record_id} not found")
        return {"id": record_id, "issuer": "0x" + w[0][24:], "target_id": "sha256:" + w[1],
                "runtime_code_hash": "sha256:" + w[2], "manifest_hash": "sha256:" + w[3],
                "report_hash": "sha256:" + w[4], "verdict": CODE_VERDICT[int(w[5], 16)],
                "block": int(w[6], 16), "supersedes": int(w[7], 16),
                "superseded_by": int(self._call(SIG_SUPERSEDED_BY, record_id)[0], 16),
                "revoked": bool(int(self._call(SIG_REVOKED, record_id)[0], 16))}

    def raw_send(self, sender: str, sig: str, *args: Any) -> Dict[str, Any]:
        """For tests: send any registry call from any account and return the receipt."""
        return self._send(sender, self.info["address"], self._calldata(sig, *args))


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if argv[:1] != ["info"]:
        print(__doc__)
        return 2
    with LocalRegistry() as reg:
        print(json.dumps({**reg.info, "records": reg.count()}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
