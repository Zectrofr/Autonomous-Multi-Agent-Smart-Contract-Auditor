"""Signed raw transactions for the registry issuer and the verifier's actor (B1-2, B3-2).

No unlocked dev account signs a registry transaction or a window transaction. Keys are
verifier-held (local keystore) and never leave it. Groundwork for the Sepolia registry (X2).
"""

import json
import tempfile
import unittest
from pathlib import Path

from support import ROOT, gate

from eth_account import Account
from verification.keystore import Keystore


class KeystoreUnit(unittest.TestCase):
    def test_keys_are_stable_sign_and_never_leak(self):
        ks = Keystore(tempfile.mkdtemp())
        a = ks.signer("actor")
        self.assertEqual(a.address, ks.signer("actor").address)      # persisted, stable
        self.assertEqual(repr(a), f"Signer({a.address})")            # repr shows the address, never the key
        secret = json.loads((Path(ks.dir) / "keys.json").read_text(encoding="utf-8"))["actor"]["__private_key__"]
        self.assertNotIn(secret.lstrip("0x"), repr(a))               # the private key never appears in the repr
        self.assertNotEqual(ks.signer("actor").address, ks.signer("registry-issuer").address)
        tx = {"to": "0x" + "11" * 20, "value": 0, "gas": 21000, "gasPrice": 10 ** 9,
              "nonce": 0, "chainId": 31337, "data": "0x"}
        raw = a.sign(tx)
        raw = raw if raw.startswith("0x") else "0x" + raw
        self.assertEqual(Account.recover_transaction(raw).lower(), a.address)

    def test_keystore_file_holds_no_plaintext_in_the_signer_object(self):
        d = tempfile.mkdtemp()
        ks = Keystore(d)
        ks.signer("actor")
        blob = (Path(d) / "keys.json").read_text(encoding="utf-8")
        # the file is the local secret store (gitignored); the Signer object must not expose it
        self.assertIn("actor", json.loads(blob))
        a = ks.signer("actor")
        self.assertFalse(any(k.startswith("_Signer__") and isinstance(v, str) and v in repr(a)
                             for k, v in vars(a).items()))


@gate
class RegistrySigned(unittest.TestCase):
    def _reg(self):
        from contracts.registry import LocalRegistry
        return LocalRegistry(Path(tempfile.mkdtemp()), keystore_dir=Path(tempfile.mkdtemp()))

    def test_issuer_signs_and_outsider_is_rejected(self):
        from contracts.registry import SIG_COMMIT, receipt_ok
        h = lambda c: "0x" + c * 64  # noqa: E731
        with self._reg() as reg:
            self.assertIn("signed by verifier-held keys", reg.info["signing"])
            rid, meta = reg.commit(target_id=h("a"), runtime_code_hash=h("b"), manifest_hash=h("c"),
                                   report_hash=h("d"), verdict="CONFIRMED")
            rec = reg.get(rid)
            self.assertEqual(rec["issuer"], reg.issuer)                       # recovered signer == issuer
            self.assertTrue(meta["tx"].startswith("0x"))
            bad = reg.raw_send("outsider", SIG_COMMIT, h("a"), h("b"), h("c"), h("d"), 1, 0)
            self.assertFalse(receipt_ok(bad))                                 # unauthorised key cannot commit


@gate
class ActorSigned(unittest.TestCase):
    def test_window_transactions_are_signed_by_the_actor_key(self):
        from verification.attempt import load_manifest, run_attempt
        from verification.keystore import actor_signer
        tmp = Path(tempfile.mkdtemp())
        r = run_attempt(ROOT / "verification/recipes/reentrancy-faulty.json",
                        ROOT / "verification/reference/reentrancy-drain.json", "sign", artifacts_root=tmp)
        self.assertEqual((r["verdict"], r["reason_code"]), ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"))
        run1 = tmp / "sign" / "verification"
        att = json.loads(next(run1.glob("*/route_b/run-1/attribution.json")).read_text(encoding="utf-8"))
        self.assertEqual(att["actor"], actor_signer().address)               # the keystore actor, not a dev account
        self.assertTrue(att["checks"]["every_window_tx_from_actor"])
        self.assertTrue(att["checks"]["mined_window_txs_from_actor"])
        txs = json.loads(next(run1.glob("*/route_b/run-1/transactions.json")).read_text(encoding="utf-8"))["transactions"]
        self.assertTrue(txs and all(t["from"].lower() == actor_signer().address for t in txs))
        # the window used raw-transaction submission, not an unlocked eth_sendTransaction
        rpc = json.loads(next(run1.glob("*/route_b/run-1/rpc_log.json")).read_text(encoding="utf-8"))
        methods = {e["method"] for e in rpc if e["phase"] == "window"}
        self.assertIn("eth_sendRawTransaction", methods)
        self.assertNotIn("eth_sendTransaction", methods)


if __name__ == "__main__":
    unittest.main()
