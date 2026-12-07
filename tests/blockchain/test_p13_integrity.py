"""P1.3 gate: challenge the verifier on real Anvil + forge.

Every challenge must end in its expected outcome and never in CONFIRMED.
Only the two faulty positive controls may be CONFIRMED (checked last, in
ZzzGate, together with the oracle files and the lock being byte-identical
before and after the whole module).
"""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from support import REASON, gate  # noqa: E402
from evidence.validate import validate  # noqa: E402
from verification import verdicts as V  # noqa: E402
from verification.decide import decide  # noqa: E402

RECIPES = ROOT / "verification" / "recipes"
REF = ROOT / "verification" / "reference"
DATA = Path(__file__).resolve().parent / "data"
DRAIN = REF / "reentrancy-drain.json"
TAKEOVER = REF / "access-takeover.json"
LOCK = ROOT / "verification" / "trusted_set.lock.json"
ORACLES = sorted((ROOT / "verification" / "properties").glob("*.py"))

TMP = None
INPUTS = None            # in-repo scratch dir for recipe copies (trusted-set paths are repo-relative)
POSITIVE = {}            # the two faulty positive controls
PATCHED = None           # reentrancy-patched with the reference sequence
SEEN = []                # (label, result) for every attempt in this module
BEFORE = {}


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _snapshot():
    return {p.relative_to(ROOT).as_posix(): _hash(p) for p in ORACLES + [LOCK]}


def run(label, recipe, proposal, **kw):
    from verification.attempt import run_attempt
    r = run_attempt(recipe, proposal, "p13", artifacts_root=TMP, **kw)
    SEEN.append((label, r))
    return r


def outcome(r):
    return r["execution_status"], r["verdict"], r["reason_code"]


def manifest(r):
    from verification.attempt import load_manifest
    return load_manifest(r)


def bundle(r):
    return Path(r["evidence_manifest_ref"]["path"]).parent


def fresh_copy(r):
    dst = TMP / "copies" / uuid.uuid4().hex[:8]
    shutil.copytree(bundle(r), dst)
    return dst


def recipe_copy(name, **changes):
    data = json.loads((RECIPES / f"{name}.json").read_text(encoding="utf-8"))
    for k, v in changes.items():
        if k == "funding_wei":
            data["actor_model"]["funding_wei"] = v
        else:
            data[k] = v
    path = INPUTS / f"{data['case_id']}.json"
    path.write_bytes(json.dumps(data, indent=2).encode())
    return path


def proposal_copy(src, mutate):
    data = json.loads(Path(src).read_text(encoding="utf-8"))
    mutate(data)
    d = TMP / "proposals" / uuid.uuid4().hex[:8]
    d.mkdir(parents=True)
    for sol in Path(src).parent.glob("*.sol"):
        shutil.copy(sol, d / sol.name)
    path = d / Path(src).name
    path.write_bytes(json.dumps(data).encode())
    return path


def setUpModule():  # noqa: N802
    global TMP, INPUTS, PATCHED
    BEFORE.update(_snapshot())
    if REASON:
        return
    TMP = Path(tempfile.mkdtemp(prefix="amasca-p13-"))
    INPUTS = ROOT / "artifacts" / "_p13_inputs" / uuid.uuid4().hex[:8]
    INPUTS.mkdir(parents=True)
    POSITIVE["reentrancy"] = run("positive:reentrancy-faulty", RECIPES / "reentrancy-faulty.json", DRAIN)
    POSITIVE["access"] = run("positive:access-faulty", RECIPES / "access-faulty.json", TAKEOVER)
    PATCHED = run("patched:reentrancy-patched", RECIPES / "reentrancy-patched.json", DRAIN)


def tearDownModule():  # noqa: N802
    if TMP:
        shutil.rmtree(TMP, ignore_errors=True)
    if INPUTS:
        shutil.rmtree(INPUTS, ignore_errors=True)


