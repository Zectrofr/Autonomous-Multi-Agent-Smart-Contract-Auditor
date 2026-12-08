"""X2 local build: AuditGate Foundry suite, Anvil deployment through contracts.gate, Sepolia refusals.

Run: AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest tests.blockchain.test_x2_gate -v
"""

import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import gate as toolchain_gate  # noqa: E402  (tests/blockchain/support.py)

from contracts import gate as G
from contracts.registry import REGISTRY_NODE_METHODS
from verification.chain import Anvil
from verification.keystore import Keystore
from verification.toolchain import foundry_bin

ROOT = Path(__file__).resolve().parents[2]


class SepoliaRefusals(unittest.TestCase):
    def test_refuses_without_env(self):
        env = {k: v for k, v in os.environ.items() if k not in ("SEPOLIA_RPC_URL", "AMASCA_SEPOLIA_SIGNER")}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(G.main(["deploy", "--network", "sepolia"]), 2)

    def test_refuses_unknown_key(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {
                "SEPOLIA_RPC_URL": "http://127.0.0.1:9", "AMASCA_SEPOLIA_SIGNER": "nope", "AMASCA_KEYSTORE_DIR": d}):
            self.assertEqual(G.main(["deploy", "--network", "sepolia", "--broadcast"]), 2)

    def test_refuses_wrong_chain(self):
        with tempfile.TemporaryDirectory() as d:
            Keystore(Path(d)).signer("pub")
            with mock.patch.dict(os.environ, {"SEPOLIA_RPC_URL": "http://x", "AMASCA_SEPOLIA_SIGNER": "pub",
                                              "AMASCA_KEYSTORE_DIR": d}), \
                    mock.patch.object(G.Chain, "rpc", lambda self, m, p: hex(31337) if m == "eth_chainId" else None):
                self.assertEqual(G.main(["deploy", "--network", "sepolia", "--broadcast"]), 2)

    def test_never_funds_non_local(self):
        c = G.Chain.__new__(G.Chain)
        c.local = False
        with self.assertRaises(G.GateError):
            c.fund("0x" + "11" * 20)


@toolchain_gate
class FoundrySuite(unittest.TestCase):
    def test_forge_policy_branches_pass(self):
        p = subprocess.run([foundry_bin("forge"), "test", "--root", str(ROOT / "contracts")],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=900)
        self.assertEqual(p.returncode, 0, p.stdout[-3000:] + p.stderr[-2000:])
        self.assertIn("0 failed", p.stdout)


@toolchain_gate
class AnvilDeployment(unittest.TestCase):
    def test_deploy_and_decide_on_anvil(self):
        with tempfile.TemporaryDirectory() as d, Anvil(extra_methods=REGISTRY_NODE_METHODS) as node:
            chain = G.Chain(node.url, local=True)
            keys = Keystore(Path(d))
            stack = G.deploy_stack(chain, keys, escrow_wei=10 ** 18)
            arts = G.build()
            reg, gate = stack["AuditRegistry"]["address"], stack["AuditGate"]["address"]
            admin = keys.signer("gate-admin")
            issuer, attester = keys.signer("iss"), keys.signer("att")
            for s in (issuer, attester):
                chain.fund(s.address)
            chain.tx(admin, reg, G.calldata(arts["AuditRegistry"], "setIssuer(address,bool)", issuer.address, True))
            chain.tx(admin, gate, G.calldata(arts["AuditGate"], "setTrustedIssuer(address,bool)", issuer.address, True))
            chain.tx(admin, gate, G.calldata(arts["AuditGate"], "setAttester(address,bool)", attester.address, True))

            target = stack["GatedEscrow"]["address"]          # any deployed code will do as a demo target
            code_sha = hashlib.sha256(chain.code(target)).hexdigest()

            def decide():
                w = chain.call(gate, G.calldata(arts["AuditGate"], "decide(address)", target))
                return G.DECISIONS[int(w[0], 16)]

            self.assertEqual(decide(), "DENY_UNKNOWN")
            manifest = "sha256:" + "ab" * 32
            for verdict, want in ((2, "ADMIT"), (1, "DENY_CONFIRMED")):
                prev = int(chain.call(reg, G.calldata(arts["AuditRegistry"], "count()"))[0], 16)
                chain.tx(issuer, reg, G.calldata(arts["AuditRegistry"],
                                                 "commit(bytes32,bytes32,bytes32,bytes32,uint8,uint256)",
                                                 "sha256:" + "11" * 32, "sha256:" + code_sha, manifest,
                                                 "sha256:" + "cd" * 32, verdict, prev))
                rid = prev + 1
                latest_att = int(chain.call(gate, G.calldata(arts["AuditGate"], "latestAttestation(address,address)",
                                                             attester.address, target))[0], 16)
                chain.tx(attester, gate, G.calldata(
                    arts["AuditGate"], "attest(address,address,uint256,bytes32,bytes32,uint64,bool,uint256)",
                    target, "0x" + "0" * 40, rid, manifest, "sha256:" + "ee" * 32, 0, True, latest_att))
                self.assertEqual(decide(), want)


if __name__ == "__main__":
    unittest.main()
