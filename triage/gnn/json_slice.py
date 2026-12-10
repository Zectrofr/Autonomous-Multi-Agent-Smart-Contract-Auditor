"""Approximate finding-centred slices from a kept Slither detector JSON (C2 input without a live Slither run).

The P4.2 scanner keeps only Slither's detector output (`results.detectors[*].elements`), not the CFG. This module
rebuilds a partial program view from that JSON and hands it to `slice_graph.build_slice`, so the graph format,
edge types and caps are the same as for a live-Slither program view:

  * nodes: every distinct `node` element any detector reported in a function (deduplicated by source offset);
    only nodes some detector mentioned are known, so a function's node set is partial;
  * control edges: consecutive known nodes of one function in source order (a linear stand-in for the CFG);
  * data edges: a node assigning a name -> later nodes of the function that mention it (build_slice); state
    variables (contract-level `variable` elements) give cross-function write -> read edges;
  * call edges: a node mentioning `name(` where `name` is a function of the view;
  * node ops / types / flags: read from the expression text by fixed patterns (no identifiers become features).

A finding gets the metadata fallback (`failed_graph`, extraction_failed) when its detector record is missing, when
it is not inside a function (contract / variable / pragma level), or when its function has no known node.
Seed lines are the build-copy lines of the finding's own node elements (the JSON's line space), never the
mapped Finding lines.
"""

from __future__ import annotations

import gzip
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from triage.gnn.slice_graph import build_slice, failed_graph

_RE = {
    "LowLevelCall": re.compile(r"\.(call|callcode|delegatecall|staticcall)\s*(\.value\(|\.gas\(|\{|\()"),
    "Send": re.compile(r"\.send\s*\("),
    "Transfer": re.compile(r"\.transfer\s*\("),
    "SolidityCall": re.compile(r"\b(require|assert|revert|keccak256|sha3|sha256|ripemd160|ecrecover|selfdestruct|"
                               r"suicide|blockhash|addmod|mulmod|gasleft)\s*\("),
    "EventCall": re.compile(r"(^|\s)emit\s"),
    "NewContract": re.compile(r"\bnew\s+[A-Za-z_]"),
    "Assignment": re.compile(r"(?<![=!<>])(\+|-|\*|/|%|\||&|\^)?=(?!=)"),
    "Binary": re.compile(r"(?<![=!<>])[+\-*/%<>](?![=])|==|!=|&&|\|\||<=|>="),
    "Condition": re.compile(r"\b(require|assert|if|while)\b"),
    "Index": re.compile(r"\["),
    "Member": re.compile(r"[A-Za-z_)\]]\.[A-Za-z_]"),
    "Return": re.compile(r"^\s*return\b"),
    "Delete": re.compile(r"\bdelete\b"),
}
_DELEGATE = re.compile(r"\.delegatecall\b")
_ENV = re.compile(r"\b(now|block\.(timestamp|number|difficulty|coinbase|gaslimit|prevrandao)|tx\.origin|"
                  r"msg\.value|blockhash)\b")
_DECL = re.compile(r"^\s*(u?int\d*|address|bool|bytes\d*|string|mapping|[A-Z]\w*\s+(memory|storage))\b")
_WORD = re.compile(r"\b([A-Za-z_]\w*)\b")
_CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
_LHS = re.compile(r"^\s*(?:[\w\[\]. ]+?\s+)?([A-Za-z_]\w*)\s*(?:\[[^=]*\])?\s*(?:\.[\w.]+)?\s*(?:\+|-|\*|/|%|\||&|\^)?=(?!=)")
_KEYWORDS = {"require", "assert", "revert", "if", "while", "return", "emit", "new", "delete", "msg", "tx", "block",
             "now", "this", "true", "false", "bool", "address", "uint256", "uint", "int", "bytes", "string",
             "memory", "storage", "mapping", "value", "sender", "call", "send", "transfer", "gas"}


def _parent(el: dict) -> dict:
    return ((el or {}).get("type_specific_fields") or {}).get("parent") or {}


def _function_key(fn_el: dict) -> Optional[str]:
    """'Contract.signature' for a function / modifier element (same shape as slice_graph keys)."""
    if fn_el.get("type") not in ("function", "modifier"):
        return None
    sig = (fn_el.get("type_specific_fields") or {}).get("signature") or fn_el.get("name")
    contract = _parent(fn_el).get("name")
    return f"{contract}.{sig}" if sig and contract else None


def _sm(el: dict) -> dict:
    return el.get("source_mapping") or {}


def node_attrs(text: str) -> dict:
    """ops / type / flags of one node from its expression text (fixed patterns only)."""
    ops = [op for op, rx in _RE.items() if rx.search(text)]
    if _DECL.search(text):
        ntype = "VARIABLE"
    elif _RE["Return"].search(text):
        ntype = "RETURN"
    elif re.match(r"^\s*(if|IF)\b", text):
        ntype = "IF"
    else:
        ntype = "EXPRESSION"
    low = "LowLevelCall" in ops
    ext = low or "Send" in ops or "Transfer" in ops
    return {"type": ntype, "ops": ops, "low_level_call": low, "external_call": ext,
            "delegatecall": bool(_DELEGATE.search(text)), "env_read": bool(_ENV.search(text))}


