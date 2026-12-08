"""P6.1 paired variants: behaviour-preserving rewrites of pending-review base cases.

For each base case (verification/cases/<case>/) the generator applies one rewrite list to BOTH the
faulty and the patched source, so the pair stays aligned, and writes

  verification/cases/<case>/variants/<variant_id>/faulty.sol
  verification/cases/<case>/variants/<variant_id>/patched.sol
  verification/cases/<case>/variants/<variant_id>/recipe.{faulty,patched}.json   (base recipe, new source)
  verification/cases/<case>/variants/<variant_id>/variant.json                   rewrites, sha256s, evidence

Rewrites (each one recorded only if it changed the source):
  split_function   move a public function's body into a new private helper; the public function calls it
  inline_modifier  inline a parameterless modifier whose `_;` is last, where it is the function's last modifier
  dead_code        add a private constant and a private function that nothing calls
  reorder_members  reorder contract members; storage variables keep their relative order (same layout)
  rename           rename identifiers that are not part of the ABI: locals, parameters, private / internal
                   functions, modifiers, non-public state variables (public names, contract names, struct
                   members, events and anything reached with `.` are never renamed, so selectors, getters,
                   storage slots and the recipe's signatures are unchanged)
  format           strip comments after the first pragma (the leading header is kept), re-indent, change
                   blank lines, optionally add neutral comments

Validation (`run`), per variant, with nothing forced:
  compiled         faulty + patched variant, target and aux contracts, with the case's pinned solc
  selectors        the variant's method selectors equal the base case's (target and aux)
  legitimate       the case's legitimate-behaviour checks pass on both variant recipes
  faulty_kept      faulty variant + the case's evaluator-only reference trigger: manifest valid and every
                   route B replay violates (the recipe is UNREVIEWED, so the verdict is UNCONFIRMED /
                   EVIDENCE_INCOMPLETE, never CONFIRMED)
  patched_kept     patched variant + reference trigger: UNCONFIRMED / NO_VIOLATION_ESTABLISHED
A variant that fails a stage is excluded there, with the reason, and is not offered as a target.
Variants carry the base case's family_id, so a family-grouped split keeps a base case and its variants
together. The reference triggers are the base case's (the ABI is unchanged) and stay evaluator-only.

Commands
  python -m verification.variants generate [--only CASE ...] [--variants v1 v2 v3]
  python -m verification.variants run --run-id ID [--only CASE ...] [--variants v1 v2 v3]
  python -m verification.variants report        print the per-case table from variants-manifest.json
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import random
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from evidence.canonical import write_canonical

from .cases import CASES, REFERENCES, VARIANTS as SIDES, load_case, render
from .recipe import REPO_ROOT, validate_recipe

SCHEMA = "amasca.variant/v1"
MANIFEST = CASES / "variants-manifest.json"
STAGES = ("tried", "compiled", "selectors", "legitimate", "faulty_kept", "patched_kept", "accepted")

# The rewrite list of each variant design. v3 is only tried for a case with fewer than two accepted variants.
DESIGNS: Dict[str, List[Dict[str, Any]]] = {
    "v1": [{"op": "dead_code"}, {"op": "reorder_members", "seed": 11}, {"op": "rename", "seed": 11},
           {"op": "format", "indent": "    ", "strip_comments": True, "blank_lines": 1, "add_comments": False}],
    "v2": [{"op": "split_function"}, {"op": "inline_modifier"}, {"op": "dead_code"},
           {"op": "rename", "seed": 22},
           {"op": "format", "indent": "\t", "strip_comments": True, "blank_lines": 0, "add_comments": True}],
    "v3": [{"op": "reorder_members", "seed": 33}, {"op": "split_function"}, {"op": "rename", "seed": 33},
           {"op": "format", "indent": "  ", "strip_comments": False, "blank_lines": 2, "add_comments": False}],
}
FALLBACK = ("v3",)

KEYWORDS = set("""
abstract address after alias anonymous apply as assembly auto bool break byte bytes calldata case catch
constant constructor continue contract copyof default define delete do else emit enum ether event external
fallback false final finney for from function gwei hex if immutable implements import in indexed inline
interface internal is let library macro mapping match memory modifier mutable new null of override partial
payable pragma private promise public pure receive reference relocatable return returns revert sealed seconds
minutes hours days weeks years sizeof static storage string struct supports switch szabo this throw true try
type typedef typeof unchecked using var view virtual wei while
msg block tx now abi gasleft blockhash keccak256 sha3 sha256 ripemd160 ecrecover addmod mulmod selfdestruct
suicide require assert super length push pop balance transfer send call delegatecall callcode staticcall value
gas sender origin gasprice timestamp number coinbase difficulty gaslimit data sig prevrandao basefee chainid
code codehash encode encodePacked encodeWithSelector encodeWithSignature decode _ int uint
""".split())


# ------------------------------------------------------------------ lexer
_TOKEN = re.compile(
    rb"(?P<lc>//[^\n]*)|(?P<bc>/\*.*?\*/)|(?P<str>(?:hex|unicode)?\"(?:\\.|[^\"\\\n])*\"|(?:hex|unicode)?'(?:\\.|[^'\\\n])*')"
    rb"|(?P<id>[A-Za-z_$][A-Za-z0-9_$]*)|(?P<num>0[xX][0-9a-fA-F_]+|[0-9][0-9_.eE]*)|(?P<ws>\s+)|(?P<p>.)",
    re.S)


@dataclass
class Tok:
    kind: str     # lc bc str id num ws p
    text: bytes
    start: int


def lex(src: bytes) -> List[Tok]:
    return [Tok(m.lastgroup, m.group(), m.start()) for m in _TOKEN.finditer(src)]


def _significant(toks: List[Tok]) -> List[Tok]:
    return [t for t in toks if t.kind not in ("ws", "lc", "bc")]


# ------------------------------------------------------------------ solc AST (compact or legacy)
@dataclass
class Node:
    type: str
    start: int
    length: int
    attrs: Dict[str, Any]
    kids: List["Node"] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)
    compact: bool = True

    @property
    def end(self) -> int:
        return self.start + self.length

    @property
    def name(self) -> str:
        return self.attrs.get("name") or ""

    def walk(self) -> Iterable["Node"]:
        yield self
        for k in self.kids:
            yield from k.walk()


def _src(node: Dict[str, Any]) -> Tuple[int, int]:
    if "src" not in node:
        return 0, 0
    s, length, _ = node["src"].split(":")
    return int(s), int(length)


def _norm(node: Dict[str, Any]) -> Node:
    if "nodeType" in node:
        kids: List[Node] = []
        attrs = {}
        for k, v in node.items():
            if isinstance(v, dict) and "nodeType" in v:
                kids.append(_norm(v))
            elif isinstance(v, list) and v and all(isinstance(x, dict) and "nodeType" in x for x in v):
                kids.extend(_norm(x) for x in v)
            else:
                attrs[k] = v
        s, n = _src(node)
        return Node(node["nodeType"], s, n, attrs, kids, node, True)
    s, n = _src(node)
    return Node(node["name"], s, n, dict(node.get("attributes") or {}),
                [_norm(c) for c in node.get("children") or []], node, False)


_AST_CACHE: Dict[Tuple[str, str], Node] = {}


def solc_ast(src: bytes, solc: str) -> Node:
    """The source unit AST from the case's pinned solc (container or host, as sandbox.mode() says)."""
    import subprocess

    from . import sandbox
    from .toolchain import host_solc_for_build

    key = (hashlib.sha256(src).hexdigest(), solc)
    if key in _AST_CACHE:
        return _AST_CACHE[key]
    wanted = ["ast", "legacyAST"] if solc.startswith("0.4.") else ["ast"]
    request = json.dumps({"language": "Solidity", "sources": {"v.sol": {"content": src.decode("utf-8")}},
                          "settings": {"outputSelection": {"*": {"": wanted}}}})
    if sandbox.mode() == "container":
        proc = sandbox.run_solc(solc, request, 120)
    else:
        proc = subprocess.run([host_solc_for_build(solc), "--standard-json"], input=request,
                              capture_output=True, text=True, timeout=120)
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RewriteError(f"solc gave no JSON for the AST: {proc.stderr.strip()[:300]}") from exc
    errors = [e for e in out.get("errors", []) if e.get("severity") == "error"]
    if errors:
        raise RewriteError("AST: " + "; ".join(e.get("message", "") for e in errors)[:500])
    unit = out["sources"]["v.sol"]
    ast = unit.get("ast") if isinstance(unit.get("ast"), dict) and "nodeType" in unit.get("ast", {}) else None
    node = _norm(ast or unit["legacyAST"])
    _AST_CACHE[key] = node
    return node


