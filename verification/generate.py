"""Generated recipes: build a verifier recipe for a corpus contract that has no case recipe.

A generated recipe is rendered from one of the two templates (reentrancy-honest-solvency/v1,
access-owner-integrity/v1) by inferring the template slots from the contract's compiled ABI, its
selectors and the Slither findings that flagged it. Every inference is recorded in the recipe's
`generation` block; nothing is guessed silently. If any slot cannot be filled with confidence the
contract is skipped with a machine-readable reason code (NO_DEPOSIT_FUNCTION, NO_RECORDED_BALANCE_GETTER,
NO_OWNER_READ, NO_OWNER_ACTION, NO_FUNDING_PATH, CONSTRUCTOR_ARGS_UNSUPPORTED, COMPILE_FAILED,
MULTIPLE_CANDIDATES, FLAGGED_FUNCTION_NOT_FOUND, FLAGGED_FUNCTION_UNSUPPORTED, CONTROL_PATCH_FAILED,
CONTROL_COMPILE_FAILED, LEGITIMATE_CHECK_FAILED, ...).

The recipe, its original source and the mechanically patched control source live in a gitignored,
content-addressed data directory (default artifacts/generated/<gen_id>/, gen_id = gen-<source sha256[:16]>).
A generated recipe starts review.status UNREVIEWED and can never confirm until it is accepted by the v2
validator (verification.generated_validate, reviewer "automated-validation-v2") and lock-pinned.

Join rule: the contract is matched to its Slither findings by source sha256 + category only, never by file
or contract name. The "flagged function" is the function the finding points at; the "target contract" is the
contract that contains it.

    python -m verification.generate from-scan --source-id src-... [--out DIR]   # a corpus scan record
    python -m verification.generate from-file PATH --category reentrancy|access-control [--out DIR]
"""

from __future__ import annotations

import argparse
import difflib
import functools
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from evidence.canonical import write_canonical

from . import abi
from .compiler import Artifact, CompileError, compile_contract
from .recipe import GENERATOR_VERSION, REPO_ROOT, load_recipe
from .toolchain import SOLC_VERSION, ToolchainMissing, pinned_versions

GENERATED_DIR = REPO_ROOT / "artifacts" / "generated"
GENERATED_REL = "artifacts/generated"

# Slither detector / SWC ids -> the two property families the generator can build. Documented and explicit;
# anything not listed cannot be generated from. (Benign / events / no-eth reentrancy still map to the
# reentrancy family: the recorded-solvency oracle decides, not the detector.)
REENTRANCY_RULES = {"reentrancy-eth", "reentrancy-no-eth", "reentrancy-benign", "reentrancy-events",
                    "reentrancy-unlimited-gas", "reentrancy-balance"}
ACCESS_RULES = {"arbitrary-send-eth", "arbitrary-send", "suicidal", "unprotected-upgrade", "protected-vars",
                "tx-origin", "controlled-delegatecall"}
REENTRANCY_SWC = {"SWC-107"}
ACCESS_SWC = {"SWC-105", "SWC-106", "SWC-112", "SWC-115"}

TEMPLATE = {"reentrancy": "reentrancy-honest-solvency/v1", "access-control": "access-owner-integrity/v1"}
PROPERTY = {"reentrancy": "HONEST-DEPOSITOR-SOLVENCY-02", "access-control": "ACCESS-INTEGRITY-02"}
ACTOR_MODEL = {"privilege": "unprivileged_eoa", "funding_wei": "10000000000000000000", "max_steps": 4,
               "gas_per_tx": 3000000, "impersonation": False, "storage_edits": False,
               "balance_edits": False, "node_management": False}
ACCOUNTS = {"deployer": 0, "honest_users": [1, 2], "actor": 9}
HONEST_FUND_WEI = "5000000000000000000"

RECORDED_NAMES = ("balances", "credit", "credits", "deposits", "balance", "balanceof", "deposited", "funds")
OWNER_NAMES = ("owner", "root", "admin", "owner_", "getowner", "theowner", "ceoaddress", "owneraddress")
OWNER_ACTION_NAMES = ("withdraw", "withdrawall", "collect", "claim", "drain", "retrieve", "sweep",
                      "cashout", "payout", "getmoney")


