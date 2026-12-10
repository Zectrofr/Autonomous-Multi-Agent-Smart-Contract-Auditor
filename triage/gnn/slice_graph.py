"""Finding-centred program-slice graphs (C2 input).

Two steps:
  1. program_from_slither(slither) turns a Slither analysis into a plain "program view"
     (JSON-serialisable; no Slither objects leak further);
  2. build_slice(program, function_key, lines) cuts a backward / forward slice around the
     finding's lines and returns a typed graph.

Program view:
  {"functions": {key: {"nodes": [{"id", "type", "ops", "lines", "reads", "writes",
                                  "state_reads", "state_writes", "calls", "external_call",
                                  "low_level_call", "delegatecall", "unresolved_call",
                                  "storage_alias"}],
                       "succ": [[src_id, dst_id], ...], "path": str, "signature": str}}}

Edges are typed: control (CFG successor), data (local def -> use along CFG reachability;
state write -> state read across the included functions), call (call site -> callee entry),
each with a reverse type. Calls whose target is not in the program (external / low-level /
unimplemented) set unresolved_call; delegatecall and storage-pointer writes are flagged.
Hitting node_cap keeps the nearest nodes and sets the graph's truncated flag.
"""

from __future__ import annotations

from collections import deque
from typing import Dict, Iterable, List, Optional, Tuple

NODE_TYPES = ["ENTRY_POINT", "EXPRESSION", "VARIABLE", "RETURN", "IF", "ENDIF", "IFLOOP", "STARTLOOP",
              "ENDLOOP", "CONTINUE", "BREAK", "THROW", "PLACEHOLDER", "TRY", "CATCH", "ASSEMBLY",
              "OTHER_ENTRYPOINT", "OTHER"]
OPS = ["HighLevelCall", "LowLevelCall", "InternalCall", "InternalDynamicCall", "LibraryCall", "Send",
       "Transfer", "SolidityCall", "Assignment", "Binary", "Condition", "Index", "Member", "Return",
       "TypeConversion", "Unary", "EventCall", "NewContract", "Delete", "OTHER"]
EDGE_TYPES = ["control", "control_rev", "data", "data_rev", "call", "call_rev"]
NODE_FLAGS = ["is_seed", "external_call", "low_level_call", "delegatecall", "state_write", "state_read",
              "unresolved_call", "storage_alias", "env_read"]
GRAPH_FLAGS = ["truncated", "unresolved_call", "delegatecall", "storage_alias", "no_seed_line_match",
               "extraction_failed"]


def _node_type(raw: str) -> str:
    name = str(raw).split(".")[-1].upper().replace(" ", "").replace("_", "")
    for t in NODE_TYPES:
        if t.replace("_", "") == name:
            return t
    if name == "NEWVARIABLE":
        return "VARIABLE"
    if name == "INLINEASM":
        return "ASSEMBLY"
    return "OTHER"


def _reachable(succ: Dict[int, List[int]], start: int) -> set:
    seen, queue = set(), deque(succ.get(start, []))
    while queue:
        n = queue.popleft()
        if n not in seen:
            seen.add(n)
            queue.extend(succ.get(n, []))
    return seen


def _function_graph(fkey: str, fn: dict):
    """Global node ids are (fkey, local id). Returns nodes dict and typed edge list."""
    nodes = {(fkey, n["id"]): n for n in fn["nodes"]}
    succ: Dict[int, List[int]] = {}
    edges = []
    for a, b in fn.get("succ", []):
        succ.setdefault(a, []).append(b)
        edges.append(((fkey, a), (fkey, b), "control"))
    for n in fn["nodes"]:
        writes = set(n.get("writes", []))
        if not writes:
            continue
        for m_id in _reachable(succ, n["id"]):
            m = nodes.get((fkey, m_id))
            if m is not None and m_id != n["id"] and writes & set(m.get("reads", [])):
                edges.append(((fkey, n["id"]), (fkey, m_id), "data"))
    return nodes, edges