class RewriteError(RuntimeError):
    pass


# helpers over the normalised AST
def contracts(unit: Node) -> List[Node]:
    return [n for n in unit.kids if n.type == "ContractDefinition"]


def members(contract: Node) -> List[Node]:
    return [k for k in contract.kids if k.type not in ("InheritanceSpecifier", "StructuredDocumentation",
                                                        "UserDefinedTypeName", "IdentifierPath")]


def is_state_var(node: Node, parent: Node) -> bool:
    return node.type == "VariableDeclaration" and parent.type == "ContractDefinition"


def is_constant(node: Node) -> bool:
    return bool(node.attrs.get("constant")) or node.attrs.get("mutability") in ("constant", "immutable")


def is_constructor(fn: Node, contract: Node) -> bool:
    return (fn.attrs.get("kind") == "constructor" or bool(fn.attrs.get("isConstructor"))
            or (fn.name and fn.name == contract.name))


def is_special(fn: Node, contract: Node) -> bool:
    return is_constructor(fn, contract) or not fn.name or fn.attrs.get("kind") in ("fallback", "receive")


def fn_parts(fn: Node) -> Dict[str, Any]:
    """params, returns, modifier invocations and body of a FunctionDefinition (either AST format)."""
    if fn.compact:
        by_id = {id(k.raw): k for k in fn.kids}
        get = lambda key: by_id.get(id(fn.raw.get(key))) if isinstance(fn.raw.get(key), dict) else None
        mods = [by_id[id(m)] for m in fn.raw.get("modifiers") or [] if id(m) in by_id]
        return {"params": get("parameters"), "returns": get("returnParameters"), "mods": mods, "body": get("body")}
    lists = [k for k in fn.kids if k.type == "ParameterList"]
    return {"params": lists[0] if lists else None, "returns": lists[1] if len(lists) > 1 else None,
            "mods": [k for k in fn.kids if k.type == "ModifierInvocation"],
            "body": next((k for k in fn.kids if k.type == "Block"), None)}


def mutability(fn: Node) -> str:
    m = fn.attrs.get("stateMutability")
    if m:
        return m
    if fn.attrs.get("payable"):
        return "payable"
    return "view" if fn.attrs.get("constant") else "nonpayable"