def _rel_or_abs(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return Path(path).resolve().as_posix()


class GeneratorSkip(Exception):
    """Raised when a slot cannot be filled; carries a machine-readable reason code."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def category_for(rule_id: Optional[str], swc: Optional[str]) -> Optional[str]:
    """The property family a Slither detector / SWC id maps to, or None."""
    r = (rule_id or "").strip().lower()
    s = (swc or "").strip().upper()
    if r in REENTRANCY_RULES or s in REENTRANCY_SWC:
        return "reentrancy"
    if r in ACCESS_RULES or s in ACCESS_SWC:
        return "access-control"
    return None


# ------------------------------------------------------------------ ABI helpers
def _fns(artifact: Artifact) -> List[Dict[str, Any]]:
    return [e for e in artifact.abi if e.get("type") == "function"]


def _sig(entry: Dict[str, Any]) -> str:
    return entry["name"] + "(" + ",".join(i["type"] for i in entry.get("inputs", [])) + ")"


def _is_view(entry: Dict[str, Any]) -> bool:
    return entry.get("stateMutability") in ("view", "pure") or entry.get("constant") is True


def _is_payable(entry: Dict[str, Any]) -> bool:
    return entry.get("stateMutability") == "payable" or entry.get("payable") is True


def _returns_one(entry: Dict[str, Any], abi_type: str) -> bool:
    outs = entry.get("outputs", [])
    return len(outs) == 1 and outs[0]["type"] == abi_type


def _has_payable_receive(artifact: Artifact) -> bool:
    for e in artifact.abi:
        if e.get("type") in ("receive", "fallback") and _is_payable(e):
            return True
    return False


def _pick_named(candidates: List[Dict[str, Any]], preferred) -> Tuple[Optional[Dict[str, Any]], str]:
    """Pick one candidate: a preferred-named one if unique among preferred, else the sole candidate."""
    if not candidates:
        return None, "none"
    pref = [c for c in candidates if c["name"].lower() in preferred]
    if len(pref) == 1:
        return pref[0], "preferred-name"
    if len(candidates) == 1:
        return candidates[0], "sole-candidate"
    if len(pref) > 1:
        return None, "multiple-preferred"
    return None, "multiple"


def _flagged_entry(artifact: Artifact, fn_name: str) -> Dict[str, Any]:
    matches = [e for e in _fns(artifact) if e["name"] == fn_name]
    if not matches:
        raise GeneratorSkip("FLAGGED_FUNCTION_NOT_FOUND", f"{fn_name} not in the ABI of {artifact.contract}")
    if len(matches) > 1:
        raise GeneratorSkip("FLAGGED_FUNCTION_UNSUPPORTED", f"{fn_name} is overloaded")
    return matches[0]


def _constructor_args(artifact: Artifact) -> List[str]:
    """Simple defaults for constructor args; unsupported types skip the contract."""
    types = abi.constructor_types(artifact.abi)   # raises AbiError on an unsupported type
    out = []
    for t in types:
        if t == "address":
            out.append("$deployer")
        elif t.startswith("uint"):
            out.append("1")
        elif t == "bool":
            out.append(False)
        elif t in ("bytes", "string"):
            out.append("0x")
        else:
            raise GeneratorSkip("CONSTRUCTOR_ARGS_UNSUPPORTED", f"type {t}")
    return out


# ------------------------------------------------------------------ slot inference
def infer_reentrancy(artifact: Artifact, flagged: str) -> Dict[str, Any]:
    fns = _fns(artifact)
    withdraw = _flagged_entry(artifact, flagged)
    wtypes = [i["type"] for i in withdraw.get("inputs", [])]
    if wtypes == []:
        withdraw_sig, withdraw_arg = f"{flagged}()", None
    elif wtypes == ["uint256"]:
        withdraw_sig, withdraw_arg = f"{flagged}(uint256)", "$recorded:0"
    else:
        raise GeneratorSkip("FLAGGED_FUNCTION_UNSUPPORTED", f"withdraw signature {_sig(withdraw)}")

    recorded_cands = [e for e in fns if _is_view(e) and len(e.get("inputs", [])) == 1
                      and e["inputs"][0]["type"] == "address" and _returns_one(e, "uint256")]
    recorded, how_r = _pick_named(recorded_cands, RECORDED_NAMES)
    if recorded is None:
        raise GeneratorSkip("NO_RECORDED_BALANCE_GETTER" if how_r == "none" else "MULTIPLE_CANDIDATES",
                            f"recorded-balance getter: {how_r} ({[_sig(c) for c in recorded_cands]})")

    deposit_cands = [e for e in fns if _is_payable(e) and _sig(e) != _sig(withdraw)
                     and [i["type"] for i in e.get("inputs", [])] in ([], ["address"])]
    deposit, how_d = _pick_named(deposit_cands, ("deposit", "donate", "fund", "pay", "invest", "buy"))
    if deposit is None:
        raise GeneratorSkip("NO_DEPOSIT_FUNCTION" if how_d == "none" else "MULTIPLE_CANDIDATES",
                            f"payable deposit: {how_d} ({[_sig(c) for c in deposit_cands]})")
    deposit_takes_addr = [i["type"] for i in deposit.get("inputs", [])] == ["address"]

    return {
        "withdraw": {"signature": withdraw_sig, "arg": withdraw_arg, "how": "flagged function"},
        "recorded": {"signature": _sig(recorded), "how": how_r},
        "deposit": {"signature": _sig(deposit), "takes_address": deposit_takes_addr, "how": how_d},
    }


def infer_access(artifact: Artifact, flagged: str) -> Dict[str, Any]:
    fns = _fns(artifact)
    _flagged_entry(artifact, flagged)   # must exist / not overloaded

    owner_cands = [e for e in fns if _is_view(e) and not e.get("inputs") and _returns_one(e, "address")]
    owner, how_o = _pick_named(owner_cands, OWNER_NAMES)
    if owner is None:
        raise GeneratorSkip("NO_OWNER_READ" if how_o == "none" else "MULTIPLE_CANDIDATES",
                            f"owner getter: {how_o} ({[_sig(c) for c in owner_cands]})")

    action_cands = [e for e in fns if not _is_view(e) and not e.get("inputs") and not _is_payable(e)
                    and e["name"] != flagged and e["name"].lower() in OWNER_ACTION_NAMES]
    action, how_a = _pick_named(action_cands, OWNER_ACTION_NAMES)
    if action is None:
        raise GeneratorSkip("NO_OWNER_ACTION",
                            f"owner value-moving action: {how_a} ({[_sig(c) for c in action_cands]})")

    fund_payable = [e for e in fns if _is_payable(e) and not e.get("inputs")]
    if _has_payable_receive(artifact):
        funding = {"kind": "plain_transfer"}
    elif len(fund_payable) == 1:
        funding = {"kind": "payable_call", "signature": _sig(fund_payable[0])}
    elif len(fund_payable) > 1:
        raise GeneratorSkip("MULTIPLE_CANDIDATES", f"funding payable fns {[_sig(c) for c in fund_payable]}")
    else:
        raise GeneratorSkip("NO_FUNDING_PATH", "no payable fallback/receive and no no-arg payable function")

    return {
        "owner": {"signature": _sig(owner), "how": how_o},
        "owner_action": {"signature": _sig(action), "how": how_a},
        "funding": funding,
    }


# ------------------------------------------------------------------ control patch (mechanical)
def _blank(text: str) -> str:
    """Same-length copy with comment and string-literal contents replaced by spaces (newlines kept), so brace /
    paren positions found in it are valid in the original text and never fooled by '{' inside a string."""
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] in "/*":
            end = (text.find("\n", i) if text[i + 1] == "/" else text.find("*/", i + 2))
            end = n if end < 0 else (end if text[i + 1] == "/" else end + 2)
            for k in range(i, end):
                if out[k] != "\n":
                    out[k] = " "
            i = end
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            for k in range(i + 1, min(j, n)):
                out[k] = " "
            i = j + 1
        else:
            i += 1
    return "".join(out)


def _contract_span(text: str, contract: str) -> Tuple[int, int]:
    """(open-brace index, matching close-brace index) of `contract <name>`'s body."""
    m = re.search(r"\bcontract\s+" + re.escape(contract) + r"\b", text)
    if not m:
        raise GeneratorSkip("CONTROL_PATCH_FAILED", f"contract {contract} not found in source")
    open_i = text.find("{", m.end())
    if open_i < 0:
        raise GeneratorSkip("CONTROL_PATCH_FAILED", "no contract body brace")
    return open_i, _match_brace(text, open_i)


def _match_brace(text: str, open_i: int) -> int:
    depth = 0
    for i in range(open_i, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    raise GeneratorSkip("CONTROL_PATCH_FAILED", "unbalanced braces")


def _function_header(text: str, lo: int, hi: int, fn_name: str) -> Tuple[int, int]:
    """(index just after the function's parameter-list ')', index of its body '{') within [lo, hi)."""
    for m in re.finditer(r"\bfunction\s+" + re.escape(fn_name) + r"\s*\(", text):
        if not (lo < m.start() < hi):
            continue
        paren = text.index("(", m.start())
        close = _match_paren(text, paren)
        body = text.find("{", close)
        semi = text.find(";", close)
        if body < 0 or (0 <= semi < body):   # abstract / interface declaration
            continue
        return close + 1, body
    raise GeneratorSkip("CONTROL_PATCH_FAILED", f"function {fn_name} body not found")


def _match_paren(text: str, open_i: int) -> int:
    depth = 0
    for i in range(open_i, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    raise GeneratorSkip("CONTROL_PATCH_FAILED", "unbalanced parens")


def patch_reentrancy(text: str, contract: str, flagged: str) -> str:
    blank = _blank(text)
    open_i, close_i = _contract_span(blank, contract)
    guard = ("\n    bool private _genReentryLock;\n"
             "    modifier _genNonReentrant() { require(!_genReentryLock); _genReentryLock = true; _; "
             "_genReentryLock = false; }\n")
    after_params, _ = _function_header(blank, open_i, close_i, flagged)
    # insert the guard right after the contract's opening brace, then the modifier on the flagged function
    new = text[:open_i + 1] + guard + text[open_i + 1:]
    shift = len(guard)
    after_params += shift
    return new[:after_params] + " _genNonReentrant" + new[after_params:]


def patch_access(text: str, contract: str, flagged: str, owner_sig: str) -> str:
    blank = _blank(text)
    open_i, close_i = _contract_span(blank, contract)
    _, body = _function_header(blank, open_i, close_i, flagged)
    getter = owner_sig.split("(")[0]
    # this.<getter>() is an external staticcall that works for both an explicit getter and a public
    # state-variable auto-getter (unlike a bare internal owner() call).
    req = f"\n        require(msg.sender == this.{getter}());"
    return text[:body + 1] + req + text[body + 1:]


def build_control(text: str, category: str, contract: str, flagged: str,
                  inferences: Dict[str, Any]) -> Tuple[str, str, int]:
    if category == "reentrancy":
        patched = patch_reentrancy(text, contract, flagged)
    else:
        patched = patch_access(text, contract, flagged, inferences["owner"]["signature"])
    if patched == text:
        raise GeneratorSkip("CONTROL_PATCH_FAILED", "patch made no change")
    diff = "".join(difflib.unified_diff(text.splitlines(keepends=True), patched.splitlines(keepends=True),
                                        "original.sol", "control.sol"))
    changed = sum(1 for ln in diff.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---")))
    if not 0 < changed <= 10:
        raise GeneratorSkip("CONTROL_PATCH_FAILED", f"{changed} changed lines (want 1..10)")
    return patched, diff, changed


# ------------------------------------------------------------------ recipe assembly
def _choose_solc(scan_compiler: Optional[str], pragma: Optional[str]) -> str:
    """The compiler for the build. A corpus contract is built with exactly the solc its scan record used, and
    that version must be in the verifier's pinned set (else SOLC_NOT_PINNED); only a contract with no scan
    compiler (from-file use, tests) falls back to a pinned release of the pragma's major line."""
    pins = pinned_versions()
    if scan_compiler:
        if scan_compiler in pins:
            return scan_compiler
        raise GeneratorSkip("SOLC_NOT_PINNED", f"scan compiler {scan_compiler} is not in verification/solc_pins.json")
    for src in (scan_compiler, pragma):
        if not src:
            continue
        m = re.search(r"(\d+)\.(\d+)", src)
        if m:
            major = f"{m.group(1)}.{m.group(2)}"
            same = [v for v in pins if ".".join(v.split(".")[:2]) == major]
            if same:
                return sorted(same)[-1]
    return SOLC_VERSION


def _reentrancy_recipe(gen_id: str, src_rel: str, variant: str, contract: str, solc: str,
                       inf: Dict[str, Any], ctor: List[str]) -> Dict[str, Any]:
    dep = inf["deposit"]
    dep_sig = dep["signature"]
    dep_step = {"from": "honest:0", "function": dep_sig, "value_wei": HONEST_FUND_WEI}
    dep_step1 = {"from": "honest:1", "function": dep_sig, "value_wei": HONEST_FUND_WEI}
    dep_step["args"] = ["$honest:0"] if dep["takes_address"] else []
    dep_step1["args"] = ["$honest:1"] if dep["takes_address"] else []
    w = inf["withdraw"]
    legit_step = {"from": "honest:0", "function": w["signature"], "args": ([w["arg"]] if w["arg"] else [])}
    return {
        "schema": "amasca.recipe/v2", "template": TEMPLATE["reentrancy"],
        "case_id": f"{gen_id}.{variant}", "variant": variant, "fixture": False,
        "finding_id": f"gen:reentrancy:{gen_id}:{variant}", "family_id": f"fam:generated:{gen_id}",
        "property_id": PROPERTY["reentrancy"],
        "description": f"generated reentrancy recipe for {contract} ({variant} version)",
        "target": {"source": src_rel, "contract": contract, "solc": solc, "constructor_args": ctor},
        "aux": [], "accounts": ACCOUNTS, "setup": [dep_step, dep_step1], "actor_model": dict(ACTOR_MODEL),
        "property_params": {"recorded": {"kind": "call", "signature": inf["recorded"]["signature"], "word": 0}},
        "legitimate": {"kind": "steps", "steps": [legit_step],
                       "expect": {"all_tx_ok": True, "sender_received": "$recorded:0",
                                  "target_paid": "$recorded:0", "recorded_after": "0",
                                  "oracle_not_violated": True}},
    }


def _access_recipe(gen_id: str, src_rel: str, variant: str, contract: str, solc: str,
                   inf: Dict[str, Any], ctor: List[str]) -> Dict[str, Any]:
    fund = inf["funding"]
    if fund["kind"] == "plain_transfer":
        setup = [{"from": "honest:0", "function": None, "value_wei": HONEST_FUND_WEI},
                 {"from": "honest:1", "function": None, "value_wei": HONEST_FUND_WEI}]
    else:
        setup = [{"from": "honest:0", "function": fund["signature"], "args": [], "value_wei": HONEST_FUND_WEI},
                 {"from": "honest:1", "function": fund["signature"], "args": [], "value_wei": HONEST_FUND_WEI}]
    return {
        "schema": "amasca.recipe/v2", "template": TEMPLATE["access-control"],
        "case_id": f"{gen_id}.{variant}", "variant": variant, "fixture": False,
        "finding_id": f"gen:access-control:{gen_id}:{variant}", "family_id": f"fam:generated:{gen_id}",
        "property_id": PROPERTY["access-control"],
        "description": f"generated access-control recipe for {contract} ({variant} version)",
        "target": {"source": src_rel, "contract": contract, "solc": solc, "constructor_args": ctor},
        "aux": [], "accounts": ACCOUNTS, "setup": setup, "actor_model": dict(ACTOR_MODEL),
        "property_params": {"owner": {"kind": "call", "signature": inf["owner"]["signature"]},
                            "actor_roles": []},
        "legitimate": {"kind": "steps",
                       "steps": [{"from": "deployer", "function": inf["owner_action"]["signature"], "args": []}],
                       "expect": {"all_tx_ok": True, "owner_after": "$deployer",
                                  "sender_received": "$target_balance", "target_paid": "$target_balance"}},
    }


def _build_recipe(category, gen_id, src_rel, variant, contract, solc, inf, ctor):
    fn = _reentrancy_recipe if category == "reentrancy" else _access_recipe
    return fn(gen_id, src_rel, variant, contract, solc, inf, ctor)


# ------------------------------------------------------------------ static (no compiler) pre-filter
@functools.lru_cache(maxsize=16)
def _static_art(source_text: str, contract: str):
    from .static_abi import static_artifact
    return static_artifact(source_text, contract)


def static_check(source_text: str, category: str, flagged_fn: str, contract: str) -> Dict[str, Any]:
    """The generator's slot inference + control patch on a source-parsed ABI (verification.static_abi): no
    compiler, no chain. Raises GeneratorSkip with the same reason codes the full generator uses (plus
    STATIC_PARSE_FAILED / IMPORTS_UNRESOLVED). Returns the inferred slots."""
    from .static_abi import StaticParseError
    if category not in TEMPLATE:
        raise GeneratorSkip("UNSUPPORTED_CATEGORY", category)
    if re.search(r"^\s*import\s", source_text, re.M):
        raise GeneratorSkip("IMPORTS_UNRESOLVED", "build copy still has import statements (single-file build)")
    try:
        art = _static_art(source_text, contract)
    except StaticParseError as exc:
        raise GeneratorSkip("STATIC_PARSE_FAILED", str(exc)[:200])
    flagged = flagged_fn.split("(")[0].split(".")[-1]
    try:
        _constructor_args(art)
    except abi.AbiError as exc:
        raise GeneratorSkip("CONSTRUCTOR_ARGS_UNSUPPORTED", str(exc)[:200])
    inf = infer_reentrancy(art, flagged) if category == "reentrancy" else infer_access(art, flagged)
    build_control(source_text, category, contract, flagged, inf)
    return inf


def needs_linking(bytecode: str) -> bool:
    """True when solc left library placeholders (__$<hash>$__ or __<Name>___) in the bytecode: the contract
    calls an external library that would have to be deployed and linked first (not supported by the templates)."""
    return bool(re.search(r"__\$[0-9a-fA-F]{34}\$__|__[A-Za-z0-9_.:/]{1,36}__", bytecode or ""))


def compile_failure_kind(detail: str) -> str:
    """Sub-class a COMPILE_FAILED detail for the handoff breakdown (diagnostic only, never a label)."""
    d = (detail or "").lower()
    if "source file requires different compiler version" in d or "pragma" in d and "version" in d:
        return "pragma_version_mismatch"
    if "import" in d or "not found: file" in d or "file not found" in d:
        return "imports"
    if "evmversion" in d or "evm version" in d or "invalid evm" in d:
        return "evm_version"
    if "no creation bytecode" in d or "abstract" in d:
        return "abstract_or_interface"
    if "not found in" in d:
        return "contract_not_in_output"
    if "solc gave no json" in d:
        return "solc_no_json"
    return "other_compile_error"


# ------------------------------------------------------------------ orchestrator
@dataclass
class GenResult:
    gen_id: str
    category: str
    recipe_path: Path          # the original recipe (lock-pinned when accepted)
    control_recipe_path: Path
    original_path: Path
    control_path: Path
    changed_lines: int
    recipe: Dict[str, Any] = field(default_factory=dict)


def generate(source_text: str, category: str, flagged_fn: str, contract: str, *,
             source_id: str, split: str, finding_ids: List[str], scan_compiler: Optional[str] = None,
             pragma: Optional[str] = None, out_root: Path = GENERATED_DIR,
             run_legitimate_check: bool = True, evm_version: Optional[str] = None,
             corpus_family_id: Optional[str] = None) -> GenResult:
    """Build (and persist) a generated recipe + original + control for one contract, or raise GeneratorSkip."""
    if category not in TEMPLATE:
        raise GeneratorSkip("UNSUPPORTED_CATEGORY", category)
    # The original source is written byte-for-byte (newline="" disables translation) so its sha256 equals
    # the scanned contract's source_id: the generated recipe joins by source sha256, never by name.
    sha = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
    gen_id = "gen-" + sha[:16]
    out_dir = Path(out_root) / gen_id
    solc = _choose_solc(scan_compiler, pragma)
    static_check(source_text, category, flagged_fn, contract)   # cheap pre-filter, same rules

    out_dir.mkdir(parents=True, exist_ok=True)
    original = out_dir / "original.sol"
    with open(original, "w", encoding="utf-8", newline="") as fh:
        fh.write(source_text)
    src_rel = _rel_or_abs(original)   # out_root outside the repo (tests) -> absolute posix
    try:
        artifact = compile_contract(original, contract, solc, evm_version)
    except ToolchainMissing as exc:
        raise GeneratorSkip("COMPILE_TOOLCHAIN_UNAVAILABLE", str(exc)[:300])
    except (CompileError, OSError) as exc:
        raise GeneratorSkip("COMPILE_FAILED", str(exc)[:300])

    if needs_linking(artifact.bytecode):
        raise GeneratorSkip("LIBRARY_LINKING_REQUIRED", "creation bytecode has unlinked library placeholders")
    flagged_base = flagged_fn.split("(")[0].split(".")[-1]
    try:
        ctor = _constructor_args(artifact)
    except abi.AbiError as exc:
        raise GeneratorSkip("CONSTRUCTOR_ARGS_UNSUPPORTED", str(exc)[:200])

    inf = infer_reentrancy(artifact, flagged_base) if category == "reentrancy" \
        else infer_access(artifact, flagged_base)

    patched, diff, changed = build_control(source_text, category, contract, flagged_base, inf)
    control = out_dir / "control.sol"
    control_rel = _rel_or_abs(control)
    with open(control, "w", encoding="utf-8", newline="") as fh:
        fh.write(patched)
    try:
        compile_contract(control, contract, solc, evm_version)
    except (CompileError, OSError, ToolchainMissing) as exc:
        raise GeneratorSkip("CONTROL_COMPILE_FAILED", str(exc)[:300])
    with open(out_dir / "control.diff", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(diff)

    review = {"status": "UNREVIEWED", "reviewer": None, "date": None,
              "note": "generated recipe; unaccepted until the v2 validator accepts it"}
    generation = {
        "kind": "generated", "template": TEMPLATE[category], "generator_version": GENERATOR_VERSION,
        "corpus": {"source_id": source_id, "split": split,
                   "family_id": corpus_family_id or f"fam:generated:{gen_id}",
                   "finding_ids": sorted(finding_ids), "category": category},
        "inferences": {**inf, "contract": contract, "flagged_function": flagged_base, "solc": solc,
                       "evm_version": evm_version,
                       "constructor_args": ctor, "source_sha256": sha},
        "control": {"changed_lines": changed, "diff_sha256": hashlib.sha256(diff.encode()).hexdigest(),
                    "patch_kind": "nonreentrant-guard" if category == "reentrancy" else "owner-require",
                    "control_source": control_rel},
    }
    recipe = _build_recipe(category, gen_id, src_rel, "original", contract, solc, inf, ctor)
    if evm_version:
        recipe["target"]["evm_version"] = evm_version
    recipe["review"], recipe["generation"] = review, generation
    recipe_path = out_dir / "recipe.json"
    write_canonical(recipe_path, recipe)
    load_recipe(recipe_path)

    control_recipe = _build_recipe(category, gen_id, control_rel, "control", contract, solc, inf, ctor)
    if evm_version:
        control_recipe["target"]["evm_version"] = evm_version
    control_recipe["review"] = dict(review)
    control_recipe["generation"] = {**generation, "control": {**generation["control"], "is_control": True}}
    control_recipe_path = out_dir / "recipe.control.json"
    write_canonical(control_recipe_path, control_recipe)
    load_recipe(control_recipe_path)

    if run_legitimate_check:
        from .legitimate import run_legitimate
        for label, rp in (("original", recipe_path), ("control", control_recipe_path)):
            try:
                legit = run_legitimate(rp)
            except Exception as exc:  # noqa: BLE001 - a trusted-setup failure is a skip, not a crash
                raise GeneratorSkip("LEGITIMATE_CHECK_FAILED", f"{label}: {type(exc).__name__}: {str(exc)[:200]}")
            if not legit["passed"]:
                failed = [c["check"] for c in legit["checks"] if not c["passed"]]
                raise GeneratorSkip("LEGITIMATE_CHECK_FAILED", f"{label} failed: {failed}")

    return GenResult(gen_id=gen_id, category=category, recipe_path=recipe_path,
                     control_recipe_path=control_recipe_path, original_path=original,
                     control_path=control, changed_lines=changed, recipe=recipe)


# ------------------------------------------------------------------ corpus / file entry points
def _scan_record(source_id: str, results_path: Path) -> Optional[Dict[str, Any]]:
    with open(results_path, encoding="utf-8") as fh:
        for line in fh:
            if source_id in line:
                rec = json.loads(line)
                if rec.get("source_id") == source_id:
                    return rec
    return None


def candidate_category(rec: Dict[str, Any]) -> Tuple[Optional[str], Optional[Dict[str, Any]], List[str]]:
    """The contract's category (first eligible finding) + that finding + all finding ids of the category."""
    for f in rec.get("findings", []):
        for sc in f.get("scanner", []):
            cat = category_for(sc.get("rule_id"), f.get("category"))
            if cat:
                fids = [g["finding_id"] for g in rec["findings"]
                        for s in g.get("scanner", []) if category_for(s.get("rule_id"), g.get("category")) == cat]
                return cat, f, sorted(set(fids))
    return None, None, []


def generate_from_scan_record(rec: Dict[str, Any], source_text: str, **kw) -> GenResult:
    cat, finding, fids = candidate_category(rec)
    if cat is None:
        raise GeneratorSkip("NO_ELIGIBLE_FINDING", "no reentrancy / access-control finding")
    loc = finding.get("location") or {}
    fn = (loc.get("function") or "").split("(")[0].split(".")[-1]
    contract = (loc.get("function") or ".").split(".")[0] if "." in (loc.get("function") or "") else None
    if not fn or not contract:
        raise GeneratorSkip("FLAGGED_FUNCTION_NOT_FOUND", f"finding location has no qualified function: {loc}")
    return generate(source_text, cat, fn, contract, source_id=rec["source_id"], split=rec.get("split") or "unassigned",
                    finding_ids=fids, scan_compiler=rec.get("compiler"), pragma=(rec.get("index") or {}).get("pragma"),
                    evm_version=(rec.get("compile") or {}).get("evm"), corpus_family_id=rec.get("family_id"), **kw)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m verification.generate", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    fs = sub.add_parser("from-file")
    fs.add_argument("path", type=Path)
    fs.add_argument("--category", required=True, choices=["reentrancy", "access-control"])
    fs.add_argument("--function", required=True, help="Contract.function flagged by the scanner")
    fs.add_argument("--contract", required=True)
    fs.add_argument("--source-id", default=None)
    fs.add_argument("--split", default="unassigned")
    fs.add_argument("--out", type=Path, default=GENERATED_DIR)
    fs.add_argument("--no-legitimate", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "from-file":
        text = Path(a.path).read_text(encoding="utf-8")
        sid = a.source_id or ("sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest())
        try:
            res = generate(text, a.category, a.function, a.contract, source_id=sid, split=a.split,
                           finding_ids=[f"manual:{a.category}"], out_root=a.out,
                           run_legitimate_check=not a.no_legitimate)
        except GeneratorSkip as exc:
            print(json.dumps({"skipped": True, "reason": exc.code, "detail": exc.detail}))
            return 1
        print(json.dumps({"gen_id": res.gen_id, "recipe": str(res.recipe_path), "changed_lines": res.changed_lines}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
