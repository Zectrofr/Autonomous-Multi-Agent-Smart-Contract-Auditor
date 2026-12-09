"""P4 case scaling: container isolation, per-case solc, review gate, accepted cases end to end.

Container tests need the Docker engine and the pinned images. Without them they
skip, unless AMASCA_REQUIRE_CONTAINER=1 (then they fail with the reason).
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from support import ROOT, gate

from verification import sandbox
from verification.attempt import load_manifest, run_attempt
from verification.cases import CASES, REFERENCES, case_dirs, load_case, render
from verification.compiler import CompileError, compile_contract
from verification.legitimate import run_legitimate
from verification.lock import load_lock, reviewed_case_files
from verification.recipe import load_recipe, reviewed
from verification.toolchain import ToolchainMissing, host_reported_version, load_pins

METADATA = re.compile(r"a165627a7a72305820[0-9a-f]{64}0029$")   # 0.4.x bzzr0 metadata trailer


def measured(version):
    return sandbox.solc_reported_version(version) if sandbox.mode() == "container" else host_reported_version(version)


def host_prerelease(version):
    v = host_reported_version(version)
    return "-nightly" in v or "-develop" in v

CONTAINER_REASON = sandbox.docker_usable()
REQUIRE_CONTAINER = os.environ.get("AMASCA_REQUIRE_CONTAINER", "").strip() == "1"
# One built case per class, exercised end to end (all case recipes are UNREVIEWED until a reviewer signs
# docs/member1/case-review-sheet.md, so none may confirm yet).
E2E = {"reentrancy": "sb-reentrance", "access-control": "sb-incorrect-constructor-name1"}


def container_gate(cls):
    cls = gate(cls)
    if CONTAINER_REASON is None:
        return cls
    if not REQUIRE_CONTAINER:
        return unittest.skip(f"container mode unavailable: {CONTAINER_REASON}")(cls)

    @classmethod
    def setUpClass(klass):  # noqa: N802
        raise AssertionError(f"AMASCA_REQUIRE_CONTAINER=1 but {CONTAINER_REASON}")

    cls.setUpClass = setUpClass
    return cls


@contextmanager
def isolation(mode):
    old = os.environ.get(sandbox.MODE_ENV)
    os.environ[sandbox.MODE_ENV] = mode
    try:
        yield
    finally:
        if old is None:
            os.environ.pop(sandbox.MODE_ENV, None)
        else:
            os.environ[sandbox.MODE_ENV] = old


def _rpc(url, method, params=None):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


class Tmp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="amasca-p4-"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)


# ---------------------------------------------------------------- container mode
@container_gate
class ContainerVerifierGate(Tmp):
    def test_fixture_confirms_in_container_with_pinned_image(self):
        with isolation("container"):
            r = run_attempt(ROOT / "verification/recipes/reentrancy-faulty.json",
                            ROOT / "verification/reference/reentrancy-drain.json", "p4-container",
                            artifacts_root=self.root)
            p = run_attempt(ROOT / "verification/recipes/reentrancy-patched.json",
                            ROOT / "verification/reference/reentrancy-drain.json", "p4-container",
                            artifacts_root=self.root)
        self.assertEqual((r["verdict"], r["reason_code"]), ("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"))
        self.assertEqual((p["verdict"], p["reason_code"]), ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"))
        env = load_manifest(r)["environment"]
        self.assertEqual(env["isolation"]["mode"], "container")
        self.assertEqual(env["isolation"]["foundry_image"], sandbox.FOUNDRY_IMAGE)
        self.assertIn("@sha256:", env["isolation"]["foundry_image"])
        self.assertEqual(load_manifest(r)["decision"]["scope"]["isolation"], "container")

    def test_host_fallback_is_labelled_and_has_its_own_environment_id(self):
        with isolation("host"):
            h = run_attempt(ROOT / "verification/recipes/access-faulty.json",
                            ROOT / "verification/reference/access-takeover.json", "p4-host", artifacts_root=self.root)
        with isolation("container"):
            c = run_attempt(ROOT / "verification/recipes/access-faulty.json",
                            ROOT / "verification/reference/access-takeover.json", "p4-cont", artifacts_root=self.root)
        self.assertEqual(h["verdict"], "CONFIRMED")
        self.assertEqual(c["verdict"], "CONFIRMED")
        iso = load_manifest(h)["environment"]["isolation"]
        self.assertEqual(iso["mode"], "host-process")
        self.assertFalse(iso["isolated"])
        self.assertIn("HOST-PROCESS FALLBACK", iso["label"])
        self.assertNotEqual(h["environment_id"], c["environment_id"])

    def test_anvil_has_no_route_out_and_the_proxy_blocks_management_methods(self):
        with isolation("container"):
            node = sandbox.ContainerAnvil(["--silent"], ["eth_chainId", "eth_blockNumber"])
            with node:
                self.assertEqual(_rpc(node.url, "eth_chainId")["result"], "0x7a69")
                for method in ("anvil_impersonateAccount", "anvil_setStorageAt", "evm_snapshot", "debug_traceCall"):
                    err = _rpc(node.url, method, [])["error"]["message"]
                    self.assertIn("blocked by the sandbox proxy", err, method)
                probe = subprocess.run(
                    ["docker", "exec", node.node, "sh", "-c",
                     "timeout 5 bash -c '</dev/tcp/1.1.1.1/80' && echo OPEN || echo BLOCKED"],
                    capture_output=True, text=True, timeout=60)
                self.assertIn("BLOCKED", probe.stdout)
                insp = subprocess.run(["docker", "inspect", node.node, "--format",
                                       "{{.HostConfig.ReadonlyRootfs}} {{.HostConfig.Memory}} {{json .HostConfig.CapDrop}}"],
                                      capture_output=True, text=True, timeout=60).stdout
                self.assertTrue(insp.startswith("true "), insp)
                self.assertIn("ALL", insp)
        gone = subprocess.run(["docker", "ps", "-a", "--filter", f"name={node.node}", "--format", "{{.Names}}"],
                              capture_output=True, text=True, timeout=60).stdout.strip()
        self.assertEqual(gone, "")

    def test_untrusted_compile_has_no_network(self):
        src = self.root / "Net.sol"
        src.write_text("// SPDX-License-Identifier: MIT\npragma solidity 0.8.28;\ncontract Net { }\n", encoding="utf-8")
        with isolation("container"):
            art = compile_contract(src, "Net")
        self.assertTrue(art.bytecode.startswith("0x"))
        argv_probe = subprocess.run(
            ["docker", "run", "--rm", "--network", "none", "--entrypoint", "sh", sandbox.FOUNDRY_IMAGE, "-c",
             "timeout 5 bash -c '</dev/tcp/1.1.1.1/80' && echo OPEN || echo BLOCKED"],
            capture_output=True, text=True, timeout=120)
        self.assertIn("BLOCKED", argv_probe.stdout)


# ---------------------------------------------------------------- multi-compiler
@gate
class PerSolcCompile(Tmp):
    def test_each_case_compiles_with_its_pinned_solc(self):
        pins = load_pins()
        seen = set()
        container = sandbox.mode() == "container"
        for d in case_dirs():
            case = load_case(d)
            v = case["target"]["solc"]
            self.assertIn(v, pins, case["case_id"])
            if not container and host_prerelease(v):
                # the official Windows 0.4.15 build reports a nightly and rejects ^0.4.15: refused, not faked
                with self.assertRaises(ToolchainMissing):
                    compile_contract(d / "faulty.sol", case["target"]["contract"], v)
                continue
            art = compile_contract(d / "faulty.sol", case["target"]["contract"], v)
            # the record is the version the binary reports, never the pin
            self.assertEqual(art.solc_long_version, measured(v))
            self.assertEqual(art.build_record()["solc_version"], measured(v))
            self.assertTrue(art.solc_long_version.startswith(v + "+commit."), art.solc_long_version)
            if container:
                self.assertTrue(art.solc_long_version.startswith(pins[v]["long_version"] + "."), art.solc_long_version)
            seen.add(v)
        self.assertGreaterEqual(len(seen), 5)

    def test_measured_version_is_recorded_not_the_pin(self):
        # official Windows 0.4.24 is built from a different commit than the Linux release
        if host_reported_version("0.4.24").startswith(load_pins()["0.4.24"]["long_version"] + "."):
            self.skipTest("host 0.4.24 matches the release commit here")
        with isolation("host"):
            art = compile_contract(CASES / "sb-proxy" / "faulty.sol", "Proxy", "0.4.24")
        self.assertEqual(art.solc_long_version, host_reported_version("0.4.24"))
        self.assertNotIn(load_pins()["0.4.24"]["long_version"] + ".", art.solc_long_version)

    def test_0_5_and_0_8_and_wrong_version(self):
        s5 = self.root / "Five.sol"
        s5.write_text("pragma solidity ^0.5.0;\ncontract Five { function f() public pure returns (uint) { return 5; } }\n",
                      encoding="utf-8")
        art = compile_contract(s5, "Five", "0.5.17")
        self.assertTrue(art.solc_long_version.startswith("0.5.17+"))
        self.assertNotIn("evmVersion", art.settings)          # compiler default for non-0.8.28
        art8 = compile_contract(ROOT / "verification/fixtures/Vault.sol", "Vault")
        self.assertEqual(art8.settings["evmVersion"], "cancun")
        with self.assertRaises(CompileError):
            compile_contract(s5, "Five", "0.8.28")              # pragma mismatch is a compile failure
        old = CASES / "sb-reentrancy-simple" / "faulty.sol"
        with self.assertRaises(CompileError):
            compile_contract(old, "Reentrance", "0.8.28")

    def test_unpinned_version_is_refused(self):
        from verification.toolchain import ToolchainMissing
        with self.assertRaises(ToolchainMissing):
            compile_contract(ROOT / "verification/fixtures/Vault.sol", "Vault", "0.6.1")

    @unittest.skipIf(CONTAINER_REASON is not None, f"container mode unavailable: {CONTAINER_REASON}")
    def test_host_and_container_builds_are_identical(self):
        for case_id in ("sb-etherstore", "sb-reentrance", "sb-multiowned", "sb-proxy"):
            case = load_case(CASES / case_id)
            arts = []
            for mode in ("host", "container"):
                with isolation(mode):
                    arts.append(compile_contract(CASES / case_id / "faulty.sol", case["target"]["contract"],
                                                 case["target"]["solc"]))
            host, cont = arts
            # executable code is identical; only the metadata trailer may differ, and only when the
            # two builds report different version strings (Windows 0.4.11 ".mod", 0.4.24 commit)
            self.assertEqual(METADATA.sub("", host.bytecode), METADATA.sub("", cont.bytecode), case_id)
            self.assertEqual(METADATA.sub("", host.runtime_bytecode), METADATA.sub("", cont.runtime_bytecode), case_id)
            same_compiler = host.solc_long_version.rsplit(".Windows", 1)[0] == cont.solc_long_version.rsplit(".Linux", 1)[0]
            if same_compiler:
                self.assertEqual(host.runtime_bytecode, cont.runtime_bytecode, case_id)


# ---------------------------------------------------------------- review gate
@gate
class ReviewGate(Tmp):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # recipe copies must live inside the repository (trusted-set paths are repo-relative)
        (ROOT / "artifacts").mkdir(exist_ok=True)
        cls.copies = Path(tempfile.mkdtemp(prefix="p4-review-gate-", dir=ROOT / "artifacts"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.copies, ignore_errors=True)
        super().tearDownClass()

    def _copy(self, case_id, status, reviewer):
        data = json.loads((CASES / case_id / "recipe.faulty.json").read_text(encoding="utf-8"))
        data["review"] = {"status": status, "reviewer": reviewer, "date": None}
        path = self.copies / f"{case_id}-{status.lower()}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_unreviewed_recipe_runs_but_never_confirms(self):
        path = self._copy("sb-reentrance", "UNREVIEWED", None)
        self.assertFalse(reviewed(load_recipe(path)))
        r = run_attempt(path, REFERENCES / "sb-reentrance.json", "p4-unreviewed", artifacts_root=self.root)
        self.assertEqual(r["execution_status"], "COMPLETED")
        self.assertEqual((r["verdict"], r["reason_code"]), ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))
        m = load_manifest(r)
        self.assertTrue(all(run["violated"] for run in m["routes"]["B"]))   # it ran and saw the violation
        self.assertFalse(m["decision"]["scope"]["recipe_reviewed"])
        self.assertFalse(m["decision"]["scope"]["recipe_pinned"])
        self.assertTrue(r["evidence_manifest_ref"]["valid"])

    def test_reviewed_but_unlocked_recipe_never_confirms(self):
        path = self._copy("sb-incorrect-constructor-name1", "REVIEWED", "someone")
        self.assertTrue(reviewed(load_recipe(path)))
        r = run_attempt(path, REFERENCES / "sb-incorrect-constructor-name1.json", "p4-unlocked", artifacts_root=self.root)
        self.assertEqual((r["verdict"], r["reason_code"]), ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"))
        self.assertTrue(load_manifest(r)["decision"]["scope"]["recipe_reviewed"])
        self.assertFalse(load_manifest(r)["decision"]["scope"]["recipe_pinned"])

    def test_only_reviewed_case_files_are_locked(self):
        locked = set(load_lock())
        for d in case_dirs():
            for v in ("faulty", "patched"):
                rel = (d / f"recipe.{v}.json").relative_to(ROOT).as_posix()
                rec = load_recipe(d / f"recipe.{v}.json")
                self.assertEqual(rel in locked, reviewed(rec), rel)
        for rel in reviewed_case_files():
            self.assertIn(rel, locked)

    def test_rendered_recipes_match_case_json(self):
        for d in case_dirs():
            case = load_case(d)
            for v in ("faulty", "patched"):
                on_disk = json.loads((d / f"recipe.{v}.json").read_text(encoding="utf-8"))
                self.assertEqual(on_disk, render(case, v), f"{d.name} {v}")


# ---------------------------------------------------------------- one case per class end to end
@gate
class CaseEndToEndPendingReview(Tmp):
    def _case(self, cls):
        case_id = E2E[cls]
        d = CASES / case_id
        ref = REFERENCES / f"{case_id}.json"
        self.assertFalse(reviewed(load_recipe(d / "recipe.faulty.json")))
        for v in ("faulty", "patched"):
            legit = run_legitimate(d / f"recipe.{v}.json")
            self.assertTrue(legit["passed"], (case_id, v, legit["checks"]))
        f = run_attempt(d / "recipe.faulty.json", ref, "p4-e2e", artifacts_root=self.root)
        p = run_attempt(d / "recipe.patched.json", ref, "p4-e2e", artifacts_root=self.root)
        # faulty: both routes reproduce the violation, but an UNREVIEWED recipe cannot confirm
        self.assertEqual((f["verdict"], f["reason_code"]), ("UNCONFIRMED", "EVIDENCE_INCOMPLETE"), case_id)
        m = load_manifest(f)
        self.assertTrue(all(r["violated"] for r in m["routes"]["B"]))
        self.assertEqual(len({r["observation_digest"] for r in m["routes"]["B"]}), 1)
        self.assertTrue(m["routes"]["A"]["completed"])
        self.assertTrue(m["routes"]["A"]["violated"])
        self.assertTrue(f["evidence_manifest_ref"]["valid"])
        self.assertEqual((p["verdict"], p["reason_code"]), ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"), case_id)
        case = load_case(d)
        self.assertEqual(m["toolchain"]["solc_versions"]["target"], measured(case["target"]["solc"]))

    def test_reentrancy_case(self):
        self._case("reentrancy")

    def test_access_control_case(self):
        self._case("access-control")


class ManifestShape(unittest.TestCase):
    def test_manifest_and_funnel_reconcile(self):
        m = json.loads((CASES / "manifest.json").read_text(encoding="utf-8"))
        cases = m["cases"]
        counts = m["funnel"]["counts"]
        self.assertEqual(counts["picked"], len(cases))
        stages = m["funnel"]["stages"]
        for a, b in zip(stages, stages[1:]):
            self.assertGreaterEqual(counts[a], counts[b])
        excluded = [c for c in cases if c.get("status") == "excluded"]
        pending = [c for c in cases if c.get("status") == "pending_review"]
        self.assertEqual(len(excluded) + len(pending) + counts["accepted"], len(cases))
        for c in pending:
            self.assertEqual(c["recipe_status"], "UNREVIEWED")
            self.assertEqual(c["reference_outcome"]["faulty"]["reason_code"], "EVIDENCE_INCOMPLETE")
            self.assertTrue(all(c["reference_outcome"]["faulty"]["replays_violated"]))
            self.assertEqual(c["reference_outcome"]["patched"]["reason_code"], "NO_VIOLATION_ESTABLISHED")
            self.assertNotIn("faulty_confirmed", c["stages"])
        for c in excluded:
            self.assertTrue(c["exclusion_reason"], c["case_id"])
        for c in cases:
            for key in ("case_id", "family_id", "class", "provenance", "recipe_status", "reference_outcome"):
                self.assertIn(key, c)
            for key in ("dataset", "path", "revision", "sha256", "license"):
                self.assertIn(key, c["provenance"])
            if c.get("status") == "accepted":
                self.assertIn(c["recipe_status"], ("REVIEWED", "AUTO_VALIDATED"))
                self.assertEqual(c["reference_outcome"]["faulty"]["verdict"], "CONFIRMED")
                self.assertEqual(c["reference_outcome"]["patched"]["reason_code"], "NO_VIOLATION_ESTABLISHED")
            if c.get("recipe_status") == "UNREVIEWED" and c["reference_outcome"]:
                self.assertNotEqual(c["reference_outcome"]["faulty"]["verdict"], "CONFIRMED")


if __name__ == "__main__":
    unittest.main()
