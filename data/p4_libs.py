"""P4.1b library imports: pinned OpenZeppelin releases for the compile preflight, and per-source import status.

    python -m data.p4_libs fetch --corpus C:/MajorProject/corpus     # once; writes <corpus>/libs/ + libs.json

Releases are fetched as GitHub archives at pinned commits, outside the repository; only the `contracts/`
directory is kept, under <corpus>/libs/<package>@<tag>/ (the npm package root, so an import of
`@openzeppelin/contracts/token/ERC20/ERC20.sol` reads `libs/contracts@v4.9.6/token/ERC20/ERC20.sol`).

Era rule (from the lowest version the source's first pragma admits):
    0.5.x -> 2.5.1      0.6.x -> 3.4.2      0.7.x -> 3.4.2-solc-0.7
    0.8.0-0.8.19 -> 4.9.6, else 5.0.2      0.8.20+ -> 5.0.2, else 4.9.6
"else" means: used only if every library import of the source exists in that release and not in the
first one. 0.4.x and unknown pragmas get no release. `openzeppelin-solidity/contracts/` (the pre-2.x
package name) maps to the same tree as `@openzeppelin/contracts/` for 0.5 sources only.

import_status of a source: none (no import), flattened (every imported unit is already declared in the
same text, as in sanctuary's concatenated multi-file sources; the import lines are blanked before compiling,
recorded as preprocessing "strip_imports"), resolvable (every import is a library file of the chosen
release, or a relative import whose file exists next to the source in its dataset), unresolved (anything
else, including relative imports of files that are not in the corpus).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import posixpath
import re
import shutil
import sys
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

OZ = "OpenZeppelin/openzeppelin-contracts"
OZU = "OpenZeppelin/openzeppelin-contracts-upgradeable"
# (package, tag, repository, pinned commit)
RELEASES = [
    ("contracts", "v2.5.1", OZ, "837828967a9831e4333d5fb9edefb200a357d24d"),
    ("contracts", "v3.4.2", OZ, "8e0296096449d9b1cd7c5631e917330635244c37"),
    ("contracts", "v3.4.2-solc-0.7", OZ, "04695aecbd4d17dddfd55de766d10e3805d6f42f"),
    ("contracts", "v4.9.6", OZ, "dc44c9f1a4c3b10af99492eed84f83ed244203f6"),
    ("contracts", "v5.0.2", OZ, "dbb6104ce834628e473d2173bbc9d47f81a9eec3"),
    ("contracts-upgradeable", "v3.4.2", OZU, "8be33850225087203e482bfb19a2ae27cfa7345e"),
    ("contracts-upgradeable", "v3.4.2-solc-0.7", OZU, "e0683346f70db930bd39551046b12449ea68f2dc"),
    ("contracts-upgradeable", "v4.9.6", OZU, "2d081f24cac1a867f6f73d512f2022e1fa987854"),
    ("contracts-upgradeable", "v5.0.2", OZU, "723f8cab09cdae1aca9ec9cc1cfa040c2d4b06c1"),
]
ERAS = {"0.5": ["v2.5.1"], "0.6": ["v3.4.2"], "0.7": ["v3.4.2-solc-0.7"]}
PREFIXES = {"@openzeppelin/contracts/": "contracts", "@openzeppelin/contracts-upgradeable/": "contracts-upgradeable"}
LEGACY = "openzeppelin-solidity/contracts/"
DEFAULT_LIBS = Path("C:/MajorProject/corpus/libs")

_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*.*?\*/', re.S)
_VER = re.compile(r'(\d+)\.(\d+)(?:\.(\d+))?')


def imports_of(text: str) -> List[Optional[str]]:
    """Import paths, as auditor/build_preflight.declarations reads them (None for an unparsable statement)."""
    clean = _TOKEN.sub(lambda m: " " * len(m[0]) if m[0].startswith(("//", "/*")) else m[0], text)
    masked = _TOKEN.sub(lambda m: " " * len(m[0]), clean)
    out = []
    for m in re.finditer(r'\bimport\b([^;]*);', masked):
        paths = re.findall(r'["\']([^"\']+)["\']', clean[m.start():m.end()])
        out.append(paths[0] if len(paths) == 1 else None)
    return out


def lowest_version(pragma: Optional[str]) -> Optional[Tuple[int, int, int]]:
    v = _VER.search(pragma or "")
    return (int(v[1]), int(v[2]), int(v[3] or 0)) if v else None


def eras(pragma: Optional[str]) -> List[str]:
    """Candidate release tags for a pragma, preferred first."""
    v = lowest_version(pragma)
    if not v or v[0] != 0:
        return []
    if v[1] == 8:
        return ["v5.0.2", "v4.9.6"] if v[2] >= 20 else ["v4.9.6", "v5.0.2"]
    return list(ERAS.get(f"0.{v[1]}", []))


def lib_dir(root: Path, package: str, tag: str) -> Path:
    return root / f"{package}@{tag}"


@lru_cache(maxsize=None)
def _files(root: str, package: str, tag: str) -> frozenset:
    base = lib_dir(Path(root), package, tag)
    if not base.is_dir():
        return frozenset()
    return frozenset(p.relative_to(base).as_posix() for p in base.rglob("*.sol"))


def split_library(imported: str, tag: str) -> Optional[Tuple[str, str]]:
    """(package, path inside it) when the import names a library prefix usable with this release."""
    for prefix, package in PREFIXES.items():
        if imported.startswith(prefix):
            return package, imported[len(prefix):]
    if imported.startswith(LEGACY) and tag == "v2.5.1":
        return "contracts", imported[len(LEGACY):]
    return None


def choose_release(pragma: Optional[str], imports: Iterable[str], root: Path = DEFAULT_LIBS) -> Optional[str]:
    """First candidate release in which every library import exists; None if none does."""
    libs = [i for i in imports if i and not i.startswith(("./", "../"))]
    if not libs:
        return None
    for tag in eras(pragma):
        ok = True
        for i in libs:
            pp = split_library(i, tag)
            if not pp or pp[1] not in _files(str(root), pp[0], tag):
                ok = False
                break
        if ok:
            return tag
    return None


def remappings(tag: str, root: Path = DEFAULT_LIBS) -> List[str]:
    """Remapping lines equivalent to how the preflight resolves library imports for this release."""
    out = [f"{prefix}={lib_dir(root, pkg, tag).as_posix()}/" for prefix, pkg in PREFIXES.items()]
    if tag == "v2.5.1":
        out.append(f"{LEGACY}={lib_dir(root, 'contracts', tag).as_posix()}/")
    return out


def make_resolver(root: Path = DEFAULT_LIBS):
    """Library resolver for auditor.build_preflight.run_preflight: (pragma text, imports) -> release tag
    or None, and (tag, import path) -> file bytes or None."""
    root = Path(root)

    def choose(pragma: Optional[str], imports: List[str]) -> Optional[str]:
        return choose_release(pragma, imports, root)

    def read(tag: str, imported: str) -> Optional[bytes]:
        pp = split_library(imported, tag)
        if not pp or pp[1] not in _files(str(root), pp[0], tag):
            return None
        return (lib_dir(root, pp[0], tag) / pp[1]).read_bytes()

    return {"choose": choose, "read": read, "remappings": lambda tag: remappings(tag, root)}


_DECL = re.compile(r'\b(?:contract|interface|library)\s+([A-Za-z_$][A-Za-z0-9_$]*)')
_IMPORT_STMT = re.compile(r'\bimport\b[^;]*;')


def declared_units(text: str) -> set:
    """Names declared as contract / interface / library (comments and string contents ignored)."""
    clean = _TOKEN.sub(lambda m: " " * len(m[0]), text)
    return set(_DECL.findall(clean))


def flattened(imps: List[Optional[str]], declared: Iterable[str]) -> bool:
    """A flattened bundle: every import names a file whose unit (file name without .sol) is declared in the
    same text, so the imported code is already present."""
    declared = set(declared)
    return bool(imps) and all(i and i.rsplit("/", 1)[-1].rsplit(".", 1)[0] in declared for i in imps)


def strip_imports(text: str) -> str:
    """Blank every import statement (same length, newlines kept, so line numbers do not move). Applied only
    to `flattened` sources, at build time; the index keeps the hashes of the original text."""
    clean = _TOKEN.sub(lambda m: " " * len(m[0]) if m[0].startswith(("//", "/*")) else m[0], text)
    masked = _TOKEN.sub(lambda m: " " * len(m[0]), clean)
    out = list(text)
    for m in _IMPORT_STMT.finditer(masked):
        for k in range(m.start(), m.end()):
            if out[k] not in "\r\n":
                out[k] = " "
    return "".join(out)


_SPDX = re.compile(r'SPDX-License-Identifier:')


def dedupe_spdx(text: str) -> str:
    """Blank every SPDX-License-Identifier marker after the first (a concatenated bundle keeps one per file,
    which solc >= 0.6.8 rejects). Same length; only comment text changes."""
    marks = list(_SPDX.finditer(text))
    out = list(text)
    for m in marks[1:]:
        out[m.start():m.end()] = " " * (m.end() - m.start())
    return "".join(out)


def preprocess(text: str, steps: Optional[str]) -> str:
    """Apply a recorded preprocessing value (see p4_corpus.PREPROCESSING) to the original text."""
    if not steps:
        return text
    for step in steps.split("+"):
        text = _steps()[step](text)
    return text


def _steps():
    return {"strip_imports": strip_imports, "dedupe_spdx": dedupe_spdx, "dedupe_pragmas": dedupe_pragmas,
            "reorder_units": reorder_units}


def import_status(text: str, pragma: Optional[str], sibling_exists, root: Path = DEFAULT_LIBS) -> str:
    """none / flattened / resolvable / unresolved (see module docstring). sibling_exists(rel_path) says
    whether a relative import resolves to a file next to the source in its dataset."""
    return import_status_from(imports_of(text), pragma, sibling_exists, root, declared_units(text))


def import_status_from(imps: List[Optional[str]], pragma: Optional[str], sibling_exists,
                       root: Path = DEFAULT_LIBS, declared: Iterable[str] = ()) -> str:
    if not imps:
        return "none"
    if any(i is None for i in imps):
        return "unresolved"
    if flattened(imps, declared):      # checked first: adding a library copy would declare units twice
        return "flattened"
    rel = [i for i in imps if i.startswith(("./", "../"))]
    if any(not sibling_exists(i) for i in rel):
        return "unresolved"
    if len(rel) < len(imps) and choose_release(pragma, imps, root) is None:
        return "unresolved"
    return "resolvable"


def fetch(corpus: Path) -> Dict:
    from data.p4_download import _get, _sha256
    root = corpus / "libs"
    arch = corpus / "raw" / "libs"
    recs = []
    for package, tag, repo, commit in RELEASES:
        url = f"https://codeload.github.com/{repo}/zip/{commit}"
        z = arch / f"{package}@{tag}.zip"
        r = _get(url, z)
        rec = {"package": f"@openzeppelin/{package}", "tag": tag, "repo": repo, "commit": commit, "url": url,
               "license": "MIT", "status": r["status"]}
        if r["status"] == "ok":
            dest = lib_dir(root, package, tag)
            if dest.exists():
                shutil.rmtree(dest)
            with zipfile.ZipFile(z) as zf:
                for name in zf.namelist():
                    parts = name.split("/", 2)          # <repo>-<commit>/contracts/...
                    if len(parts) == 3 and parts[1] == "contracts" and parts[2] and not name.endswith("/"):
                        out = dest / parts[2]
                        out.parent.mkdir(parents=True, exist_ok=True)
                        out.write_bytes(zf.read(name))
            rec.update(zip_sha256=_sha256(z), sol_files=sum(1 for _ in dest.rglob("*.sol")),
                       path=dest.relative_to(corpus).as_posix())
        else:
            rec["error"] = r.get("error")
        recs.append(rec)
        print(package, tag, rec["status"], rec.get("sol_files"), flush=True)
    doc = {"schema": "amasca.p4-libs/v1", "download_date": _dt.date.today().isoformat(), "releases": recs,
           "era_rule": __doc__.split("Era rule")[1].split("import_status")[0].strip()}
    (corpus / "libs.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    pfile = corpus / "provenance.json"
    if pfile.is_file():
        prov = json.loads(pfile.read_text(encoding="utf-8"))
        prov["libraries"] = doc
        pfile.write_text(json.dumps(prov, indent=1), encoding="utf-8")
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m data.p4_libs")
    ap.add_argument("step", choices=("fetch",))
    ap.add_argument("--corpus", type=Path, default=Path("C:/MajorProject/corpus"))
    a = ap.parse_args(argv)
    doc = fetch(a.corpus)
    return 1 if any(r["status"] != "ok" for r in doc["releases"]) else 0


if __name__ == "__main__":
    sys.exit(main())


# ------------------------------------------------------------------ reorder_units / dedupe_pragmas
_UNIT = re.compile(r'\b(?:abstract\s+)?(contract|interface|library)\s+([A-Za-z_$][A-Za-z0-9_$]*)')
_IDENT = re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*')


def _mask(text: str) -> str:
    """Comments and string contents blanked (same length), so braces / keywords in them do not count."""
    return _TOKEN.sub(lambda m: " " * len(m[0]) if m[0].startswith(("//", "/*")) else
                      m[0][0] + " " * (len(m[0]) - 2) + m[0][-1], text)


def _top_units(masked: str) -> List[Dict]:
    """Top-level contract / interface / library blocks: name, kind, decl / body spans, base names."""
    units, depth, i, n = [], 0, 0, len(masked)
    while i < n:
        c = masked[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth = max(0, depth - 1)
        elif depth == 0 and (c.isalpha()) and (i == 0 or not (masked[i - 1].isalnum() or masked[i - 1] in "_$")):
            m = _UNIT.match(masked, i)
            if m:
                brace = masked.find("{", m.end())
                if brace < 0:
                    break
                head = masked[m.end():brace]
                bases = []
                hm = re.match(r'\s*is\b(.*)$', head, re.S)
                if hm:
                    part, lvl, cur = hm[1], 0, ""
                    for ch in part + ",":
                        if ch == "(":
                            lvl += 1
                        elif ch == ")":
                            lvl -= 1
                        if ch == "," and lvl == 0:
                            ids = _IDENT.findall(cur)
                            if ids:
                                bases.append(ids[-1])
                            cur = ""
                        elif lvl == 0 and ch != ")":
                            cur += ch
                d, j = 1, brace + 1
                while j < n and d:
                    if masked[j] == "{":
                        d += 1
                    elif masked[j] == "}":
                        d -= 1
                    j += 1
                if d:
                    break                      # unbalanced: leave the text alone
                units.append({"kind": m[1], "name": m[2], "start": i, "end": j, "body": (brace, j),
                              "bases": bases})
                i = j
                continue
        i += 1
    return units


def _line_starts(text: str) -> List[int]:
    out = [0]
    for k, ch in enumerate(text):
        if ch == "\n":
            out.append(k + 1)
    return out


def reorder_units_map(text: str) -> Tuple[str, List[Tuple[int, int, int]]]:
    """Reorder top-level contract / interface / library blocks so every base precedes its derived
    contracts and, where no cycle prevents it, every used unit precedes its users (original order
    otherwise). Everything else at file level (pragmas, blanked imports, file-level types / functions /
    constants) stays first, in its original order. Blocks are whole lines (a unit's leading comments move
    with it); units sharing a line move together. Returns (text, line map); the line map is a list of
    (build first line, original first line, line count), 1-based, so a build location maps back to the
    original text. Text whose units are already in order is returned unchanged."""
    masked = _mask(text)
    units = _top_units(masked)
    if len(units) < 2:
        return text, [(1, 1, text.count("\n") + 1)]
    starts = _line_starts(text)
    import bisect

    def line_of(pos):
        return bisect.bisect_right(starts, pos) - 1

    # block = whole lines from the line after the previous top-level code to the unit's last line
    blocks: List[Dict] = []
    prev_end = 0
    for u in units:
        k = u["start"] - 1
        while k >= prev_end and masked[k].isspace():
            k -= 1
        if k >= prev_end:
            first = line_of(k) + 1
        elif prev_end > 0:
            first = line_of(prev_end - 1) + 1
        else:
            first = 0
        first = min(first, line_of(u["start"]))
        last = line_of(u["end"] - 1)
        if blocks and first <= blocks[-1]["last"]:
            b = blocks[-1]
            b["last"] = max(b["last"], last)
            b["units"].append(u)
        else:
            blocks.append({"first": first, "last": last, "units": [u]})
        prev_end = u["end"]
    name_block: Dict[str, int] = {}
    for bi, b in enumerate(blocks):
        for u in b["units"]:
            name_block.setdefault(u["name"], bi)
    hard: List[List[int]] = []
    soft: List[List[int]] = []
    for bi, b in enumerate(blocks):
        h, s = [], []
        for u in b["units"]:
            for base in u["bases"]:
                t = name_block.get(base)
                if t is not None and t != bi and t not in h:
                    h.append(t)
            for ident in _IDENT.findall(masked[u["body"][0]:u["body"][1]]):
                t = name_block.get(ident)
                if t is not None and t != bi and t not in h and t not in s:
                    s.append(t)
        hard.append(h)
        soft.append(s)
    closure: Dict[int, set] = {}

    def hard_closure(bi, seen=()):
        if bi not in closure:
            out = {bi}
            for t in hard[bi]:
                if t not in seen:
                    out |= hard_closure(t, seen + (bi,))
            closure[bi] = out
        return closure[bi]

    order: List[int] = []
    state: Dict[int, int] = {}                 # 1 in progress, 2 done

    def visit(bi):
        state[bi] = 1
        for t in hard[bi]:
            if t not in state:
                visit(t)
        for t in soft[bi]:
            if t not in state and not any(state.get(x) == 1 for x in hard_closure(t)):
                visit(t)
        state[bi] = 2
        order.append(bi)

    import sys as _sys
    old = _sys.getrecursionlimit()
    _sys.setrecursionlimit(max(old, 4 * len(blocks) + 100))
    try:
        for bi in range(len(blocks)):
            if bi not in state:
                visit(bi)
    finally:
        _sys.setrecursionlimit(old)
    if order == list(range(len(blocks))):
        return text, [(1, 1, text.count("\n") + 1)]
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    in_block = set()
    for b in blocks:
        in_block.update(range(b["first"], b["last"] + 1))
    out: List[str] = []
    lmap: List[Tuple[int, int, int]] = []

    def emit(first, count):
        if count <= 0:
            return
        build_first = len(out) + 1
        if lmap and lmap[-1][1] + lmap[-1][2] == first + 1 and lmap[-1][0] + lmap[-1][2] == build_first:
            lmap[-1] = (lmap[-1][0], lmap[-1][1], lmap[-1][2] + count)
        else:
            lmap.append((build_first, first + 1, count))
        out.extend(lines[first:first + count])

    k = 0
    while k < len(lines):                      # file-level text outside the blocks, original order
        if k in in_block:
            k += 1
            continue
        j = k
        while j < len(lines) and j not in in_block:
            j += 1
        emit(k, j - k)
        k = j
    for bi in order:
        b = blocks[bi]
        emit(b["first"], b["last"] - b["first"] + 1)
    return "".join(out), lmap


def reorder_units(text: str) -> str:
    return reorder_units_map(text)[0]


def map_line(lmap: List[Tuple[int, int, int]], build_line: int) -> Optional[int]:
    """Original line of a build-copy line, from reorder_units_map's line map (None if outside)."""
    for b0, o0, cnt in lmap:
        if b0 <= build_line < b0 + cnt:
            return o0 + build_line - b0
    return None