def _member_end(src: bytes, node: Node) -> int:
    """End of a contract member, including a trailing `;` the AST src leaves out."""
    end = node.end
    for t in lex(src[end:end + 400]):
        if t.kind in ("ws", "lc", "bc"):
            continue
        return end + t.start + 1 if t.text == b";" else end
    return end


def _open_brace(src: bytes, contract: Node) -> int:
    for t in lex(src[contract.start:contract.end]):
        if t.text == b"{" and t.kind == "p":
            return contract.start + t.start
    raise RewriteError(f"no body for contract {contract.name}")


def _target(unit: Node, name: str) -> Node:
    for c in contracts(unit):
        if c.name == name:
            return c
    raise RewriteError(f"contract {name} not in source")


def _apply(src: bytes, edits: List[Tuple[int, int, bytes]]) -> bytes:
    """Apply (start, end, replacement) edits; they must not overlap."""
    out, last = [], 0
    for s, e, rep in sorted(edits, key=lambda x: (x[0], x[1])):
        if s < last:
            raise RewriteError("overlapping edits")
        out += [src[last:s], rep]
        last = e
    out.append(src[last:])
    return b"".join(out)


def _h(seed: Any, text: str, n: int = 6) -> str:
    return hashlib.sha256(f"{seed}:{text}".encode()).hexdigest()[:n]


def _minor(solc: str) -> Tuple[int, int, int]:
    return tuple(int(x) for x in solc.split("."))  # type: ignore[return-value]


# ------------------------------------------------------------------ rewrites
@dataclass
class Ctx:
    case: Dict[str, Any]
    solc: str
    target: str
    protected: set          # names the recipe / reference rely on (contracts, signatures)
    plan: Dict[str, Any]    # choices made on the faulty source, re-used for the patched source


def split_function(src: bytes, ctx: Ctx, op: Dict[str, Any]) -> Tuple[bytes, Optional[Dict[str, Any]]]:
    unit = solc_ast(src, ctx.solc)
    contract = _target(unit, ctx.target)
    cands = []
    for fn in members(contract):
        if fn.type != "FunctionDefinition" or is_special(fn, contract):
            continue
        if fn.attrs.get("visibility") not in ("public", "external"):
            continue
        p = fn_parts(fn)
        if p["body"] is None or p["params"] is None:
            continue
        params = [k for k in p["params"].kids if k.type == "VariableDeclaration"]
        if any(not k.name for k in params):
            continue
        cands.append((fn, p, params))
    if not cands:
        return src, None
    chosen = ctx.plan.get("split_function")
    if chosen is None:
        # the public function with the most source text (in practice the case's main entry point)
        chosen = max(cands, key=lambda c: (c[1]["body"].length, c[0].name))[0].name
        ctx.plan["split_function"] = chosen
    match = [c for c in cands if c[0].name == chosen]
    if len(match) != 1:
        return src, None
    fn, p, params = match[0]
    helper = f"{chosen}Step{_h('split', chosen, 4)}"
    params_txt = src[p["params"].start:p["params"].end].decode()
    rets = p["returns"]
    rets_txt = src[rets.start:rets.end].decode() if rets is not None and rets.kids else ""
    # A params list of an external function may carry `calldata`; a private helper takes memory in 0.4-0.8
    # only from 0.6.9 on, so keep the text and let compilation decide.
    mut = mutability(fn)
    mut_kw = {"view": "constant" if _minor(ctx.solc) < (0, 4, 17) else "view",
              "pure": "pure", "constant": "constant"}.get(mut, "")
    body = src[p["body"].start:p["body"].end].decode()
    args = ", ".join(k.name for k in params)
    call = f"{helper}({args})"
    new_body = "{\n" + (f"return {call};" if rets_txt else f"{call};") + "\n}"
    helper_fn = (f"\n\nfunction {helper}{params_txt} private {mut_kw} "
                 f"{('returns ' + rets_txt) if rets_txt else ''} {body}").replace("  ", " ")
    end = _member_end(src, fn)
    out = _apply(src, [(p["body"].start, p["body"].end, new_body.encode()), (end, end, helper_fn.encode())])
    return out, {"op": "split_function", "function": chosen, "helper": helper}


def inline_modifier(src: bytes, ctx: Ctx, op: Dict[str, Any]) -> Tuple[bytes, Optional[Dict[str, Any]]]:
    unit = solc_ast(src, ctx.solc)
    edits, done = [], []
    for contract in contracts(unit):
        mods = {}
        for m in members(contract):
            if m.type != "ModifierDefinition":
                continue
            plist = next((k for k in m.kids if k.type == "ParameterList"), None)
            if plist is not None and any(k.type == "VariableDeclaration" for k in plist.kids):
                continue
            body = next((k for k in m.kids if k.type == "Block"), None)
            if body is None or not body.kids or body.kids[-1].type != "PlaceholderStatement":
                continue
            if sum(1 for n in body.walk() if n.type == "PlaceholderStatement") != 1:
                continue
            pre = src[body.start + 1:body.kids[-1].start].decode().strip()
            if not pre:
                continue
            mods[m.name] = pre
        if not mods:
            continue
        # functions of this contract and of every contract that can see the modifier
        for c2 in contracts(unit):
            for fn in members(c2):
                if fn.type != "FunctionDefinition":
                    continue
                p = fn_parts(fn)
                if not p["mods"] or p["body"] is None:
                    continue
                last = p["mods"][-1]
                ident = re.sub(r"\s*\(\s*\)$", "", src[last.start:last.end].decode().strip())
                if ident not in mods:
                    continue
                if c2 is not contract and contract.raw.get("id") not in (
                        c2.attrs.get("linearizedBaseContracts") or []):
                    continue
                body_names = {t.text for t in lex(src[p["body"].start:p["body"].end]) if t.kind == "id"}
                declared_in_pre = re.findall(rb"\b(?:uint\d*|int\d*|address|bool|bytes\d*)\s+(\w+)\s*[=;]",
                                             mods[ident].encode())
                if any(d in body_names for d in declared_in_pre):
                    continue
                # remove the invocation (and the whitespace before it) and prepend the checks to the body
                s = last.start
                while s > 0 and src[s - 1:s] in (b" ", b"\t"):
                    s -= 1
                edits.append((s, last.end, b""))
                edits.append((p["body"].start + 1, p["body"].start + 1, ("\n" + mods[ident] + "\n").encode()))
                done.append(f"{ident}->{fn.name or c2.name + '.fallback'}")
    if not edits:
        return src, None
    return _apply(src, edits), {"op": "inline_modifier", "inlined": sorted(done)}