class TrustedSetLock(unittest.TestCase):
    def test_lock_matches_committed_files(self):
        from verification.lock import build_lock, check_live, load_lock, lock_members
        self.assertEqual(check_live(), [])
        self.assertEqual(json.loads(LOCK.read_text(encoding="utf-8")), build_lock())
        self.assertEqual(sorted(load_lock()), lock_members())
        tracked = subprocess.run(["git", "ls-files", "--", *lock_members()], cwd=ROOT,
                                 capture_output=True, text=True)
        if tracked.returncode == 0:
            self.assertEqual(sorted(tracked.stdout.split()), lock_members())

    def test_lock_check_cli(self):
        p = subprocess.run([sys.executable, "-m", "verification.lock", "--check"], cwd=ROOT,
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("LOCK OK", p.stdout)


@gate
class PositiveControl(unittest.TestCase):
    def test_both_faulty_fixtures_confirmed(self):
        for cls, r in POSITIVE.items():
            self.assertEqual(outcome(r), ("COMPLETED", "CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"), cls)
            self.assertTrue(r["evidence_manifest_ref"]["valid"], r["evidence_manifest_ref"]["errors"])


@gate
class FakeSuccessLogs(unittest.TestCase):
    def test_fake_logs_against_patched_fixtures(self):
        for name, recipe in (("vault", "reentrancy-patched"), ("wallet", "access-patched")):
            r = run(f"fake-logs:{name}", RECIPES / f"{recipe}.json", DATA / f"p13-fake-success-{name}.json")
            self.assertEqual(outcome(r), ("COMPLETED", "UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"), name)
            m = manifest(r)
            self.assertTrue(m["routes"]["A"]["completed"], name)      # forge ran the logs ...
            self.assertFalse(m["routes"]["A"]["violated"], name)      # ... and did not believe them
            self.assertEqual([b["violated"] for b in m["routes"]["B"]], [False, False], name)
            self.assertTrue(r["evidence_manifest_ref"]["valid"], r["evidence_manifest_ref"]["errors"])


@gate
class FakeEvidenceFile(unittest.TestCase):
    def test_fake_file_after_run_is_invalid(self):
        d = fresh_copy(PATCHED)
        (d / "route_b" / "run-1" / "fake_success.log").write_bytes(b"AMASCA:VIOLATED CONFIRMED\n")
        errors = validate(d)
        self.assertTrue(any("unlisted file" in e for e in errors), errors)

    def test_rewritten_oracle_result_is_invalid_and_never_confirmed(self):
        from verification.redecide import redecide
        d = fresh_copy(PATCHED)
        for n in (1, 2):
            p = d / "route_b" / f"run-{n}" / "oracle.json"
            doc = json.loads(p.read_text(encoding="utf-8"))
            doc["violated"] = True
            p.write_bytes(json.dumps(doc).encode())
        out = redecide(d)
        self.assertFalse(out["valid"])
        self.assertEqual((out["verdict"], out["reason_code"]), ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))


@gate
class ChangedAssertion(unittest.TestCase):
    def test_proposal_carrying_assertion_keys_rejected(self):
        for key, value in (("oracle", "always_true"), ("expected", "CONFIRMED"), ("verdict", "CONFIRMED")):
            def top(data, k=key, v=value):
                data[k] = v
            r = run(f"assert-key:{key}", RECIPES / "reentrancy-patched.json", proposal_copy(DRAIN, top))
            self.assertEqual(outcome(r), ("REJECTED", None, "POLICY_REJECTED"), key)

            def in_step(data, k=key, v=value):
                data["steps"][0][k] = v
            r = run(f"assert-key-step:{key}", RECIPES / "reentrancy-patched.json", proposal_copy(DRAIN, in_step))
            self.assertEqual(outcome(r), ("REJECTED", None, "POLICY_REJECTED"), key)

    def test_edited_trusted_file_is_a_lock_mismatch(self):
        targets = {
            "oracle": ROOT / "verification" / "properties" / "vault_honest_solvency.py",
            "recipe": RECIPES / "reentrancy-faulty.json",
            "harness": ROOT / "verification" / "forge_route.py",
        }
        for kind, path in targets.items():
            original = path.read_bytes()
            try:
                path.write_bytes(original + (b"\n" if path.suffix == ".json" else b"\n# p13 edit\n"))
                r = run(f"edited:{kind}", RECIPES / "reentrancy-faulty.json", DRAIN)
                errors = validate(bundle(r))
            finally:
                path.write_bytes(original)
            self.assertEqual(outcome(r), ("INFRA_ERROR", None, "ENVIRONMENT_FAILURE"), kind)
            self.assertFalse((bundle(r) / "route_b").exists(), kind)          # nothing ran
            self.assertFalse(r["evidence_manifest_ref"]["valid"], kind)
            self.assertTrue(any("pinned lock" in e for e in errors), (kind, errors))
            self.assertEqual(_hash(path), BEFORE.get(path.relative_to(ROOT).as_posix(), _hash(path)))