def program_from_json(doc: dict) -> dict:
    """Partial program view (slice_graph format) from a Slither detector JSON."""
    dets = ((doc or {}).get("results") or {}).get("detectors") or []
    state_vars: Dict[str, str] = {}          # name -> Contract.name
    funcs: Dict[str, dict] = {}              # key -> {"name", "contract", "path", "signature", "nodes": {offset: el}}

    def ensure(fn_el):
        key = _function_key(fn_el)
        if key and key not in funcs:
            funcs[key] = {"name": fn_el.get("name"), "contract": _parent(fn_el).get("name"),
                          "path": _sm(fn_el).get("filename_relative"),
                          "signature": (fn_el.get("type_specific_fields") or {}).get("signature"), "nodes": {}}
        return key

    for det in dets:
        for el in det.get("elements") or []:
            kind, parent = el.get("type"), _parent(el)
            if kind in ("function", "modifier"):
                ensure(el)
            elif kind == "variable" and parent.get("type") == "contract" and el.get("name"):
                state_vars.setdefault(el["name"], f"{parent.get('name')}.{el['name']}")
            elif kind == "node" and parent.get("type") in ("function", "modifier"):
                key = ensure(parent)
                start = _sm(el).get("start")
                if key and start is not None:
                    funcs[key]["nodes"].setdefault(start, el)
    by_name: Dict[Tuple[str, str], str] = {}
    for key, f in funcs.items():
        by_name.setdefault((f["contract"], f["name"]), key)
        by_name.setdefault(("", f["name"]), key)

    functions = {}
    for key, f in funcs.items():
        nodes = []
        for i, start in enumerate(sorted(f["nodes"])):
            el = f["nodes"][start]
            text = str(el.get("name") or "")
            attrs = node_attrs(text)
            words = {w for w in _WORD.findall(text) if w not in _KEYWORDS}
            lhs = _LHS.match(text) if "Assignment" in attrs["ops"] else None
            writes = [lhs.group(1)] if lhs else []
            reads = sorted(words - set(writes))
            calls = []
            for name in _CALL.findall(text):
                target = by_name.get((f["contract"], name)) or by_name.get(("", name))
                if target and target != key:
                    calls.append(target)
            nodes.append({"id": i, "type": attrs["type"], "ops": attrs["ops"], "lines": list(_sm(el).get("lines") or []),
                          "reads": reads, "writes": writes,
                          "state_reads": sorted(state_vars[w] for w in reads if w in state_vars),
                          "state_writes": sorted(state_vars[w] for w in writes if w in state_vars),
                          "calls": sorted(set(calls)), "external_call": attrs["external_call"],
                          "low_level_call": attrs["low_level_call"], "delegatecall": attrs["delegatecall"],
                          "unresolved_call": attrs["external_call"], "storage_alias": False,
                          "env_read": attrs["env_read"]})
        succ = [[i, i + 1] for i in range(len(nodes) - 1)]
        functions[key] = {"nodes": nodes, "succ": succ, "path": f["path"], "signature": f["signature"]}
    return {"functions": functions, "source": "slither-detector-json"}


def finding_seed(detector: dict) -> Tuple[Optional[str], List[int]]:
    """(function key, seed lines) of one detector record: its function element, else its first node's function."""
    key, lines = None, []
    for el in detector.get("elements") or []:
        if el.get("type") in ("function", "modifier") and key is None:
            key = _function_key(el)
        elif el.get("type") == "node":
            lines.extend(_sm(el).get("lines") or [])
            if key is None and _parent(el).get("type") in ("function", "modifier"):
                key = _function_key(_parent(el))
    if not lines:   # no node element: the function element's own lines (build_slice falls back to the function)
        for el in detector.get("elements") or []:
            if el.get("type") in ("function", "modifier") and _function_key(el) == key:
                lines = list(_sm(el).get("lines") or [])
    return key, sorted(set(lines))


def slice_from_detector(program: dict, detector: Optional[dict], **params) -> dict:
    if detector is None:
        return failed_graph("detector record not found in the kept Slither JSON")
    key, lines = finding_seed(detector)
    if key is None:
        return failed_graph("finding is not inside a function (contract / variable / pragma level)")
    fn = program["functions"].get(key)
    if not fn or not fn["nodes"]:
        return failed_graph("no node of the finding's function appears in the Slither JSON")
    graph = build_slice(program, key, lines, **params)
    graph["source"] = "slither-detector-json"
    return graph


def detector_index(raw_ref: str) -> Tuple[str, int]:
    """'raw/00/x.json.gz#/results/detectors/7' -> ('raw/00/x.json.gz', 7)."""
    path, _, pointer = raw_ref.partition("#")
    return path, int(pointer.rsplit("/", 1)[1])


def load_doc(path: Path) -> dict:
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)