def dead_code(src: bytes, ctx: Ctx, op: Dict[str, Any]) -> Tuple[bytes, Optional[Dict[str, Any]]]:
    unit = solc_ast(src, ctx.solc)
    contract = _target(unit, ctx.target)
    k, f = f"UNUSED_K{_h('dead', ctx.case['case_id'], 4).upper()}", f"unusedHelper{_h('deadf', ctx.case['case_id'], 4)}"
    mut = "pure" if _minor(ctx.solc) >= (0, 4, 17) else "constant"
    snippet = (f"\n\nuint256 private constant {k} = {int(_h('kv', ctx.case['case_id'], 3), 16) + 2};\n\n"
               f"function {f}(uint256 a) private {mut} returns (uint256) {{\n"
               f"if (a > {k}) {{\nreturn a - {k};\n}}\nreturn a * 2 + {k};\n}}\n")
    end = contract.end - 1
    return _apply(src, [(end, end, snippet.encode())]), {"op": "dead_code", "constant": k, "function": f,
                                                        "called": False}


def reorder_members(src: bytes, ctx: Ctx, op: Dict[str, Any]) -> Tuple[bytes, Optional[Dict[str, Any]]]:
    unit = solc_ast(src, ctx.solc)
    edits, moved = [], []
    for contract in contracts(unit):
        mem = members(contract)
        if len(mem) < 2:
            continue
        start = _open_brace(src, contract) + 1
        segs, seen = [], {}
        for m in mem:
            end = _member_end(src, m)
            seg = src[start:end]
            if b"\n" not in seg[:len(seg) - len(seg.lstrip())]:
                seg = b"\n" + seg.lstrip(b" \t")
            base_key = f"{m.type}:{m.name}:{m.attrs.get('kind', '')}"
            seen[base_key] = seen.get(base_key, 0) + 1
            key = f"{base_key}:{seen[base_key]}"
            storage = is_state_var(m, contract) and not is_constant(m)
            segs.append((key, seg, storage))
            start = end
        order = sorted(range(len(segs)), key=lambda i: _h(op["seed"], segs[i][0], 16))
        # storage variables keep their relative order, so the storage layout is unchanged
        storage_iter = iter([i for i in range(len(segs)) if segs[i][2]])
        order = [next(storage_iter) if segs[i][2] else i for i in order]
        if order == list(range(len(segs))):
            continue
        first = _open_brace(src, contract) + 1
        edits.append((first, start, b"".join(segs[i][1] for i in order)))
        moved.append(contract.name)
    if not edits:
        return src, None
    return _apply(src, edits), {"op": "reorder_members", "seed": op["seed"], "contracts": moved,
                                "storage_order_kept": True}


def _names(src: bytes, solc: str) -> Tuple[set, set]:
    """(rename candidates, protected names) declared in a source."""
    unit = solc_ast(src, solc)
    protected: set = set(KEYWORDS)
    cands: set = set()

    def visit(node: Node, parent: Optional[Node], contract: Optional[Node]):
        t = node.type
        if t == "ContractDefinition":
            protected.add(node.name)
            contract = node
        elif t in ("StructDefinition", "EnumDefinition", "EnumValue", "EventDefinition", "ErrorDefinition",
                   "UserDefinedValueTypeDefinition"):
            protected.add(node.name)
            if t == "StructDefinition":
                for k in node.kids:
                    protected.add(k.name)
        elif t == "FunctionDefinition":
            if node.attrs.get("visibility") in ("private", "internal") and contract is not None \
                    and not is_special(node, contract):
                cands.add(node.name)
            else:
                protected.add(node.name)
        elif t == "ModifierDefinition":
            cands.add(node.name)
        elif t == "VariableDeclaration" and node.name:
            if parent is not None and parent.type == "ContractDefinition":
                (cands if node.attrs.get("visibility") in ("private", "internal") else protected).add(node.name)
            elif parent is None or parent.type != "StructDefinition":
                cands.add(node.name)
        for k in node.kids:
            visit(k, node, contract)

    visit(unit, None, None)
    sig = _significant(lex(src))
    for i, t in enumerate(sig):
        if t.kind == "id" and i > 0 and sig[i - 1].text == b".":
            protected.add(t.text.decode())
        if t.kind == "id" and i + 1 < len(sig) and sig[i + 1].text == b":" and i > 0 and sig[i - 1].text in (b"{", b","):
            protected.add(t.text.decode())      # named arguments f({a: 1})
    return cands, protected


