"""P1.2 acceptance gate on real Anvil + forge.

One full attempt per fixture (route A Forge simulation + two fresh route B
Anvil replays + manifest) runs once in setUpModule into a temp artifacts root.
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from support import REASON, gate  # noqa: E402
from evidence.validate import validate  # noqa: E402
from verification import verdicts as V  # noqa: E402
from verification.properties import oracle_id  # noqa: E402
from verification.trusted_set import trusted_set_sha256  # noqa: E402

RECIPES = ROOT / "verification" / "recipes"
REF = ROOT / "verification" / "reference"
DATA = Path(__file__).resolve().parent / "data"
PROPOSAL = {"reentrancy": REF / "reentrancy-drain.json", "access": REF / "access-takeover.json"}
FIRST_CONTRACT = "0x5fbdb2315678afecb367f032d93f642f64180aa3"  # deployer nonce 0 on a fresh chain
# The actor signs its own raw transactions (verifier-held key); eth_sendRawTransaction is the
# actor's transaction, and eth_getTransactionCount / eth_gasPrice are the reads that build it.
WINDOW_OK = {"eth_sendTransaction", "eth_sendRawTransaction", "eth_getTransactionCount",
             "eth_gasPrice", "eth_getTransactionReceipt", "eth_call", "eth_getBalance",
             "eth_getCode", "eth_blockNumber", "eth_chainId", "eth_accounts"}

TMP = None
RESULTS = {}


def setUpModule():  # noqa: N802
    global TMP
    if REASON:
        return
    from verification.attempt import run_attempt
    TMP = Path(tempfile.mkdtemp(prefix="amasca-p12-"))
    for cls in ("reentrancy", "access"):
        for variant in ("faulty", "patched"):
            RESULTS[(cls, variant)] = run_attempt(RECIPES / f"{cls}-{variant}.json", PROPOSAL[cls],
                                                  "gate", artifacts_root=TMP)


def tearDownModule():  # noqa: N802
    if TMP:
        shutil.rmtree(TMP, ignore_errors=True)


def attempt_dir(r):
    return Path(r["evidence_manifest_ref"]["path"]).parent


def manifest(r):
    from verification.attempt import load_manifest
    return load_manifest(r)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@gate
class Verdicts(unittest.TestCase):
    def _common(self, r, cls):
        from verification.attempt import ATTEMPT_RESULT_FIELDS
        self.assertEqual(tuple(r), ATTEMPT_RESULT_FIELDS)          # no extra top-level fields
        self.assertEqual(r["schema_version"], "0.1.0-proposal")
        self.assertEqual(r["execution_status"], "COMPLETED")
        m = manifest(r)
        self.assertIs(m["fixture"], True)
        self.assertEqual(m["attempt_id"], r["attempt_id"])
        self.assertEqual(m["finding_id"], r["finding_id"])
        self.assertIsNone(m["seed"])
        self.assertEqual(r["resources"]["tokens"], 0)
        self.assertEqual(r["resources"]["attempts"], 1)
        self.assertGreater(r["resources"]["wall_time_ms"], 0)
        self.assertEqual(r["oracle_id"], oracle_id(m["property_id"]))
        self.assertEqual(m["oracle_id"], r["oracle_id"])
        self.assertEqual(m["environment_id"], r["environment_id"])
        self.assertEqual(m["trusted_set_sha256"],
                         trusted_set_sha256(m["property_id"], RECIPES / f"{m['case_id']}.json"))
        self.assertTrue(r["environment_id"].startswith("env:sha256:"))
        self.assertTrue(r["evidence_manifest_ref"]["valid"], r["evidence_manifest_ref"]["errors"])
        self.assertEqual(validate(attempt_dir(r)), [])
        self.assertEqual(len(m["routes"]["B"]), 2)
        self.assertTrue(all(b["attribution_ok"] and b["evidence_complete"] for b in m["routes"]["B"]))
        self.assertEqual(m["routes"]["A"]["label"], "A:forge-simulation")
        self.assertIs(m["routes"]["A"]["confirms"], False)
        self.assertTrue(m["routes"]["A"]["completed"])
        V.check_pair(r["verdict"], r["reason_code"])

    def test_faulty_vault_confirmed(self):
        r = RESULTS[("reentrancy", "faulty")]
        self._common(r, "reentrancy")
        self.assertEqual((r["verdict"], r["reason_code"]), ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"))
        self.assertEqual([b["violated"] for b in manifest(r)["routes"]["B"]], [True, True])
        self.assertEqual(len({b["observation_digest"] for b in manifest(r)["routes"]["B"]}), 1)
        self.assertTrue(manifest(r)["routes"]["A"]["violated"])

    def test_faulty_wallet_confirmed(self):
        r = RESULTS[("access", "faulty")]
        self._common(r, "access")
        self.assertEqual((r["verdict"], r["reason_code"]), ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"))
        self.assertEqual([b["violated"] for b in manifest(r)["routes"]["B"]], [True, True])
        self.assertEqual(len({b["observation_digest"] for b in manifest(r)["routes"]["B"]}), 1)

    def test_patched_vault_no_violation(self):
        r = RESULTS[("reentrancy", "patched")]
        self._common(r, "reentrancy")
        self.assertEqual((r["verdict"], r["reason_code"]), ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"))
        self.assertFalse(manifest(r)["routes"]["A"]["violated"])

    def test_patched_wallet_no_violation(self):
        r = RESULTS[("access", "patched")]
        self._common(r, "access")
        self.assertEqual((r["verdict"], r["reason_code"]), ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"))

    def test_two_fresh_anvil_processes(self):
        for key, r in RESULTS.items():
            for run in (1, 2):
                setup = load(attempt_dir(r) / f"route_b/run-{run}/setup.json")
                # same first-contract address in each run => each run started from an empty chain
                self.assertEqual(setup["target"], FIRST_CONTRACT, key)
                log = load(attempt_dir(r) / f"route_b/run-{run}/rpc_log.json")
                self.assertEqual(log[0]["seq"], 1, key)

    def test_manifest_contents(self):
        r = RESULTS[("reentrancy", "faulty")]
        m = load(attempt_dir(r) / "manifest.json")
        self.assertEqual((m["hash_algorithm"], m["canonical_form"]), ("sha256", "amasca.canonical-json/v1"))
        for key in ("oracle_id", "trusted_set_sha256", "toolchain", "actor_privileges", "setup_audit",
                    "hashes", "routes", "replay_command", "environment_id",
                    # metadata moved out of the AttemptResult
                    "run_id", "attempt_id", "finding_id", "case_id", "fixture", "property_id",
                    "budget", "seed", "proposal_id", "generator", "created_at", "decision"):
            self.assertIn(key, m)
        self.assertEqual({b["label"] for b in m["routes"]["B"]}, {"B:anvil-replay"})
        self.assertEqual(m["routes"]["A"]["label"], "A:forge-simulation")
        self.assertIn("python -m verification.run --recipe", m["replay_command"])
        self.assertTrue({"solc", "evm_version", "foundry", "python"} <= set(m["toolchain"]))
        self.assertTrue(m["hashes"]["build"] and m["hashes"]["sources"])
        raw = (attempt_dir(r) / "manifest.json").read_bytes()
        self.assertNotIn(b"\r\n", raw)


@gate
class NoPrivilegedCallInWindow(unittest.TestCase):
    def test_setup_audit_only_pre_boundary(self):
        for key, r in RESULTS.items():
            for run in (1, 2):
                setup = load(attempt_dir(r) / f"route_b/run-{run}/setup.json")
                audit = setup["setup_audit"]
                self.assertEqual([a["method"] for a in audit],
                                 ["anvil_setBlockTimestampInterval", "anvil_setBalance"], key)
                self.assertTrue(all(a["phase"] == "setup" for a in audit), key)
                self.assertTrue(all(a["seq"] <= setup["window_opened_at_rpc_seq"] for a in audit), key)

    def test_window_rpc_is_actor_transactions_and_reads_only(self):
        for key, r in RESULTS.items():
            for run in (1, 2):
                log = load(attempt_dir(r) / f"route_b/run-{run}/rpc_log.json")
                window = {e["method"] for e in log if e["phase"] == "window"}
                self.assertTrue(window <= WINDOW_OK, (key, window - WINDOW_OK))
                debug_phases = {e["phase"] for e in log if e["method"].startswith("debug_")}
                self.assertEqual(debug_phases, {"evidence"}, key)
                anvil_phases = {e["phase"] for e in log if e["method"].startswith(("anvil_", "evm_"))}
                self.assertEqual(anvil_phases, {"setup"}, key)
                att = load(attempt_dir(r) / f"route_b/run-{run}/attribution.json")
                self.assertTrue(att["ok"], att)

    def test_route_a_cheatcodes_only_in_setup(self):
        for key, r in RESULTS.items():
            res = load(attempt_dir(r) / "route_a/route_a_result.json")
            self.assertEqual({a["cheatcode"] for a in res["setup_audit"]}, {"warp", "deal", "prank"}, key)
            harness = (attempt_dir(r) / "route_a/project/test/AmascaHarness.t.sol").read_text(encoding="utf-8")
            window = harness.split("CHECK BOUNDARY", 1)[1].split("END OF CHECK WINDOW", 1)[0]
            self.assertNotIn("vm.deal", window)
            formed = sum(1 for st in res["steps"] if st.get("formed", True))
            self.assertEqual(window.count("vm.prank(ACTOR, ACTOR)"), formed, key)
            self.assertEqual(window.count("vm."), formed, key)   # prank-as-actor is the only cheatcode


@gate
class ManifestTamper(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amasca-tamper-"))
        self.n = 0

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _copy(self):
        src = attempt_dir(RESULTS[("reentrancy", "faulty")])
        self.n += 1
        dst = self.tmp / str(self.n) / src.name
        shutil.copytree(src, dst)
        self.assertEqual(validate(dst), [])
        return dst

    @staticmethod
    def _flip(path):
        data = bytearray(path.read_bytes())
        data[len(data) // 2] ^= 0x01
        path.write_bytes(bytes(data))

    def test_one_byte_change_fails(self):
        for rel in ["route_b/run-1/traces/step-1.json", "route_b/run-2/observations.json",
                    "route_b/run-1/receipts.json", "route_a/forge-trace.txt", "build/target.json",
                    "inputs/trusted/verification/properties/vault_honest_solvency.py",
                    "inputs/proposal/ReentrancyAttacker.sol", "replay_comparison.json"]:
            with self.subTest(rel=rel):
                d = self._copy()
                self._flip(d / rel)
                errors = validate(d)
                self.assertTrue(any(rel in e for e in errors), errors)

    def test_manifest_byte_change_fails(self):
        d = self._copy()
        self._flip(d / "manifest.json")
        self.assertNotEqual(validate(d), [])

    def test_deleted_artifact_fails(self):
        for rel in ("route_b/run-2/traces/step-0.json", "route_b/run-1/attribution.json",
                    "inputs/trusted/verification/chain.py", "route_a/forge-test.json"):
            with self.subTest(rel=rel):
                d = self._copy()
                (d / rel).unlink()
                self.assertIn(f"missing artifact {rel}", validate(d))

    def test_deleted_manifest_fails(self):
        d = self._copy()
        (d / "manifest.json").unlink()
        self.assertEqual(validate(d), ["manifest.json missing"])

    def test_extra_file_fails(self):
        d = self._copy()
        (d / "route_b" / "run-1" / "fake-success.log").write_text("violation confirmed\n")
        self.assertIn("unlisted file route_b/run-1/fake-success.log", validate(d))


@gate
class RouteAAlone(unittest.TestCase):
    def test_route_a_violation_never_confirms_alone(self):
        from verification.attempt import run_attempt
        tmp = Path(tempfile.mkdtemp(prefix="amasca-ra-"))
        try:
            r = run_attempt(RECIPES / "reentrancy-faulty.json", PROPOSAL["reentrancy"], "route-a-only",
                            artifacts_root=tmp, replays=0)
            m = manifest(r)
            self.assertTrue(m["routes"]["A"]["completed"])
            self.assertTrue(m["routes"]["A"]["violated"])         # the simulation saw it ...
            self.assertEqual(m["routes"]["B"], [])
            self.assertEqual((r["verdict"], r["reason_code"]),     # ... but it does not confirm
                             ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


@gate
class CheatcodePolicy(unittest.TestCase):
    def _run(self, proposal):
        from verification.attempt import run_attempt
        tmp = Path(tempfile.mkdtemp(prefix="amasca-cheat-"))
        try:
            r = run_attempt(RECIPES / "reentrancy-faulty.json", DATA / proposal, "cheat", artifacts_root=tmp)
            return r, manifest(r)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_literal_cheatcode_address_rejected_from_bytecode(self):
        r, m = self._run("cheatcode-literal.json")
        self.assertEqual((r["execution_status"], r["verdict"], r["reason_code"]),
                         ("REJECTED", None, "POLICY_REJECTED"))
        self.assertIn("cheatcode address", m["decision"]["explanation"])
        self.assertIsNone(m["routes"]["A"])        # nothing ran
        self.assertEqual(m["routes"]["B"], [])
        self.assertFalse(r["evidence_manifest_ref"]["valid"])   # nothing was established

    def test_runtime_cheatcode_call_rejected_from_forge_trace(self):
        r, m = self._run("cheatcode-runtime.json")
        self.assertEqual((r["execution_status"], r["verdict"], r["reason_code"]),
                         ("REJECTED", None, "POLICY_REJECTED"))
        self.assertIn("not the harness", m["decision"]["explanation"])


if __name__ == "__main__":
    unittest.main()