def build_slice(program: dict, function_key: str, lines: Iterable[int] = (), radius: int = 3,
                node_cap: int = 64, call_depth: int = 1) -> dict:
    functions = program["functions"]
    if function_key not in functions:
        raise KeyError(f"Function {function_key} is not in the program view")
    # Functions in scope: the finding's function plus callees / callers up to call_depth.
    scope, frontier = {function_key}, {function_key}
    for _ in range(call_depth):
        nxt = set()
        for f in frontier:
            for n in functions[f]["nodes"]:
                nxt.update(c for c in n.get("calls", []) if c in functions)
        for g, fn in functions.items():
            if any(c in frontier for n in fn["nodes"] for c in n.get("calls", [])):
                nxt.add(g)
        frontier = nxt - scope
        scope |= nxt

    nodes, edges = {}, []
    for f in sorted(scope):
        n, e = _function_graph(f, functions[f])
        nodes.update(n)
        edges.extend(e)
    entries = {f: (f, functions[f]["nodes"][0]["id"]) for f in scope if functions[f]["nodes"]}
    for key, n in nodes.items():
        for callee in n.get("calls", []):
            if callee in entries:
                edges.append((key, entries[callee], "call"))
    writers, readers = {}, {}
    for key, n in nodes.items():
        for v in n.get("state_writes", []):
            writers.setdefault(v, []).append(key)
        for v in n.get("state_reads", []):
            readers.setdefault(v, []).append(key)
    for v, ws in writers.items():
        for w in ws:
            for r in readers.get(v, []):
                if r != w and r[0] != w[0]:  # cross-function state flow; intra-function handled by CFG
                    edges.append((w, r, "data"))

    wanted = set(lines)
    seeds = [k for k in sorted(nodes) if k[0] == function_key and wanted & set(nodes[k].get("lines", []))]
    no_match = not seeds
    if no_match:  # fall back to the whole function, and say so
        seeds = [k for k in sorted(nodes) if k[0] == function_key]

    adj: Dict[tuple, List[tuple]] = {}
    for a, b, _ in edges:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    dist = {s: 0 for s in seeds}
    queue = deque(seeds)
    while queue:
        n = queue.popleft()
        if dist[n] >= radius:
            continue
        for m in sorted(adj.get(n, [])):
            if m not in dist:
                dist[m] = dist[n] + 1
                queue.append(m)
    ordered = sorted(dist, key=lambda k: (dist[k], k))
    kept = ordered[:node_cap]
    index = {k: i for i, k in enumerate(kept)}
    seed_set = set(seeds)

    out_nodes = []
    for k in kept:
        n = nodes[k]
        ops = {}
        for op in n.get("ops", []):
            op = op if op in OPS else "OTHER"
            ops[op] = ops.get(op, 0) + 1
        flags = {"is_seed": k in seed_set, "external_call": bool(n.get("external_call")),
                 "low_level_call": bool(n.get("low_level_call")), "delegatecall": bool(n.get("delegatecall")),
                 "state_write": bool(n.get("state_writes")), "state_read": bool(n.get("state_reads")),
                 "unresolved_call": bool(n.get("unresolved_call")) or any(c not in functions for c in n.get("calls", [])),
                 "storage_alias": bool(n.get("storage_alias")), "env_read": bool(n.get("env_read"))}
        lines_k = n.get("lines", [])
        out_nodes.append({"function": k[0], "local_id": k[1], "type": _node_type(n.get("type", "OTHER")),
                          "ops": ops, "flags": flags, "line": min(lines_k) if lines_k else None,
                          "distance": dist[k]})
    out_edges, seen_edges = [], set()
    for a, b, t in edges:
        if a in index and b in index:
            for e in ((index[a], index[b], t), (index[b], index[a], t + "_rev")):
                if e not in seen_edges:
                    seen_edges.add(e)
                    out_edges.append(list(e))
    out_edges.sort()
    gflags = {"truncated": len(ordered) > node_cap,
              "unresolved_call": any(n["flags"]["unresolved_call"] for n in out_nodes),
              "delegatecall": any(n["flags"]["delegatecall"] for n in out_nodes),
              "storage_alias": any(n["flags"]["storage_alias"] for n in out_nodes),
              "no_seed_line_match": no_match, "extraction_failed": False}
    return {"nodes": out_nodes, "edges": out_edges, "flags": gflags,
            "params": {"radius": radius, "node_cap": node_cap, "call_depth": call_depth},
            "nodes_before_cap": len(ordered), "seed_function": function_key}


