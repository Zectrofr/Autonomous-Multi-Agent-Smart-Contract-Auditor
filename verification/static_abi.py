"""Static (source-only) ABI approximation for the generator's cheap fillability check.

No compiler, no chain: the source text is parsed for one contract (plus the parents it inherits from in the same
file) into ABI-like entries - public/external functions, getters of public state variables, the constructor and
payable receive/fallback - so verification.generate's own slot-inference rules (infer_reentrancy, infer_access,
constructor defaults, control patch) can run unchanged on a StaticArtifact. It is a pre-filter only: the full
generator still compiles with the pinned scan compiler and runs the legitimate check, and a contract that passes
here may still be skipped there (recorded with its reason).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

ELEMENTARY = re.compile(r"^(address|bool|string|bytes\d*|u?int\d*|byte|fixed\S*|ufixed\S*)$")
LOCATIONS = {"memory", "storage", "calldata"}
STATE_SKIP = ("event ", "using ", "error ", "function ", "modifier ", "struct ", "enum ", "pragma ", "import ",
              "type ", "constructor", "fallback", "receive")
UNIT_RE = re.compile(r"\b(contract|interface|library)\s+([A-Za-z_]\w*)([^{;]*)\{", re.S)


class StaticParseError(Exception):
    pass


@dataclass
class StaticArtifact:
    contract: str
    abi: List[Dict[str, Any]] = field(default_factory=list)


def strip_comments_and_strings(text: str) -> str:
    """Remove comments and string-literal contents (kept as empty quotes) so braces/parens can be matched."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif c == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            out.append(" ")
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(c + c)
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _match(text: str, i: int, open_c: str, close_c: str) -> int:
    depth = 0
    for j in range(i, len(text)):
        if text[j] == open_c:
            depth += 1
        elif text[j] == close_c:
            depth -= 1
            if depth == 0:
                return j
    raise StaticParseError(f"unbalanced {open_c}{close_c}")


def _split_top(s: str, sep: str = ",") -> List[str]:
    parts, depth, cur = [], 0, []
    for c in s:
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        if c == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
    if "".join(cur).strip():
        parts.append("".join(cur))
    return parts


@dataclass
class Unit:
    kind: str
    name: str
    parents: List[str]
    body: str


def units(clean: str) -> Dict[str, Unit]:
    out: Dict[str, Unit] = {}
    for m in UNIT_RE.finditer(clean):
        open_i = m.end() - 1
        try:
            close_i = _match(clean, open_i, "{", "}")
        except StaticParseError:
            continue
        inherit = m.group(3)
        parents = []
        im = re.search(r"\bis\b(.*)$", inherit, re.S)
        if im:
            for p in _split_top(im.group(1)):
                pm = re.match(r"\s*([A-Za-z_][\w.]*)", p)
                if pm:
                    parents.append(pm.group(1).split(".")[-1])
        out.setdefault(m.group(2), Unit(m.group(1), m.group(2), parents, clean[open_i + 1:close_i]))
    return out


def _enums_structs(clean: str) -> Tuple[set, set]:
    return (set(re.findall(r"\benum\s+([A-Za-z_]\w*)", clean)),
            set(re.findall(r"\bstruct\s+([A-Za-z_]\w*)", clean)))


class _Types:
    def __init__(self, unit_names: set, enums: set, structs: set):
        self.units, self.enums, self.structs = unit_names, enums, structs

    def norm(self, t: str) -> str:
        t = t.strip()
        suffix = ""
        m = re.match(r"^(.*?)((\[\d*\])*)$", t.replace(" ", ""))
        if m and m.group(2):
            t, suffix = m.group(1), m.group(2)
        base = t.split(".")[-1]
        if base == "uint":
            base = "uint256"
        elif base == "int":
            base = "int256"
        elif base == "byte":
            base = "bytes1"
        elif base.startswith("addresspayable") or base == "address":
            base = "address"
        elif ELEMENTARY.match(base):
            pass
        elif base in self.units:
            base = "address"
        elif base in self.enums:
            base = "uint8"
        elif base in self.structs:
            base = "tuple"
        elif base.startswith("mapping"):
            base = "mapping"
        else:
            base = "tuple"           # unknown user type: never matches an elementary slot
        return base + suffix

    def param(self, p: str) -> Optional[str]:
        toks = [x for x in re.split(r"\s+", p.strip()) if x]
        if not toks:
            return None
        if toks[0] == "address" and len(toks) > 1 and toks[1] == "payable":
            toks = ["address"] + toks[2:]
        toks = [x for x in toks if x not in LOCATIONS and x not in ("indexed",)]
        return self.norm(toks[0])

    def params(self, s: str) -> List[str]:
        return [t for t in (self.param(p) for p in _split_top(s)) if t is not None]