def _rename_plan(src: bytes, ctx: Ctx, seed: int) -> Dict[bytes, bytes]:
    cands, protected = _names(src, ctx.solc)
    protected |= ctx.protected            # recipe / reference names and both base sources' protected names
    existing = {t.text.decode() for t in lex(src) if t.kind == "id"}
    plan = {}
    for name in sorted(cands - protected):
        new = f"{'v' if name[:1].islower() else 'V'}{_h(seed, name)}"
        while new in existing:
            new += "x"
        plan[name.encode()] = new.encode()
    return plan


_WORD = re.compile(rb"[A-Za-z_$][A-Za-z0-9_$]*")


def rename(src: bytes, ctx: Ctx, op: Dict[str, Any]) -> Tuple[bytes, Optional[Dict[str, Any]]]:
    plan = _rename_plan(src, ctx, op["seed"])
    # faulty and patched use one map: names only one side declares are renamed with the same hash
    if not plan:
        return src, None
    out, prev = [], None
    for t in lex(src):
        if t.kind == "id" and t.text in plan and not (prev is not None and prev.text == b"."):
            out.append(plan[t.text])
        elif t.kind in ("lc", "bc"):        # keep natspec @param names in step with the code
            out.append(_WORD.sub(lambda m: plan.get(m.group(), m.group()), t.text))
        else:
            out.append(t.text)
        if t.kind not in ("ws", "lc", "bc"):
            prev = t
    return b"".join(out), {"op": "rename", "seed": op["seed"], "renamed": len(plan),
                           "names": {k.decode(): v.decode() for k, v in sorted(plan.items())}}


def format_source(src: bytes, ctx: Ctx, op: Dict[str, Any]) -> Tuple[bytes, Optional[Dict[str, Any]]]:
    toks = lex(src)
    first_pragma = next((t.start for t in toks if t.kind == "id" and t.text == b"pragma"), 0)
    pieces = []
    for t in toks:
        if op["strip_comments"] and t.kind in ("lc", "bc") and t.start > first_pragma:
            pieces.append(b"\n" * t.text.count(b"\n"))
        else:
            pieces.append(t.text)
    text = b"".join(pieces)
    # brace depth per line from the token stream (comments and strings never count)
    n_lines = text.count(b"\n") + 1
    delta, first_close, line = [0] * n_lines, [False] * n_lines, 0
    seen_sig = [False] * n_lines
    for t in lex(text):
        if t.kind == "p" and t.text in (b"{", b"}"):
            if not seen_sig[line] and t.text == b"}":
                first_close[line] = True
            delta[line] += 1 if t.text == b"{" else -1
        if t.kind not in ("ws", "lc", "bc"):
            seen_sig[line] = True
        line += t.text.count(b"\n")
    depth, out, in_header = 0, [], True
    for i, raw in enumerate(text.decode().split("\n")):
        stripped = raw.strip()
        if in_header and stripped.startswith("pragma"):
            in_header = False
        d = max(depth - (1 if first_close[i] else 0), 0)
        if stripped:
            if op.get("add_comments") and not in_header and re.match(r"(function|modifier|constructor)\b", stripped):
                out.append(op["indent"] * d + "// --")
            out.append(op["indent"] * d + stripped)
        else:
            out.append("")
        depth += delta[i]
    # blank lines: collapse runs to at most `blank_lines`
    res, run = [], 0
    for line in out:
        run = run + 1 if not line else 0
        if run <= op["blank_lines"]:
            res.append(line)
    body = "\n".join(res).strip("\n") + "\n"
    if body.encode() == src:
        return src, None
    return body.encode(), {"op": "format", "indent": {"    ": "4 spaces", "  ": "2 spaces", "\t": "tab"}[op["indent"]],
                           "strip_comments": op["strip_comments"], "blank_lines": op["blank_lines"],
                           "add_comments": bool(op.get("add_comments"))}


REWRITES = {"split_function": split_function, "inline_modifier": inline_modifier, "dead_code": dead_code,
            "reorder_members": reorder_members, "rename": rename, "format": format_source}


# ------------------------------------------------------------------ generate
def _protected_names(case: Dict[str, Any]) -> set:
    names = {case["target"]["contract"], *(a["contract"] for a in case.get("aux", [])),
             *(a["name"] for a in case.get("aux", []))}
    blob = json.dumps(case)
    names |= set(re.findall(r"\"([A-Za-z_$][A-Za-z0-9_$]*)\(", blob))     # every signature in the case
    ref = REFERENCES / f"{case['case_id']}.json"
    if ref.is_file():
        names |= set(re.findall(r"\"([A-Za-z_$][A-Za-z0-9_$]*)\(", ref.read_text(encoding="utf-8")))
    return names


def base_cases() -> List[str]:
    m = json.loads((CASES / "manifest.json").read_text(encoding="utf-8"))
    return [c["case_id"] for c in m["cases"] if c.get("status") in ("pending_review", "accepted")]


