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

from . import abi, sandbox
from .chain import DEFAULT_ACCOUNT_BALANCE_ETH, GENESIS_TIMESTAMP
from .compiler import Artifact, compile_contract
from .policy import CHEATCODE_ADDRESS
from .proposal import Proposal
from .recipe import REPO_ROOT, Recipe, step_delay_s
from .toolchain import EVM_VERSION, SOLC_VERSION, foundry_bin

ROUTE_A = "A:forge-simulation"
TEMPLATE = Path(__file__).resolve().parent / "forge" / "foundry.toml"
PRANK_SELECTOR = "47e50cce"   # prank(address,address)
LOAD_SELECTOR = "667f9d70"    # load(address,bytes32): read-only storage read by the harness oracle
WARP_SELECTOR = "e5d6bf02"    # warp(uint256): only with a recipe time policy, written by the harness
EXECUTION_CHEATCODES = (PRANK_SELECTOR, LOAD_SELECTOR)
VIOLATED_REASON = "AMASCA:VIOLATED"
FORGE_TIMEOUT_S = 300
HARNESS_TIMESTAMP = GENESIS_TIMESTAMP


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
    if value == "$victim" or value == "$target":
        return "victim"
    if value == "$actor":
        return "ACTOR"
    if value == "$deployer":
        return "DEPLOYER"
    if isinstance(value, str) and value.startswith("$honest:"):
        return f"HONEST_{int(value.split(':')[1])}"
    if isinstance(value, str) and value.startswith("$aux:"):
        return f"aux_{value[5:]}"
    if isinstance(value, str) and value.startswith("$deployed:"):
        return f"deployed[{int(value.split(':')[1])}]"
    if abi_type == "address":
        abi.encode_word("address", value)
        return f"address(uint160({int(value, 16)}))"
    if abi_type == "uint256":
        return f"uint256({int(value)})"
    if abi_type == "bool":
        return "true" if value in (True, "true") else "false"
    if abi_type == "bytes":
        return f'bytes(hex"{abi._bytes_hex(value)}")'
    raise abi.AbiError(f"unsupported type {abi_type}")


def _read_for(spec: Dict[str, Any], sel: Dict[str, str], who: Optional[str]) -> str:
    """Solidity expression reading a recorded value / role (same rules as the Python oracles)."""
    word = int(spec.get("word", 0))
    if spec["kind"] == "call":
        selector = sel[spec["signature"]]
        arg = f", {who}" if who else ""
        return f"_readWordAt(abi.encodeWithSelector(bytes4(0x{selector}){arg}), {word})"
    if spec["kind"] == "mapping":
        return (f"uint256(vm.load(victim, bytes32(uint256(keccak256(abi.encode({who}, uint256({int(spec['slot'])})))) "
                f"+ {word})))")
    if spec["kind"] == "storage":
        return (f"((uint256(vm.load(victim, bytes32(uint256({int(spec['slot'])})))) >> "
                f"{8 * int(spec.get('offset', 0))}) & uint256(type(uint160).max))")
    raise ForgeRouteError(f"unknown read kind {spec.get('kind')!r}")


def property_solidity(recipe: Recipe, target: Artifact) -> str:
    pid = recipe["property_id"]
    sel = target.selectors
    params = recipe.data.get("property_params") or {}
    if pid in PROPERTY_SOL:
        prop = PROPERTY_SOL[pid].replace("__SEL_BALANCES__", sel.get("balances(address)", "00000000"))
        return prop.replace("__SEL_OWNER__", sel.get("owner()", "00000000"))
    if pid == "HONEST-DEPOSITOR-SOLVENCY-02":
        read = _read_for(params["recorded"], sel, "HONEST[i]")
        return f"""
    // HONEST-DEPOSITOR-SOLVENCY-02: o[0] = target ether, o[1] = sum recorded(honest)
    function _observe(string memory tag) internal returns (uint256[] memory o) {{
        o = new uint256[](2);
        o[0] = victim.balance;
        for (uint256 i = 0; i < HONEST.length; i++) {{
            o[1] += {read};
        }}
        emit log_named_uint(string.concat(tag, ".target_eth"), o[0]);
        emit log_named_uint(string.concat(tag, ".honest_total"), o[1]);
    }}

    function _violated(uint256[] memory pre, uint256[] memory post) internal pure returns (bool) {{
        return post[0] < pre[0] && post[0] < post[1];
    }}
"""
    if pid == "ACCESS-INTEGRITY-02":
        owner = params.get("owner")
        roles = params.get("actor_roles", [])
        owner_read = (_read_for(owner, sel, None) + " & uint256(type(uint160).max)") if owner else "0"
        role_lines = "".join(f"        o[{2 + j}] = {_read_for(r, sel, 'ACTOR')};\n" for j, r in enumerate(roles))
        role_checks = "".join(f"        if (post[{2 + j}] != pre[{2 + j}] && post[{2 + j}] != 0) return true;\n"
                              for j in range(len(roles)))
        return f"""
    // ACCESS-INTEGRITY-02: o[0] = target ether, o[1] = owner (0 if none named), o[2..] = actor roles
    function _observe(string memory tag) internal returns (uint256[] memory o) {{
        o = new uint256[]({2 + len(roles)});
        o[0] = victim.balance;
        o[1] = {owner_read};
{role_lines}        emit log_named_uint(string.concat(tag, ".target_eth"), o[0]);
        emit log_named_address(string.concat(tag, ".owner"), address(uint160(o[1])));
    }}

    function _violated(uint256[] memory pre, uint256[] memory post) internal pure returns (bool) {{
        if ({"true" if owner else "false"} && address(uint160(pre[1])) != DEPLOYER) return false; // invalid initial state
        if ({"true" if owner else "false"} && post[1] != pre[1]) return true;
{role_checks}        return post[0] < pre[0];
    }}
"""
    raise ForgeRouteError(f"no Solidity property for {pid}")


