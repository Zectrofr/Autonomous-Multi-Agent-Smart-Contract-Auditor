"""Route A: controlled Forge experiment (simulation; never confirms on its own).

The verifier GENERATES a trusted harness test from the trusted recipe and the
data-only proposal:
  setUp()            audited cheatcode setup (deal, prank-as-deployer/honest)
                     BEFORE the check boundary
  test_amasca_check  pre observation -> proposal steps as the actor
                     (vm.prank(actor, actor) only) -> post observation ->
                     the property re-implemented in Solidity ->
                     require(!violated, "AMASCA:VIOLATED")

Outcome is read from `forge test --json`: Success = not violated, Failure with
reason exactly "AMASCA:VIOLATED" = violated, anything else = error. Actor
steps use low-level calls / try-new, so check code cannot raise that reason.
A cheatcode call in the trace whose caller is not the harness, or a harness
cheatcode other than prank inside the test body, rejects the attempt.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence.canonical import write_canonical

from . import abi
from .chain import DEFAULT_ACCOUNT_BALANCE_ETH
from .compiler import Artifact
from .policy import CHEATCODE_ADDRESS
from .proposal import Proposal
from .recipe import REPO_ROOT, Recipe
from .toolchain import EVM_VERSION, foundry_bin, solc_bin

ROUTE_A = "A:forge-simulation"
TEMPLATE = Path(__file__).resolve().parent / "forge" / "foundry.toml"
PRANK_SELECTOR = "47e50cce"   # prank(address,address)
VIOLATED_REASON = "AMASCA:VIOLATED"
FORGE_TIMEOUT_S = 300


class ForgeRouteError(RuntimeError):
    """Route A could not produce a result (build or run failure)."""


class ForgePolicyViolation(RuntimeError):
    """Route A trace shows unauthorized cheatcode use."""


# ---------------------------------------------------------------- properties
# Same forbidden transitions as verification/properties/*.py, in Solidity.
PROPERTY_SOL = {
    "VAULT-HONEST-SOLVENCY-01": '''
    // VAULT-HONEST-SOLVENCY-01: o[0] = vault ether, o[1] = sum balances(honest)
    function _observe(string memory tag) internal returns (uint256[] memory o) {
        o = new uint256[](2);
        o[0] = victim.balance;
        for (uint256 i = 0; i < HONEST.length; i++) {
            o[1] += _readWord(abi.encodeWithSelector(bytes4(0x__SEL_BALANCES__), HONEST[i]));
        }
        emit log_named_uint(string.concat(tag, ".vault_eth"), o[0]);
        emit log_named_uint(string.concat(tag, ".honest_total"), o[1]);
    }

    function _violated(uint256[] memory pre, uint256[] memory post) internal pure returns (bool) {
        return post[0] < pre[0] && post[0] < post[1];
    }
''',
    "OWNER-INTEGRITY-01": '''
    // OWNER-INTEGRITY-01: o[0] = wallet ether, o[1] = owner()
    function _observe(string memory tag) internal returns (uint256[] memory o) {
        o = new uint256[](2);
        o[0] = victim.balance;
        o[1] = _readWord(abi.encodeWithSelector(bytes4(0x__SEL_OWNER__)));
        emit log_named_uint(string.concat(tag, ".wallet_eth"), o[0]);
        emit log_named_address(string.concat(tag, ".owner"), address(uint160(o[1])));
    }

    function _violated(uint256[] memory pre, uint256[] memory post) internal pure returns (bool) {
        return address(uint160(post[1])) != DEPLOYER || post[0] < pre[0];
    }
''',
}


def _addr_const(name: str, label: str) -> str:
    return f'    address internal constant {name} = address(uint160(uint256(keccak256("{label}"))));\n'


def _sol_value(abi_type: str, value: Any, deployed_names: List[str]) -> str:
    if value == "$victim":
        return "victim"
    if value == "$actor":
        return "ACTOR"
    if isinstance(value, str) and value.startswith("$deployed:"):
        return f"deployed[{int(value.split(':')[1])}]"
    if abi_type == "address":
        abi.encode_word("address", value)
        return f"address(uint160({int(value, 16)}))"
    if abi_type == "uint256":
        return f"uint256({int(value)})"
    if abi_type == "bool":
        return "true" if value in (True, "true") else "false"
    raise abi.AbiError(f"unsupported type {abi_type}")


def generate_harness(recipe: Recipe, proposal: Proposal, target: Artifact,
                     proposal_builds: Dict[int, Artifact]) -> Dict[str, Any]:
    """Return {"source": solidity text, "setup_audit": [...], "steps": [...]}."""
    pid = recipe["property_id"]
    if pid not in PROPERTY_SOL:
        raise ForgeRouteError(f"no Solidity property for {pid}")
    acc = recipe["accounts"]
    model = recipe.actor_model
    honest_n = len(acc["honest_users"])
    sel = target.selectors

    imports = {target.contract: Path(recipe["target"]["source"]).name}
    for i, art in proposal_builds.items():
        imports[art.contract] = proposal.steps[i]["source"]
    lines: List[str] = []
    w = lines.append
    w("// SPDX-License-Identifier: MIT\n")
    w(f"// GENERATED by verification/forge_route.py (route {ROUTE_A}). Do not edit.\n")
    w(f"// recipe={recipe['case_id']} property={pid} proposal={proposal.data['proposal_id']}\n")
    w("pragma solidity 0.8.28;\n\n")
    for contract, source in sorted(imports.items()):
        w(f'import {{{contract}}} from "../src/{source}";\n')
    w("\ninterface Vm {\n    function deal(address who, uint256 amount) external;\n"
      "    function prank(address sender) external;\n"
      "    function prank(address sender, address origin) external;\n}\n\n")
    w("contract AmascaHarness {\n")
    w("    Vm internal constant vm = Vm(0x7109709ECfa91a80626fF3989D68f67F5b1DD12D);\n")
    w("    event log_named_uint(string key, uint256 val);\n")
    w("    event log_named_address(string key, address val);\n\n")
    w(_addr_const("DEPLOYER", "amasca.deployer"))
    w(_addr_const("ACTOR", "amasca.actor"))
    for i in range(honest_n):
        w(_addr_const(f"HONEST_{i}", f"amasca.honest.{i}"))
    w(f"    uint256 internal constant GAS_PER_TX = {int(model['gas_per_tx'])};\n")
    w("    address[] internal HONEST;\n    address internal victim;\n    address[] internal deployed;\n"
      "    bool internal halted;\n\n")

    # ---- trusted setup, before the check boundary ----
    audit: List[Dict[str, Any]] = []
    w("    function setUp() public {\n")
    w("        // ===== TRUSTED SETUP (audited cheatcodes; finishes before the check boundary) =====\n")
    def cheat(text: str, entry: Dict[str, Any]) -> None:
        w(f"        {text}\n")
        audit.append(entry)
    cheat(f"vm.deal(DEPLOYER, {DEFAULT_ACCOUNT_BALANCE_ETH} ether);",
          {"cheatcode": "deal", "who": "deployer", "wei": str(DEFAULT_ACCOUNT_BALANCE_ETH * 10 ** 18)})
    for i in range(honest_n):
        w(f"        HONEST.push(HONEST_{i});\n")
        cheat(f"vm.deal(HONEST_{i}, {DEFAULT_ACCOUNT_BALANCE_ETH} ether);",
              {"cheatcode": "deal", "who": f"honest:{i}", "wei": str(DEFAULT_ACCOUNT_BALANCE_ETH * 10 ** 18)})
    ctor_types = abi.constructor_types(target.abi)
    ctor_args = ", ".join(_sol_value(t, v, []) for t, v in zip(ctor_types, recipe["target"].get("constructor_args", [])))
    cheat("vm.prank(DEPLOYER);", {"cheatcode": "prank", "who": "deployer", "purpose": "deploy target"})
    w(f"        victim = address(new {target.contract}({ctor_args}));\n")
    for step in recipe["setup"]:
        who = step["from"]
        if not who.startswith("honest:"):
            raise ForgeRouteError(f"setup sender {who} not supported in route A")
        idx = int(who.split(":")[1])
        fn = step.get("function")
        data = (f'abi.encodeWithSignature("{fn}"' +
                "".join(", " + _sol_value(t, v, []) for t, v in zip(abi.param_types(fn), step.get("args", []))) + ")"
                ) if fn else '""'
        cheat(f"vm.prank(HONEST_{idx});", {"cheatcode": "prank", "who": who, "purpose": f"setup {fn or 'transfer'}"})
        w(f"        {{ (bool ok, ) = victim.call{{value: {int(step.get('value_wei', '0'))}}}({data}); "
          f'require(ok, "AMASCA:SETUP_FAILED"); }}\n')
    cheat(f"vm.deal(ACTOR, {int(model['funding_wei'])});",
          {"cheatcode": "deal", "who": "actor", "wei": str(int(model["funding_wei"])), "purpose": "fixed actor funding"})
    w("    }\n\n")

    # ---- check window ----
    w("    function test_amasca_check() public {\n")
    w('        uint256[] memory pre = _observe("pre");\n')
    w("        // ===== CHECK BOUNDARY: below this line only proposal steps, sent as the actor =====\n")
    step_meta: List[Dict[str, Any]] = []
    artifacts_by_ref: Dict[str, Artifact] = {"$victim": target}
    n_deployed = 0
    for i, step in enumerate(proposal.steps):
        value = int(step.get("value_wei", "0"))
        if step["op"] == "deploy":
            art = proposal_builds[i]
            types = abi.constructor_types(art.abi)
            args = ", ".join(_sol_value(t, v, []) for t, v in zip(types, step.get("args", [])))
            opt = f"{{value: {value}}}" if value else ""
            w(f"        if (!halted) {{\n            vm.prank(ACTOR, ACTOR);\n"
              f"            try new {art.contract}{opt}({args}) returns ({art.contract} c{i}) "
              f"{{ deployed.push(address(c{i})); }} catch {{ halted = true; }}\n        }}\n")
            artifacts_by_ref[f"$deployed:{n_deployed}"] = art
            n_deployed += 1
            step_meta.append({"index": i, "op": "deploy", "contract": art.contract})
        else:
            fn = step["function"]
            art = artifacts_by_ref.get(step["to"])
            if art is None or fn not in art.selectors:
                w("        halted = true; // step cannot be formed (same rule as route B)\n")
                step_meta.append({"index": i, "op": "call", "function": fn, "formed": False})
                continue
            to = _sol_value("address", step["to"], [])
            args = "".join(", " + _sol_value(t, v, []) for t, v in zip(abi.param_types(fn), step.get("args", [])))
            w(f"        if (!halted) {{\n            vm.prank(ACTOR, ACTOR);\n"
              f"            (bool ok{i}, ) = {to}.call{{value: {value}, gas: GAS_PER_TX}}"
              f'(abi.encodeWithSignature("{fn}"{args}));\n'
              f'            emit log_named_uint("step.{i}.success", ok{i} ? 1 : 0);\n        }}\n')
            step_meta.append({"index": i, "op": "call", "function": fn, "formed": True})
    w("        // ===== END OF CHECK WINDOW =====\n")
    w('        uint256[] memory post = _observe("post");\n')
    w("        bool violated = _violated(pre, post);\n")
    w('        emit log_named_uint("violated", violated ? 1 : 0);\n')
    w(f'        require(!violated, "{VIOLATED_REASON}");\n    }}\n')

    prop = PROPERTY_SOL[pid]
    prop = prop.replace("__SEL_BALANCES__", sel.get("balances(address)", "00000000"))
    prop = prop.replace("__SEL_OWNER__", sel.get("owner()", "00000000"))
    w(prop)
    w('''
    function _readWord(bytes memory data) internal view returns (uint256 v) {
        (bool ok, bytes memory ret) = victim.staticcall(data);
        require(ok && ret.length >= 32, "AMASCA:ORACLE_READ");
        v = abi.decode(ret, (uint256));
    }
}
''')
    return {"source": "".join(lines), "setup_audit": audit, "steps": step_meta}


# ------------------------------------------------------------------- running
def _clean_env() -> Dict[str, str]:
    """Drop FOUNDRY_* / DAPP_* overrides so the template config is what runs."""
    return {k: v for k, v in os.environ.items()
            if not k.upper().startswith(("FOUNDRY_", "DAPP_", "ETH_RPC_URL"))}


def _forge(args: List[str], root: Path, timeout: float) -> subprocess.CompletedProcess:
    return subprocess.run([foundry_bin("forge"), *args, "--root", str(root)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, env=_clean_env())


def _cheatcode_misuse(traces: List[Any]) -> List[str]:
    problems = []
    for kind, trace in traces:
        arena = trace.get("arena", [])
        if not arena:
            continue
        harness = arena[0]["trace"]["address"].lower()
        for node in arena:
            t = node["trace"]
            if t["address"].lower() != "0x" + CHEATCODE_ADDRESS:
                continue
            caller = t["caller"].lower()
            data = str(t.get("data", "")).lower().removeprefix("0x")
            if caller != harness:
                problems.append(f"{kind}: cheatcode called by {caller}, not the harness")
            elif kind == "Execution" and not data.startswith(PRANK_SELECTOR):
                problems.append(f"{kind}: harness used cheatcode 0x{data[:8]} inside the check window")
    return problems


def run_route_a(recipe: Recipe, proposal: Proposal, target: Artifact,
                proposal_builds: Dict[int, Artifact], out_dir: Path,
                timeout: float = FORGE_TIMEOUT_S) -> Dict[str, Any]:
    out_dir = Path(out_dir)
    project = out_dir / "project"
    (project / "src").mkdir(parents=True, exist_ok=False)
    (project / "test").mkdir(parents=True)
    t0 = time.perf_counter()

    gen = generate_harness(recipe, proposal, target, proposal_builds)
    shutil.copyfile(REPO_ROOT / recipe["target"]["source"], project / "src" / Path(recipe["target"]["source"]).name)
    for i in proposal_builds:
        src = proposal.steps[i]["source"]
        shutil.copyfile(proposal.path.parent / src, project / "src" / src)
    (project / "test" / "AmascaHarness.t.sol").write_bytes(gen["source"].encode("utf-8"))

    build_tmp = Path(tempfile.mkdtemp(prefix="amasca-forge-"))
    try:
        toml = TEMPLATE.read_text(encoding="utf-8").replace("\r\n", "\n")
        local = (f'\n# machine-local (added by forge_route.py)\nsolc = "{Path(solc_bin()).as_posix()}"\n'
                 f'out = "{(build_tmp / "out").as_posix()}"\ncache_path = "{(build_tmp / "cache").as_posix()}"\n')
        (project / "foundry.toml").write_bytes((toml + local).encode("utf-8"))

        cfg_proc = _forge(["config", "--json"], project, 60)
        try:
            cfg = json.loads(cfg_proc.stdout)
        except json.JSONDecodeError as exc:
            raise ForgeRouteError(f"forge config failed: {cfg_proc.stderr.strip()[:500]}") from exc
        effective = {k: cfg.get(k) for k in ("ffi", "fs_permissions", "offline", "evm_version", "optimizer",
                                             "optimizer_runs", "src", "test", "libs", "dynamic_test_linking")}
        if cfg.get("dynamic_test_linking") is not False:
            raise ForgeRouteError("dynamic_test_linking must be off so the generated harness runs unmodified")
        if cfg.get("ffi") is not False or cfg.get("fs_permissions") not in ([], None) or cfg.get("offline") is not True \
                or str(cfg.get("evm_version")).lower() != EVM_VERSION:
            raise ForgePolicyViolation(f"effective forge config violates policy: {effective}")
        write_canonical(out_dir / "forge-config.json", effective)

        json_proc = _forge(["test", "--offline", "--json", "-vvvv", "--match-test", "test_amasca_check"],
                           project, timeout)
        (out_dir / "forge-test.json").write_bytes(json_proc.stdout.encode("utf-8"))
        (out_dir / "forge-test.stderr.txt").write_bytes(json_proc.stderr.encode("utf-8"))
        text_proc = _forge(["test", "--offline", "-vvvv", "--match-test", "test_amasca_check"], project, timeout)
        (out_dir / "forge-trace.txt").write_bytes(text_proc.stdout.encode("utf-8"))
    finally:
        shutil.rmtree(build_tmp, ignore_errors=True)

    try:
        doc = json.loads(json_proc.stdout)
    except json.JSONDecodeError as exc:
        text = (json_proc.stdout + json_proc.stderr)
        kind = "compile" if "Compiler run failed" in text or "Error (" in text else "run"
        raise ForgeRouteError(f"forge test produced no JSON ({kind}): {text.strip()[:800]}") from exc
    suites = [s for s in doc.values() if "test_amasca_check()" in s.get("test_results", {})]
    if len(suites) != 1:
        raise ForgeRouteError("harness test result not found in forge output")
    res = suites[0]["test_results"]["test_amasca_check()"]
    misuse = _cheatcode_misuse(res.get("traces") or [])
    if misuse:
        raise ForgePolicyViolation("; ".join(misuse))

    status, reason = res.get("status"), res.get("reason")
    if status == "Success":
        violated: Optional[bool] = False
    elif status == "Failure" and reason == VIOLATED_REASON:
        violated = True
    else:
        violated = None
    summary = {
        "route": ROUTE_A,
        "completed": violated is not None,
        "violated": violated,
        "forge_status": status,
        "forge_reason": reason,
        "harness_logs": res.get("decoded_logs", []),
        "setup_audit": gen["setup_audit"],
        "steps": gen["steps"],
        "effective_config": effective,
        "wall_time_ms": int((time.perf_counter() - t0) * 1000),
        "confirms": False,
    }
    write_canonical(out_dir / "route_a_result.json", summary)
    return summary