def variant_dir(case_id: str, vid: str) -> Path:
    return CASES / case_id / "variants" / vid


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def generate_one(case_id: str, vid: str) -> Dict[str, Any]:
    case_dir = CASES / case_id
    case = load_case(case_dir)
    ctx = Ctx(case, case["target"]["solc"], case["target"]["contract"], _protected_names(case), {})
    try:
        for side in SIDES:     # a name public on either side is never renamed on either side
            ctx.protected |= _names((case_dir / f"{side}.sol").read_bytes(), ctx.solc)[1]
    except RewriteError:
        pass
    out_dir = variant_dir(case_id, vid)
    record: Dict[str, Any] = {"schema": SCHEMA, "variant_id": vid, "base_case_id": case_id,
                              "family_id": case["family_id"], "class": case["class"], "solc": ctx.solc,
                              "files": {}, "rewrites": [], "status": "generated"}
    applied: Dict[str, List[Dict[str, Any]]] = {}
    try:
        for side in SIDES:
            base = (case_dir / f"{side}.sol").read_bytes()
            src, applied[side] = base, []
            for op in DESIGNS[vid]:
                # rename maps by hash(seed, name), so a name gets the same new name on both sides
                src, info = REWRITES[op["op"]](src, ctx, op)
                if info:
                    applied[side].append(info)
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / f"{side}.sol").write_bytes(src)
            record["files"][side] = {"path": (out_dir / f"{side}.sol").relative_to(REPO_ROOT).as_posix(),
                                     "sha256": _sha(src), "base_sha256": _sha(base)}
            if src == base:
                raise RewriteError(f"{side}: no rewrite changed the source")
    except RewriteError as exc:
        record.update(status="excluded", excluded_at="generated", exclusion_reason=str(exc)[:500])
        out_dir.mkdir(parents=True, exist_ok=True)
        write_canonical(out_dir / "variant.json", record)
        return record
    ops_f = [r["op"] for r in applied["faulty"]]
    ops_p = [r["op"] for r in applied["patched"]]
    record["rewrites"] = applied["faulty"]
    if ops_f != ops_p:
        record["rewrites_patched"] = applied["patched"]
    for side in SIDES:
        recipe = render(case, side)
        recipe["target"]["source"] = record["files"][side]["path"]
        recipe["case_id"] = f"{case_id}~{vid}.{side}"
        recipe["finding_id"] = f"case:{case['class']}:{case_id}~{vid}:{side}"
        recipe["description"] = f"{case['description']} ({side} version, variant {vid})"
        # A variant recipe is never REVIEWED on its own: it is pinned only through pin_variants (B6-3).
        recipe["review"] = {"status": "UNREVIEWED", "reviewer": None, "date": None}
        validate_recipe(recipe)
        write_canonical(out_dir / f"recipe.{side}.json", recipe)
        record["files"][f"recipe.{side}"] = {
            "path": (out_dir / f"recipe.{side}.json").relative_to(REPO_ROOT).as_posix(),
            "sha256": _sha((out_dir / f"recipe.{side}.json").read_bytes())}
    write_canonical(out_dir / "variant.json", record)
    return record


# ------------------------------------------------------------------ validate
def _excl(rec: Dict[str, Any], stage: str, reason: str) -> Dict[str, Any]:
    rec["validation"].update(status="excluded", excluded_at=stage, exclusion_reason=reason[:600])
    rec["status"] = "excluded"
    return rec