def _create_line(var: str, art: Artifact, args: List[Any], value: int, sender: str) -> str:
    types = abi.constructor_types(art.abi)
    if len(types) != len(args):
        raise ForgeRouteError(f"{art.contract}: {len(types)} constructor args expected, got {len(args)}")
    encoded = ", ".join(_sol_value(t, v, []) for t, v in zip(types, args))
    return (f"        vm.prank({sender});\n"
            f'        {var} = _create(bytes.concat(hex"{art.bytecode[2:]}", abi.encode({encoded})), {int(value)});\n')


def generate_harness(recipe: Recipe, proposal: Proposal, target: Artifact,
                     proposal_builds: Dict[int, Artifact],
                     aux_builds: Optional[Dict[str, Artifact]] = None) -> Dict[str, Any]:
    """Return {"source": solidity text, "setup_audit": [...], "steps": [...]}.

    The target and any aux contracts are deployed from the verifier's own
    creation bytecode (any pinned solc version), so the 0.8.28 harness never
    imports the target source.
    """
    pid = recipe["property_id"]
    acc = recipe["accounts"]
    model = recipe.actor_model
    honest_n = len(acc["honest_users"])
    aux_builds = aux_builds or {}

    imports = {}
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
      "    function prank(address sender, address origin) external;\n"
      "    function load(address target, bytes32 slot) external view returns (bytes32);\n"
      "    function warp(uint256 timestamp) external;\n}\n\n")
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
      "    bool internal halted;\n")
    for spec in recipe.data.get("aux", []):
        w(f"    address internal aux_{spec['name']};\n")
    w("\n")

    # ---- trusted setup, before the check boundary ----
    audit: List[Dict[str, Any]] = []
    w("    function setUp() public {\n")
    w("        // ===== TRUSTED SETUP (audited cheatcodes; finishes before the check boundary) =====\n")
    def cheat(text: str, entry: Dict[str, Any]) -> None:
        w(f"        {text}\n")
        audit.append(entry)
    cheat(f"vm.warp({HARNESS_TIMESTAMP});",
          {"cheatcode": "warp", "timestamp": HARNESS_TIMESTAMP,
           "purpose": "realistic block time (forge starts at 1, Anvil uses wall time)"})
    cheat(f"vm.deal(DEPLOYER, {DEFAULT_ACCOUNT_BALANCE_ETH} ether);",
          {"cheatcode": "deal", "who": "deployer", "wei": str(DEFAULT_ACCOUNT_BALANCE_ETH * 10 ** 18)})
    for i in range(honest_n):
        w(f"        HONEST.push(HONEST_{i});\n")
        cheat(f"vm.deal(HONEST_{i}, {DEFAULT_ACCOUNT_BALANCE_ETH} ether);",
              {"cheatcode": "deal", "who": f"honest:{i}", "wei": str(DEFAULT_ACCOUNT_BALANCE_ETH * 10 ** 18)})
    for spec in recipe.data.get("aux", []):
        audit.append({"cheatcode": "prank", "who": "deployer", "purpose": f"deploy aux {spec['name']}"})
        w(_create_line(f"aux_{spec['name']}", aux_builds[spec["name"]], spec.get("constructor_args", []), 0,
                       "DEPLOYER"))
    audit.append({"cheatcode": "prank", "who": "deployer", "purpose": "deploy target"})
    w(_create_line("victim", target, recipe["target"].get("constructor_args", []),
                   int(recipe["target"].get("value_wei", "0")), "DEPLOYER"))
    for step in recipe["setup"]:
        who = step["from"]
        if who == "deployer":
            sender = "DEPLOYER"
        elif who.startswith("honest:"):
            sender = f"HONEST_{int(who.split(':')[1])}"
        else:
            raise ForgeRouteError(f"setup sender {who} not supported in route A")
        fn = step.get("function")
        data = (f'abi.encodeWithSignature("{fn}"' +
                "".join(", " + _sol_value(t, v, []) for t, v in zip(abi.param_types(fn), step.get("args", []))) + ")"
                ) if fn else '""'
        cheat(f"vm.prank({sender});", {"cheatcode": "prank", "who": who, "purpose": f"setup {fn or 'transfer'}"})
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
    delay = step_delay_s(recipe)
    for i, step in enumerate(proposal.steps):
        value = int(step.get("value_wei", "0"))
        if delay:
            # recipe time policy: step i runs (i+1)*delay after setup, as in route B (one block per step)
            w(f"        vm.warp({HARNESS_TIMESTAMP + (i + 1) * delay}); // recipe time policy\n")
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

    w(property_solidity(recipe, target))
    w('''
    function _create(bytes memory init, uint256 value) internal returns (address a) {
        assembly { a := create(value, add(init, 0x20), mload(init)) }
        require(a != address(0) && a.code.length > 0, "AMASCA:SETUP_DEPLOY_FAILED");
    }

    function _readWord(bytes memory data) internal view returns (uint256 v) {
        (bool ok, bytes memory ret) = victim.staticcall(data);
        require(ok && ret.length >= 32, "AMASCA:ORACLE_READ");
        v = abi.decode(ret, (uint256));
    }

    function _readWordAt(bytes memory data, uint256 word) internal view returns (uint256 v) {
        (bool ok, bytes memory ret) = victim.staticcall(data);
        require(ok && ret.length >= 32 * (word + 1), "AMASCA:ORACLE_READ");
        assembly { v := mload(add(ret, add(32, mul(word, 32)))) }
    }
}
''')
    time_policy = None
    if delay:
        time_policy = {"step_delay_s": delay,
                       "warps": [HARNESS_TIMESTAMP + (i + 1) * delay for i in range(len(proposal.steps))]}
    return {"source": "".join(lines), "setup_audit": audit, "steps": step_meta, "time_policy": time_policy}


