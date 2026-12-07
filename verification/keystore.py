"""Verifier-held local signing keys (backlog B1-2).

Keys are generated once into a gitignored local keystore (.keystore/ by default) and reused.
A private key is never returned by any public function, printed, or written to a log or an
artifact: callers get an address and a sign(tx) callable. The keystore is for local Anvil and
the planned Sepolia work (X2); it is not a secret-management system.

    python -m verification.keystore list        # addresses only, never keys
"""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from eth_account import Account
from eth_utils import to_checksum_address

from verification.recipe import REPO_ROOT

DEFAULT_DIR = REPO_ROOT / ".keystore"
_SECRET = "__private_key__"


class KeystoreError(RuntimeError):
    pass


class Signer:
    """An address plus a sign(tx_dict) -> raw hex. The private key stays inside."""

    def __init__(self, address: str, key: str):
        self.address = address.lower()
        self.__key = key                      # name-mangled; never serialised or logged

    def sign(self, tx: Dict[str, Any]) -> str:
        tx = dict(tx)
        if tx.get("to"):                       # eth_account wants a checksum address or bytes
            tx["to"] = to_checksum_address(tx["to"])
        signed = Account.sign_transaction(tx, self.__key)
        return signed.raw_transaction.hex() if hasattr(signed, "raw_transaction") else signed.rawTransaction.hex()

    def __repr__(self) -> str:                 # no key in the repr
        return f"Signer({self.address})"


class Keystore:
    def __init__(self, directory: Optional[Path] = None):
        self.dir = Path(directory) if directory else DEFAULT_DIR
        self.path = self.dir / "keys.json"

    def _load(self) -> Dict[str, Dict[str, str]]:
        if not self.path.is_file():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, data: Dict[str, Dict[str, str]]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)
        try:
            os.chmod(self.path, stat.S_IRUSR | stat.S_IWUSR)   # best effort (POSIX)
        except OSError:
            pass

    def signer(self, name: str) -> Signer:
        """Return the named signer, generating and persisting a fresh key the first time."""
        if not name or not name.replace("-", "").replace("_", "").isalnum():
            raise KeystoreError(f"bad key name {name!r}")
        data = self._load()
        if name not in data:
            acct = Account.create()
            data[name] = {"address": acct.address.lower(), _SECRET: acct.key.hex()}
            self._save(data)
        entry = data[name]
        return Signer(entry["address"], entry[_SECRET])

    def address(self, name: str) -> str:
        return self.signer(name).address

    def names(self) -> list:
        return sorted(self._load())


def actor_signer(name: str = "actor") -> Signer:
    """The verifier's shared actor key (generated and persisted on first use)."""
    return Keystore().signer(name)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    ks = Keystore()
    if argv and argv[0] == "list":
        for name in ks.names():
            print(f"{name}\t{ks.address(name)}")       # addresses only
        return 0
    print(__doc__.strip().splitlines()[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