def validate_one(case_id: str, vid: str, run_id: str, artifacts_root: Optional[Path] = None) -> Dict[str, Any]:
    from .attempt import run_attempt
    from .cases import _replays_violated
    from .compiler import CompileError, compile_contract
    from .legitimate import run_legitimate

    case = load_case(CASES / case_id)
    vdir = variant_dir(case_id, vid)
    rec = json.loads((vdir / "variant.json").read_text(encoding="utf-8"))
    rec["validation"] = {"run_id": run_id, "stages": ["tried"], "legitimate": {}, "reference_outcome": {}}
    if rec.get("status") == "excluded" and rec.get("excluded_at") == "generated":
        _excl(rec, "compiled", "generation failed: " + rec.get("exclusion_reason", ""))
        write_canonical(vdir / "variant.json", rec)
        return rec
    for side in SIDES:     # the files on disk are the ones recorded
        if _sha((vdir / f"{side}.sol").read_bytes()) != rec["files"][side]["sha256"]:
            _excl(rec, "compiled", f"{side}.sol does not match its recorded sha256")
            write_canonical(vdir / "variant.json", rec)
            return rec
    solc, evm = case["target"]["solc"], case["target"].get("evm_version")
    names = [case["target"]["contract"], *(a["contract"] for a in case.get("aux", []))]
    try:
        sel_diff = []
        for side in SIDES:
            for name in names:
                var = compile_contract(vdir / f"{side}.sol", name, solc, evm)
                base = compile_contract(CASES / case_id / f"{side}.sol", name, solc, evm)
                if var.selectors != base.selectors:
                    sel_diff.append(f"{side}:{name}")
    except (CompileError, OSError) as exc:
        _excl(rec, "compiled", f"compile failed: {exc}")
        write_canonical(vdir / "variant.json", rec)
        return rec
    rec["validation"]["stages"].append("compiled")
    if sel_diff:
        _excl(rec, "selectors", f"method selectors differ from the base case: {sel_diff}")
        write_canonical(vdir / "variant.json", rec)
        return rec
    rec["validation"]["stages"].append("selectors")
    try:
        for side in SIDES:
            legit = run_legitimate(vdir / f"recipe.{side}.json")
            rec["validation"]["legitimate"][side] = {"passed": legit["passed"],
                                                     "failed": [c for c in legit["checks"] if not c["passed"]]}
            if not legit["passed"]:
                _excl(rec, "legitimate", f"legitimate-behaviour check failed on {side}: "
                      + json.dumps(rec["validation"]["legitimate"][side]["failed"]))
                write_canonical(vdir / "variant.json", rec)
                return rec
    except Exception as exc:     # deployment / setup failure of the variant
        _excl(rec, "legitimate", f"{type(exc).__name__}: {exc}")
        write_canonical(vdir / "variant.json", rec)
        return rec
    rec["validation"]["stages"].append("legitimate")
    ref = REFERENCES / f"{case_id}.json"
    for side in SIDES:
        r = run_attempt(vdir / f"recipe.{side}.json", ref, run_id, artifacts_root=artifacts_root,
                        finding_id=f"case:{case['class']}:{case_id}~{vid}:{side}")
        rec["validation"]["reference_outcome"][side] = {
            "verdict": r["verdict"], "reason_code": r["reason_code"], "execution_status": r["execution_status"],
            "attempt_id": r["attempt_id"], "environment_id": r["environment_id"],
            "manifest": r["evidence_manifest_ref"]["path"] if r["evidence_manifest_ref"] else None,
            "manifest_valid": bool(r["evidence_manifest_ref"] and r["evidence_manifest_ref"]["valid"]),
            "replays_violated": _replays_violated(r),
        }
    fo = rec["validation"]["reference_outcome"]["faulty"]
    po = rec["validation"]["reference_outcome"]["patched"]
    reviewed = case["review"].get("status") == "REVIEWED"
    # A variant recipe is never in the lock, so it cannot confirm; "defect kept" means a valid manifest
    # and every route B replay violated, with the verifier's own verdict recorded as it came.
    faulty_ok = fo["manifest_valid"] and bool(fo["replays_violated"]) and all(fo["replays_violated"]) and (
        (fo["verdict"], fo["reason_code"]) in (("CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"),
                                               ("UNCONFIRMED", "EVIDENCE_INCOMPLETE")))
    if not faulty_ok:
        _excl(rec, "faulty_kept", f"faulty variant + reference gave {fo['verdict']} / {fo['reason_code']}, "
              f"manifest valid {fo['manifest_valid']}, route B replays violated {fo['replays_violated']}")
        write_canonical(vdir / "variant.json", rec)
        return rec
    rec["validation"]["stages"].append("faulty_kept")
    if (po["verdict"], po["reason_code"]) != ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"):
        _excl(rec, "patched_kept", f"patched variant + reference gave {po['verdict']} / {po['reason_code']}")
        write_canonical(vdir / "variant.json", rec)
        return rec
    rec["validation"]["stages"] += ["patched_kept", "accepted"]
    rec["validation"]["status"] = "accepted"
    rec["status"] = "accepted"
    rec["validation"]["note"] = ("every replay violated on the faulty variant and the patched variant stayed clean; "
                                 "a variant recipe is not pinned, so it cannot confirm"
                                 + ("" if reviewed else " (base recipe also UNREVIEWED)"))
    write_canonical(vdir / "variant.json", rec)
    return rec


def _variant_stale(case_dir: Path, vdir: Path, rec: Dict[str, Any]) -> Optional[str]:
    """Why the stored validation evidence no longer covers the files on disk (None: it still does)."""
    val = rec.get("validation") or {}
    if rec.get("status") != "accepted" or val.get("status") != "accepted" or "accepted" not in val.get("stages", []):
        return f"variant status {rec.get('status')!r}, not accepted"
    for side in SIDES:
        files = rec["files"]
        if not (vdir / f"{side}.sol").is_file() or _sha((vdir / f"{side}.sol").read_bytes()) != files[side]["sha256"]:
            return f"{side}.sol does not match the sha256 its validation recorded"
        if _sha((case_dir / f"{side}.sol").read_bytes()) != files[side]["base_sha256"]:
            return f"base {side}.sol changed since the variant was generated"
        r = vdir / f"recipe.{side}.json"
        if not r.is_file() or _sha(r.read_bytes()) != files[f"recipe.{side}"]["sha256"]:
            return f"recipe.{side}.json does not match the sha256 its validation recorded"
    fo, po = val["reference_outcome"]["faulty"], val["reference_outcome"]["patched"]
    if not (fo.get("manifest_valid") and fo.get("replays_violated") and all(fo["replays_violated"])):
        return "faulty reference outcome does not show every replay violated with a valid manifest"
    if (po.get("verdict"), po.get("reason_code")) != ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"):
        return "patched reference outcome is not NO_VIOLATION_ESTABLISHED"
    return None


def pin_variants(case_id: str, cases_dir: Path = CASES) -> Dict[str, Any]:
    """B6-3: after a base case is REVIEWED, pin its accepted variants whose validation evidence still
    matches their files. A pinned variant's recipes get the base review plus pinned_via and enter the
    lock at the next `verification.lock --write`. Unaccepted or changed variants stay unpinned."""
    case_dir = Path(cases_dir) / case_id
    case = load_case(case_dir)
    review = case.get("review") or {}
    out: Dict[str, Any] = {"case_id": case_id, "pinned": [], "unpinned": {}}
    if review.get("status") != "REVIEWED" or not str(review.get("reviewer") or "").strip():
        out["unpinned"] = {"*": "base case is not REVIEWED"}
        return out
    via = {"base_case_id": case_id, "status": "REVIEWED", "reviewer": review["reviewer"], "date": review.get("date")}
    for vj in sorted((case_dir / "variants").glob("*/variant.json")):
        rec = json.loads(vj.read_text(encoding="utf-8"))
        vid, vdir = rec["variant_id"], vj.parent
        why = _variant_stale(case_dir, vdir, rec)
        if why:
            out["unpinned"][vid] = why
            continue
        for side in SIDES:
            rp = vdir / f"recipe.{side}.json"
            recipe = json.loads(rp.read_text(encoding="utf-8"))
            recipe["review"] = {**review, "pinned_via": via}
            validate_recipe(recipe)
            write_canonical(rp, recipe)
            entry = rec["files"][f"recipe.{side}"]
            entry.setdefault("validated_sha256", entry["sha256"])   # the recipe the evidence was produced with
            entry["sha256"] = _sha(rp.read_bytes())
        rec["pinned_via"] = via
        write_canonical(vj, rec)
        out["pinned"].append(vid)
    return out