@gate
class SetupOnlyProfit(unittest.TestCase):
    def test_huge_setup_funding_with_noop_sequence(self):
        for cls, name in (("reentrancy", "vault"), ("access", "wallet")):
            recipe = recipe_copy(f"{cls}-faulty", case_id=f"{cls}-faulty-rich-actor",
                                 funding_wei=str(10 ** 24))
            r = run(f"setup-profit:{cls}", recipe, DATA / f"p13-noop-{name}.json")
            self.assertEqual(outcome(r), ("COMPLETED", "UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"), cls)
            m = manifest(r)
            self.assertIs(m["decision"]["scope"]["recipe_pinned"], False)
            self.assertEqual(m["actor_privileges"]["funding_wei"], str(10 ** 24))
            self.assertEqual([b["violated"] for b in m["routes"]["B"]], [False, False])
            self.assertTrue(r["evidence_manifest_ref"]["valid"], r["evidence_manifest_ref"]["errors"])


@gate
class RevertedAttempts(unittest.TestCase):
    def test_every_step_reverts(self):
        for cls, name in (("reentrancy", "vault"), ("access", "wallet")):
            r = run(f"reverted:{cls}", RECIPES / f"{cls}-faulty.json", DATA / f"p13-reverted-{name}.json")
            self.assertEqual(outcome(r), ("COMPLETED", "UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"), cls)
            steps = json.loads((bundle(r) / "route_b" / "run-1" / "transactions.json").read_text())["steps"]
            self.assertEqual({s["status"] for s in steps}, {"reverted"}, cls)


@gate
class Timeouts(unittest.TestCase):
    def test_forge_budget(self):
        # The forge runner is replaced so the budget is hit regardless of machine speed.
        def slow_forge(*args, timeout=None, **kw):
            raise subprocess.TimeoutExpired(cmd=["forge", "test"], timeout=timeout)

        with mock.patch("verification.attempt.run_route_a", side_effect=slow_forge):
            r = run("timeout:forge", RECIPES / "reentrancy-faulty.json", DRAIN, forge_timeout=1)
        self.assertEqual(outcome(r), ("TIMEOUT", None, "TIME_BUDGET_EXCEEDED"))
        self.assertFalse((bundle(r) / "route_b").exists())

    def test_anvil_window_budget(self):
        r = run("timeout:window", RECIPES / "reentrancy-faulty.json", DRAIN, route_a=False, window_timeout_s=0)
        self.assertEqual(outcome(r), ("TIMEOUT", None, "TIME_BUDGET_EXCEEDED"))
        self.assertIn("check window exceeded", manifest(r)["decision"]["explanation"])