# ------------------------------------------------------------------- running
def _clean_env() -> Dict[str, str]:
    """Drop FOUNDRY_* / DAPP_* overrides so the template config is what runs."""
    return {k: v for k, v in os.environ.items()
            if not k.upper().startswith(("FOUNDRY_", "DAPP_", "ETH_RPC_URL"))}


def _forge(args: List[str], root: Path, timeout: float) -> subprocess.CompletedProcess:
    if sandbox.mode() == "container":
        return sandbox.run_forge(args, root, timeout, SOLC_VERSION)
    return subprocess.run([foundry_bin("forge"), *args, "--root", str(root)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, env=_clean_env())


def _cheatcode_misuse(traces: List[Any], allow_warp: bool = False) -> List[str]:
    allowed = EXECUTION_CHEATCODES + ((WARP_SELECTOR,) if allow_warp else ())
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
            elif kind == "Execution" and not data.startswith(allowed):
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

    src = REPO_ROOT / recipe["target"]["source"]
    aux_builds = {a["name"]: compile_contract(src, a["contract"], recipe["target"].get("solc"),
                                              recipe["target"].get("evm_version"))
                  for a in recipe.data.get("aux", [])}
    gen = generate_harness(recipe, proposal, target, proposal_builds, aux_builds)
    for i in proposal_builds:
        src = proposal.steps[i]["source"]
        shutil.copyfile(proposal.path.parent / src, project / "src" / src)
    (project / "test" / "AmascaHarness.t.sol").write_bytes(gen["source"].encode("utf-8"))

    build_tmp = Path(tempfile.mkdtemp(prefix="amasca-forge-"))
    try:
        toml = TEMPLATE.read_text(encoding="utf-8").replace("\r\n", "\n")
        (project / "foundry.toml").write_bytes((toml + sandbox.forge_local_config(build_tmp)).encode("utf-8"))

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
    misuse = _cheatcode_misuse(res.get("traces") or [], allow_warp=bool(gen.get("time_policy")))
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
        "time_policy": gen.get("time_policy"),
        "steps": gen["steps"],
        "effective_config": effective,
        "wall_time_ms": int((time.perf_counter() - t0) * 1000),
        "confirms": False,
    }
    write_canonical(out_dir / "route_a_result.json", summary)
    return summary