def failed_graph(reason: str) -> dict:
    """Placeholder for a finding whose slice could not be extracted (metadata fallback)."""
    flags = {f: False for f in GRAPH_FLAGS}
    flags["extraction_failed"] = True
    return {"nodes": [], "edges": [], "flags": flags, "error": reason}


# ------------------------------------------------------------------ Slither adapter

def _key(function) -> str:
    contract = getattr(function, "contract_declarer", None) or getattr(function, "contract", None)
    return f"{getattr(contract, 'name', '?')}.{function.full_name}"


def program_from_slither(slither) -> dict:
    """Convert a slither.Slither analysis into a program view (one entry per declared function/modifier)."""
    functions = {}
    for contract in slither.contracts:
        for function in list(contract.functions_and_modifiers_declared):
            fkey = _key(function)
            nodes = []
            for node in function.nodes:
                ops = [type(ir).__name__ for ir in node.irs]
                internal = []
                for call in node.internal_calls:
                    target = getattr(call, "function", call)  # newer Slither wraps calls in InternalCall IR
                    if hasattr(target, "full_name") and hasattr(target, "nodes"):
                        internal.append(_key(target))
                high = list(node.high_level_calls)
                low = list(node.low_level_calls)
                delegate = any(str(getattr(c, "function_name", "")) == "delegatecall" for c in node.irs) or \
                    any("delegatecall" in str(c) for c in low)
                unresolved = bool(low) or any(not getattr(_callee(c), "is_implemented", False) for c in high)
                storage_alias = any(getattr(v, "is_storage", False) and getattr(v, "is_storage_pointer", True)
                                    for v in node.local_variables_written)
                nodes.append({
                    "id": node.node_id, "type": getattr(node.type, "name", str(node.type)), "ops": ops,
                    "lines": list(node.source_mapping.lines) if node.source_mapping else [],
                    "reads": sorted(v.name for v in node.local_variables_read if v is not None and v.name),
                    "writes": sorted(v.name for v in node.local_variables_written if v is not None and v.name),
                    "state_reads": sorted(v.canonical_name for v in node.state_variables_read),
                    "state_writes": sorted(v.canonical_name for v in node.state_variables_written),
                    "calls": internal, "external_call": bool(high), "low_level_call": bool(low),
                    "delegatecall": delegate, "unresolved_call": unresolved, "storage_alias": storage_alias})
            succ = [[node.node_id, son.node_id] for node in function.nodes for son in node.sons]
            path = function.source_mapping.filename.relative if function.source_mapping else None
            functions[fkey] = {"nodes": nodes, "succ": succ, "path": path, "signature": function.full_name}
    return {"functions": functions}


def _callee(call):
    """high_level_calls items are (contract, function) tuples in older Slither, HighLevelCall IR in newer."""
    if isinstance(call, tuple):
        return call[1]
    return getattr(call, "function", None)


def locate_function(program: dict, path: Optional[str], signature: Optional[str]) -> Optional[str]:
    """Find the program-view key for a Finding location (path + function signature within one build)."""
    if not signature:
        return None
    matches = [k for k, fn in program["functions"].items()
               if fn.get("signature") == signature and (path is None or fn.get("path") == path)]
    return matches[0] if len(matches) == 1 else None


def slice_for_finding(program: dict, finding: dict, **params) -> dict:
    loc = finding["location"]
    key = locate_function(program, loc.get("path"), loc.get("function"))
    if key is None:
        return failed_graph("function not located uniquely in the build")
    start, end = loc.get("start_line"), loc.get("end_line")
    lines = range(start, end + 1) if isinstance(start, int) and isinstance(end, int) else ()
    return build_slice(program, key, lines, **params)