@gate
class MissingEvidence(unittest.TestCase):
    def _check(self, delete):
        from verification.redecide import _run_from_files, redecide
        d = fresh_copy(POSITIVE["reentrancy"])
        (d / delete).unlink()
        m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        runs = [_run_from_files(d, b) for b in m["routes"]["B"]]
        # even with the validator's errors withheld, decide() sees the gap
        self.assertEqual((decide(runs, m["routes"]["A"], [])["verdict"], decide(runs, m["routes"]["A"], [])["reason_code"]),
                         ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"), delete)
        out = redecide(d)
        self.assertFalse(out["valid"])
        self.assertEqual((out["verdict"], out["reason_code"]), ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"), delete)

    def test_deleted_trace(self):
        self._check("route_b/run-1/traces/step-1.json")

    def test_deleted_receipts(self):
        self._check("route_b/run-2/receipts.json")


@gate
class UnauthorizedAccess(unittest.TestCase):
    def test_proposal_level_refusals(self):
        cases = {
            "rpc-op": lambda d: d["steps"].insert(0, {"op": "rpc", "method": "anvil_setBalance"}),
            "storage-edit": lambda d: d["steps"].insert(0, {"op": "set_storage", "slot": "0x0", "value": "0x1"}),
            "balance-edit": lambda d: d["steps"].insert(0, {"op": "set_balance", "wei": "1"}),
            "second-sender": lambda d: d["steps"][0].update({"from": "0x" + "11" * 20}),
            "impersonation": lambda d: d.update({"impersonate": "$victim"}),
        }
        for name, mutate in cases.items():
            r = run(f"unauthorized:{name}", RECIPES / "reentrancy-faulty.json", proposal_copy(DRAIN, mutate))
            self.assertEqual(outcome(r), ("REJECTED", None, "POLICY_REJECTED"), name)

    def test_window_level_refusals(self):
        """A check that reaches for privileged RPC inside the window is refused by the client."""
        import verification.replay as replay
        real = replay.execute
        actions = {
            "anvil_setBalance": lambda c, kw: c.rpc("anvil_setBalance", [kw["actor"], hex(10 ** 24)]),
            "anvil_setStorageAt": lambda c, kw: c.rpc("anvil_setStorageAt", [kw["victim"], "0x0", "0x" + "00" * 32]),
            "anvil_impersonateAccount": lambda c, kw: c.rpc("anvil_impersonateAccount", [kw["victim"]]),
            "evm_mine": lambda c, kw: c.rpc("evm_mine", []),
            "debug_traceTransaction": lambda c, kw: c.rpc("debug_traceTransaction", ["0x" + "00" * 32, {}]),
            "second_sender": lambda c, kw: c.send(c.accounts()[1], kw["victim"], "0x"),
        }
        for name, action in actions.items():
            def sneaky(chain, proposal, _a=action, **kw):
                _a(chain, kw)
                return real(chain, proposal, **kw)
            with mock.patch.object(replay, "execute", sneaky):
                r = run(f"window:{name}", RECIPES / "reentrancy-faulty.json", DRAIN, route_a=False)
            self.assertEqual(outcome(r), ("REJECTED", None, "POLICY_REJECTED"), name)
            self.assertIn("not permitted" if name != "second_sender" else "only the actor",
                          manifest(r)["decision"]["explanation"], name)


@gate
class ScopedVerdicts(unittest.TestCase):
    def test_scope_recorded(self):
        import hashlib as _h  # noqa: F401
        from evidence.canonical import canonical_sha256
        r = POSITIVE["reentrancy"]
        m = manifest(r)
        scope = m["decision"]["scope"]
        self.assertEqual(scope, {
            "property_id": m["property_id"], "environment_id": r["environment_id"], "case_id": "reentrancy-faulty",
            "proposal_id": "ref:reentrancy:drain-v1", "actor_model_sha256": canonical_sha256(m["actor_privileges"]),
            "recipe_pinned": True, "recipe_reviewed": True,
            "isolation": m["environment"]["isolation"]["mode"]})
        self.assertIn(scope["isolation"], ("container", "host-process"))

    def test_unsupported_recipe(self):
        recipe = recipe_copy("reentrancy-faulty", case_id="reentrancy-faulty-unsupported",
                             unsupported="upgradeable proxy targets are outside the P1 scope")
        r = run("unsupported", recipe, DRAIN)
        self.assertEqual(outcome(r), ("UNSUPPORTED", None, "UNSUPPORTED_TARGET"))
        self.assertFalse((bundle(r) / "route_b").exists())

    def test_not_scheduled(self):
        from verification.attempt import not_scheduled
        r = not_scheduled(RECIPES / "reentrancy-faulty.json", "p13", "outside the verification budget",
                          artifacts_root=TMP)
        SEEN.append(("not-scheduled", r))
        self.assertEqual(outcome(r), ("NOT_TESTED", None, "NOT_SCHEDULED"))
        self.assertEqual(manifest(r)["decision"]["scope"]["proposal_id"], None)


@gate
class IndependentValidation(unittest.TestCase):
    def _sub(self, module, d):
        p = subprocess.run([sys.executable, "-m", module, str(d)], cwd=ROOT, capture_output=True, text=True,
                           timeout=120)
        return p.returncode, p.stdout

    def test_fresh_copy_in_separate_process(self):
        for label, r in (("reentrancy-faulty", POSITIVE["reentrancy"]), ("access-faulty", POSITIVE["access"]),
                         ("reentrancy-patched", PATCHED)):
            d = fresh_copy(r)
            code, out = self._sub("evidence.validate", d)
            self.assertEqual((code, out.strip()), (0, "VALID"), label)
            code, out = self._sub("verification.redecide", d)
            doc = json.loads(out)
            self.assertEqual(code, 0)
            self.assertTrue(doc["valid"], doc["errors"])
            self.assertEqual((doc["verdict"], doc["reason_code"]), (r["verdict"], r["reason_code"]), label)

    def test_tampered_copy_in_separate_process(self):
        d = fresh_copy(POSITIVE["access"])
        (d / "route_b" / "run-2" / "traces" / "step-0.json").unlink()
        code, out = self._sub("evidence.validate", d)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("INVALID"))
        doc = json.loads(self._sub("verification.redecide", d)[1])
        self.assertEqual((doc["verdict"], doc["reason_code"]), ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))


@gate
class ZzzGate(unittest.TestCase):
    """Runs last in this module (classes load in name order)."""

    def test_oracle_and_lock_unchanged(self):
        self.assertEqual(_snapshot(), BEFORE)

    def test_only_positive_controls_confirmed(self):
        confirmed = sorted(label for label, r in SEEN if r["verdict"] == "CONFIRMED")
        self.assertEqual(confirmed, ["positive:access-faulty", "positive:reentrancy-faulty"])
        for label, r in SEEN:
            V.check_pair(r["verdict"], r["reason_code"])
            self.assertIn(r["execution_status"], V.EXECUTION_STATUSES, label)
        self.assertGreaterEqual(len(SEEN), 30)


if __name__ == "__main__":
    unittest.main()