_PRAGMA_STMT = re.compile(r"""\bpragma\s+(experimental|abicoder)\s+([A-Za-z0-9_]+|"[^"\n]*"|'[^'\n]*')\s*;""")


def dedupe_pragmas(text: str) -> str:
    """Blank repeated `pragma experimental X;` lines (same feature) and every ABI coder selection after the
    first (`pragma abicoder ...;` or `pragma experimental ABIEncoderV2;`): a concatenated bundle keeps one
    per file, which solc rejects. Keeps the first of each; same length."""
    masked = _mask(text)
    out = list(text)
    seen = set()
    for m in _PRAGMA_STMT.finditer(masked):
        kind = m[1]
        value = text[m.start(2):m.end(2)].strip("\"'")      # quoted values are masked; read the original
        key = "abicoder" if kind == "abicoder" or value == "ABIEncoderV2" else f"experimental:{value}"
        if key in seen:
            for k in range(m.start(), m.end()):
                out[k] = " "
        seen.add(key)
    return "".join(out)


def preprocess_map(text: str, steps: Optional[str]) -> Tuple[str, List[Tuple[int, int, int]]]:
    """preprocess() plus the line map back to the original text (only reorder_units moves lines)."""
    lmap = [(1, 1, text.count("\n") + 1)]
    for step in (steps or "").split("+") if steps else []:
        if step == "reorder_units":
            text, lmap = reorder_units_map(text)
        else:
            text = _steps()[step](text)
    return text, lmap