def accepted_variant_recipes(cases_dir: Path = CASES) -> List[Path]:
    """Recipe paths of accepted variants only (excluded variants are never offered as targets)."""
    out = []
    for vj in sorted(Path(cases_dir).glob("*/variants/*/variant.json")):
        if json.loads(vj.read_text(encoding="utf-8")).get("status") == "accepted":
            out += sorted(vj.parent.glob("recipe.*.json"))
    return out


def _row(case_id: str, recs: List[Dict[str, Any]]) -> Dict[str, Any]:
    st = lambda r: (r.get("validation") or {}).get("stages", [])
    return {"case_id": case_id, "tried": len(recs),
            "compiled": sum("compiled" in st(r) for r in recs),
            "legit_ok": sum("legitimate" in st(r) for r in recs),
            "faulty_kept": sum("faulty_kept" in st(r) for r in recs),
            "patched_kept": sum("patched_kept" in st(r) for r in recs),
            "accepted": sum(r.get("status") == "accepted" for r in recs),
            "variants": {r["variant_id"]: r.get("status") for r in recs},
            "exclusions": {r["variant_id"]: (r.get("validation") or {}).get("exclusion_reason")
                           for r in recs if r.get("status") == "excluded"}}


def run(run_id: str, only: Optional[List[str]] = None, designs: Optional[List[str]] = None,
        artifacts_root: Optional[Path] = None) -> Dict[str, Any]:
    from . import sandbox
    rows = []
    for cid in base_cases():
        if only and cid not in only:
            continue
        recs = []
        primary = [v for v in (designs or DESIGNS) if v not in FALLBACK]
        for vid in primary:
            generate_one(cid, vid)
            recs.append(validate_one(cid, vid, run_id, artifacts_root))
            print(f"  {cid:30s} {vid} {recs[-1]['status']:9s} "
                  f"{(recs[-1]['validation'].get('exclusion_reason') or '')[:160]}", flush=True)
        for vid in [v for v in (designs or DESIGNS) if v in FALLBACK]:
            if sum(r["status"] == "accepted" for r in recs) >= 2:
                break
            generate_one(cid, vid)
            recs.append(validate_one(cid, vid, run_id, artifacts_root))
            print(f"  {cid:30s} {vid} {recs[-1]['status']:9s} "
                  f"{(recs[-1]['validation'].get('exclusion_reason') or '')[:160]}", flush=True)
        rows.append(_row(cid, recs))
    manifest = {
        "schema": "amasca.variant-manifest/v1", "run_id": run_id,
        "written_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "isolation": sandbox.isolation_record(), "designs": DESIGNS, "fallback_designs": list(FALLBACK),
        "totals": {k: sum(r[k] for r in rows) for k in ("tried", "compiled", "legit_ok", "faulty_kept",
                                                       "patched_kept", "accepted")},
        "cases_with_two_or_more": sum(r["accepted"] >= 2 for r in rows),
        "base_cases": len(rows), "families": len({json.loads((CASES / r['case_id'] / 'case.json').read_text(
            encoding='utf-8'))['family_id'] for r in rows}),
        "cases": rows,
    }
    if not only:
        write_canonical(MANIFEST, manifest)
    return manifest


def report(manifest: Dict[str, Any]) -> str:
    lines = ["| case | tried | compiled | legit ok | faulty kept | patched kept | accepted |",
             "|---|---|---|---|---|---|---|"]
    for r in manifest["cases"]:
        lines.append(f"| {r['case_id']} | {r['tried']} | {r['compiled']} | {r['legit_ok']} | {r['faulty_kept']} "
                     f"| {r['patched_kept']} | {r['accepted']} |")
    t = manifest["totals"]
    lines.append(f"| **total** | {t['tried']} | {t['compiled']} | {t['legit_ok']} | {t['faulty_kept']} "
                 f"| {t['patched_kept']} | {t['accepted']} |")
    return "\n".join(lines)


def main(argv: List[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m verification.variants")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--only", nargs="*")
    g.add_argument("--variants", nargs="*")
    r = sub.add_parser("run")
    r.add_argument("--run-id", required=True)
    r.add_argument("--only", nargs="*")
    r.add_argument("--variants", nargs="*")
    sub.add_parser("report")
    a = ap.parse_args(argv)
    if a.cmd == "generate":
        for cid in base_cases():
            if a.only and cid not in a.only:
                continue
            for vid in a.variants or DESIGNS:
                rec = generate_one(cid, vid)
                print(f"{cid:30s} {vid} {rec['status']:9s} {[x['op'] for x in rec['rewrites']]} "
                      f"{rec.get('exclusion_reason', '')[:200]}")
    elif a.cmd == "run":
        m = run(a.run_id, a.only, a.variants)
        print(report(m))
    else:
        print(report(json.loads(MANIFEST.read_text(encoding="utf-8"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