def _members(body: str) -> List[Tuple[str, Optional[str]]]:
    """Top-level members of a unit body: (header, block-or-None)."""
    out, i, n, start = [], 0, len(body), 0
    while i < n:
        c = body[i]
        if c == ";":
            out.append((body[start:i].strip(), None))
            start = i + 1
        elif c == "{":
            close = _match(body, i, "{", "}")
            out.append((body[start:i].strip(), body[i + 1:close]))
            i = close
            start = i + 1
        elif c == "(":
            i = _match(body, i, "(", ")")
        i += 1
    return [(h, b) for h, b in out if h]


def _function_entry(header: str, types: _Types, unit_name: str, unit_kind: str) -> Optional[Dict[str, Any]]:
    h = " ".join(header.split())
    kind = None
    name = None
    m = re.match(r"^(function\s+([A-Za-z_]\w*)?|constructor|receive|fallback)\s*\(", h)
    if not m:
        return None
    word = m.group(1)
    if word.startswith("function"):
        name = m.group(2)
        if name is None:
            kind = "fallback"                            # 0.4/0.5: function() payable
        elif name == unit_name:
            kind = "constructor"                         # 0.4: constructor named like the contract
        else:
            kind = "function"
    else:
        kind = word
    p_open = h.index("(", m.start(1))
    p_close = _match(h, p_open, "(", ")")
    inputs = types.params(h[p_open + 1:p_close])
    rest = h[p_close + 1:]
    outputs: List[str] = []
    rm = re.search(r"\breturns\s*\(", rest)
    if rm:
        r_open = rest.index("(", rm.start())
        r_close = _match(rest, r_open, "(", ")")
        outputs = types.params(rest[r_open + 1:r_close])
        rest = rest[:rm.start()]
    words = set(re.findall(r"[A-Za-z_]\w*", rest))
    if kind == "function":
        if "private" in words or "internal" in words:
            return None
        if unit_kind == "library":
            return None
    mut = "payable" if "payable" in words else ("view" if words & {"view", "pure", "constant"} else "nonpayable")
    e: Dict[str, Any] = {"type": kind, "inputs": [{"type": t} for t in inputs], "stateMutability": mut}
    if kind == "function":
        e["name"] = name
        e["outputs"] = [{"type": t} for t in outputs]
    return e


def _getter_entry(header: str, types: _Types) -> Optional[Dict[str, Any]]:
    h = " ".join(header.split())
    if h.startswith(STATE_SKIP) or not re.search(r"\bpublic\b", h):
        return None
    decl = re.split(r"=(?!>)", h, maxsplit=1)[0].strip()
    if decl.startswith("mapping"):
        m_open = decl.index("(")
        m_close = _match(decl, m_open, "(", ")")
        name_part = decl[m_close + 1:]
        inputs: List[str] = []
        t = decl[:m_close + 1]
        while t.replace(" ", "").startswith("mapping("):
            inner = t[t.index("(") + 1:_match(t, t.index("("), "(", ")")]
            k, v = inner.split("=>", 1)
            inputs.append(types.norm(k.strip().split()[0]))
            t = v.strip()
        value = t
    else:
        toks = decl.split()
        if toks[:2] == ["address", "payable"]:
            toks = ["address"] + toks[2:]
        value, name_part, inputs = toks[0], " ".join(toks[1:]), []
    names = [w for w in re.findall(r"[A-Za-z_]\w*", name_part)
             if w not in ("public", "constant", "immutable", "override", "internal", "private")]
    if not names:
        return None
    vt = types.norm(value.strip().split()[0]) if value.strip() else "tuple"
    while vt.endswith("]"):
        inputs.append("uint256")
        vt = vt[:vt.rindex("[")]
    return {"type": "function", "name": names[-1], "inputs": [{"type": t} for t in inputs],
            "outputs": [{"type": vt}], "stateMutability": "view"}


def static_artifact(source_text: str, contract: str) -> StaticArtifact:
    """ABI-like entries for `contract` (own members first, then inherited, C3-ish: parents right to left)."""
    clean = strip_comments_and_strings(source_text)
    us = units(clean)
    if contract not in us:
        raise StaticParseError(f"contract {contract} not found")
    enums, structs = _enums_structs(clean)
    types = _Types(set(us), enums, structs)
    order: List[str] = []

    def visit(name: str) -> None:
        if name in order or name not in us:
            return
        order.append(name)
        for p in reversed(us[name].parents):
            visit(p)
    visit(contract)
    abi: List[Dict[str, Any]] = []
    seen = set()
    for uname in order:
        u = us[uname]
        for header, _block in _members(u.body):
            e = _function_entry(header, types, uname, u.kind) or _getter_entry(header, types)
            if e is None:
                continue
            if e["type"] == "constructor":
                if uname != contract:
                    continue
                key = ("constructor",)
            elif e["type"] in ("receive", "fallback"):
                key = (e["type"],)
            else:
                key = ("function", e["name"], tuple(i["type"] for i in e["inputs"]))
            if key in seen:
                continue
            seen.add(key)
            abi.append(e)
    return StaticArtifact(contract=contract, abi=abi)
