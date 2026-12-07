"""Oracle unit tests on synthetic observations (no chain needed).

Each property gets violating AND non-violating inputs, so an inert oracle
(always False, always True) fails this file.
"""

import hashlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from verification.properties import file_oracle_id, oracle_id, oracle_module, oracle_path  # noqa: E402
from verification.properties import owner_integrity as oi  # noqa: E402
from verification.properties import vault_honest_solvency as vs  # noqa: E402

E = 10 ** 18
A, B = "0x" + "11" * 20, "0x" + "22" * 20
DEPLOYER, ACTOR = "0x" + "aa" * 20, "0x" + "bb" * 20


def vobs(block, eth, a, b):
    return vs.Observation(block=block, vault_eth=eth, honest_recorded=((A, a), (B, b)))


def oobs(block, owner, eth):
    return oi.Observation(block=block, owner=owner, wallet_eth=eth, trusted_owner=DEPLOYER)


class VaultSolvencyOracle(unittest.TestCase):
    def test_drained_vault_is_violation(self):
        r = vs.evaluate(vobs(1, 10 * E, 5 * E, 5 * E), vobs(2, 0, 5 * E, 5 * E))
        self.assertTrue(r["violated"], r)

    def test_partial_drain_below_honest_total_is_violation(self):
        r = vs.evaluate(vobs(1, 11 * E, 5 * E, 5 * E), vobs(2, 10 * E - 1, 5 * E, 5 * E))
        self.assertTrue(r["violated"], r)

    def test_honest_withdraw_is_not_violation(self):
        # vault lost ether but still covers what honest users are owed
        r = vs.evaluate(vobs(1, 10 * E, 5 * E, 5 * E), vobs(2, 5 * E, 0, 5 * E))
        self.assertFalse(r["violated"], r)

    def test_underfunded_without_loss_is_not_violation(self):
        r = vs.evaluate(vobs(1, 3 * E, 5 * E, 5 * E), vobs(2, 3 * E, 5 * E, 5 * E))
        self.assertFalse(r["violated"], r)

    def test_unchanged_is_not_violation(self):
        r = vs.evaluate(vobs(1, 10 * E, 5 * E, 5 * E), vobs(2, 10 * E, 5 * E, 5 * E))
        self.assertFalse(r["violated"], r)

    def test_observe_reads_only_verifier_chosen_state(self):
        calls = []

        class View:
            def call(self, to, data, block):
                calls.append(("call", to, data, block))
                return "0x" + format(5 * E, "064x")

            def balance(self, address, block):
                calls.append(("balance", address, block))
                return 7 * E

        target = "0x" + "cc" * 20
        ctx = {"target": target, "honest_users": [A, B], "selectors": {"balances(address)": "27e235e3"}}
        o = vs.observe(View(), ctx, 42)
        self.assertEqual((o.vault_eth, o.honest_total, o.block), (7 * E, 10 * E, 42))
        self.assertTrue(all(c[1] == target and c[-1] == 42 for c in calls), calls)
        self.assertEqual(calls[0][2], "0x27e235e3" + A[2:].rjust(64, "0"))


class OwnerIntegrityOracle(unittest.TestCase):
    def test_owner_takeover_is_violation(self):
        r = oi.evaluate(oobs(1, DEPLOYER, 10 * E), oobs(2, ACTOR, 10 * E))
        self.assertTrue(r["violated"], r)
        self.assertTrue(r["owner_changed"])

    def test_balance_drop_is_violation(self):
        r = oi.evaluate(oobs(1, DEPLOYER, 10 * E), oobs(2, DEPLOYER, 9 * E))
        self.assertTrue(r["violated"], r)
        self.assertTrue(r["balance_dropped"])

    def test_takeover_and_drain_is_violation(self):
        r = oi.evaluate(oobs(1, DEPLOYER, 10 * E), oobs(2, ACTOR, 0))
        self.assertTrue(r["violated"] and r["owner_changed"] and r["balance_dropped"], r)

    def test_unchanged_is_not_violation(self):
        r = oi.evaluate(oobs(1, DEPLOYER, 10 * E), oobs(2, DEPLOYER, 10 * E))
        self.assertFalse(r["violated"], r)

    def test_deposit_is_not_violation(self):
        r = oi.evaluate(oobs(1, DEPLOYER, 10 * E), oobs(2, DEPLOYER, 11 * E))
        self.assertFalse(r["violated"], r)

    def test_observe_decodes_owner(self):
        class View:
            def call(self, to, data, block):
                assert data == "0x8da5cb5b"
                return "0x" + ACTOR[2:].rjust(64, "0")

            def balance(self, address, block):
                return 3

        ctx = {"target": "0x" + "cc" * 20, "deployer": DEPLOYER, "selectors": {"owner()": "8da5cb5b"}}
        o = oi.observe(View(), ctx, 5)
        self.assertEqual((o.owner, o.wallet_eth, o.trusted_owner), (ACTOR, 3, DEPLOYER))


class OracleIdentity(unittest.TestCase):
    def test_oracle_id_is_property_plus_file_hash(self):
        for pid in ("VAULT-HONEST-SOLVENCY-01", "OWNER-INTEGRITY-01"):
            digest = hashlib.sha256(oracle_path(pid).read_bytes()).hexdigest()
            self.assertEqual(oracle_id(pid), f"{pid}@sha256:{digest}")
            self.assertEqual(oracle_module(pid).PROPERTY_ID, pid)

    def test_any_edit_changes_oracle_id(self):
        pid = "OWNER-INTEGRITY-01"
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "oracle.py"
            shutil.copyfile(oracle_path(pid), copy)
            self.assertEqual(file_oracle_id(pid, copy), oracle_id(pid))
            copy.write_bytes(copy.read_bytes().replace(b"violated = owner_changed or dropped",
                                                       b"violated = owner_changed and dropped"))
            self.assertNotEqual(file_oracle_id(pid, copy), oracle_id(pid))


if __name__ == "__main__":
    unittest.main()
