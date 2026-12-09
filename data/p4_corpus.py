"""P4.1 corpus: inventory, near-duplicate families, frozen family splits, scan set and pilot selection.

Corpus data lives outside the repository (default C:/MajorProject/corpus); only ids, hashes and counts are
committed (data/splits/). Steps:

    python -m data.p4_corpus index     --corpus DIR      # needs pyarrow for the parquet sources
    python -m data.p4_corpus families  --corpus DIR
    python -m data.p4_corpus splits    --corpus DIR
    python -m data.p4_corpus scanset   --corpus DIR
    python -m data.p4_corpus pilot     --corpus DIR --run-id ID   # export + select 2,000 TRAIN sources

Definitions (stated in docs/member1/p4-corpus-handoff.md):
  raw sha256         sha256 of the source text as UTF-8 bytes, exactly as stored in the dataset
  normalised text    comments removed (string literals kept), every whitespace run collapsed to one space
  normalised sha256  sha256 of the normalised text; one inventory record per unique normalised sha256
  tokens             identifiers / keywords kept, string literals -> STR, numbers -> NUM, operators kept
  family             representative-based: sources in sorted id order; a source joins the family whose
                     representative (its first member by sorted id) has MinHash-estimated Jaccard >= 0.8 over
                     5-token shingles (128 permutations, LSH 16 bands x 8 rows over representatives only);
                     no chaining through other members. Otherwise it starts a new family as its representative.
  import_status      none / resolvable / unresolved (data/p4_libs.py: pinned OpenZeppelin releases, or a
                     relative import of a file next to the source in its dataset)
  split              family-level, seeded, within family-size strata (1, 2-5, 6-50, 51-1000, >1000 sources):
                     families containing a SmartBugs Curated or verification/cases source are TEST (SolidiFI
                     families are assigned like the rest since P4.3b: SolidiFI is a train / validation label source);
                     inside each stratum the rest in seeded order (>1000: largest first), each into the split
                     furthest below its 70/15/15 target by the stratum's source count
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[1]
SPLITS_DIR = REPO / "data" / "splits"
SCAN_SET_PATH = SPLITS_DIR / "p4-scan-set.json.gz"
SEED = 20261209
JACCARD = 0.8
SHINGLE = 5
NUM_PERM = 128
BANDS, ROWS = 16, 8
FORCED_TEST = ("smartbugs-curated", "amasca-cases")   # P4.3b: SolidiFI no longer forced (benchmark training labels)
SIZE_BUCKETS = ((100, "lt100"), (300, "100-299"), (1000, "300-999"), (3000, "1000-2999"))
FAMILY_CAP = 3
SANCTUARY_ORDER = ("ethereum", "bsc", "polygon", "avalanche", "arbitrum", "fantom", "optimism")
SCAN_TARGET = 100_000
PILOT_SIZE = 2_000

# ------------------------------------------------------------------ normalisation
_LEX = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?(?:\*/|$)', re.S)
_TOK = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|0x[0-9A-Fa-f]+|\d[\d_]*(?:\.\d+)?(?:e\d+)?'
                  r'|[A-Za-z_$][A-Za-z0-9_$]*|\S')
_PRAGMA = re.compile(r'\bpragma\s+solidity\s+([^;]+);')
_VER = re.compile(r'(\d+)\.(\d+)(?:\.(\d+))?')


def strip_comments(text: str) -> str:
    return _LEX.sub(lambda m: m[0] if m[0][0] in "\"'" else " ", text)


def normalise(text: str) -> str:
    return " ".join(strip_comments(text).split())


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def tokens(normalised: str) -> List[str]:
    out = []
    for t in _TOK.findall(normalised):
        if t[0] in "\"'":
            out.append("STR")
        elif t[0].isdigit():
            out.append("NUM")
        else:
            out.append(t)
    return out


def pragma_info(text: str) -> Tuple[Optional[str], Optional[str]]:
    """(raw pragma constraint text, solc major like '0.8') from the first pragma solidity line."""
    m = _PRAGMA.search(strip_comments(text))
    if not m:
        return None, None
    constraint = " ".join(m[1].split())
    v = _VER.search(constraint)
    return constraint, (f"{v[1]}.{v[2]}" if v else None)


def major_from_compiler(compiler_version: Optional[str]) -> Optional[str]:
    v = _VER.search(compiler_version or "")
    return f"{v[1]}.{v[2]}" if v else None


def size_bucket(lines: int) -> str:
    for bound, name in SIZE_BUCKETS:
        if lines < bound:
            return name
    return "ge3000"


# ------------------------------------------------------------------ MinHash (exact integer arithmetic)
_P = 4294967311                                   # prime > 2**32
_rng = hashlib.sha256(b"amasca-p4-minhash").digest()


def _params() -> Tuple[List[int], List[int]]:
    a, b, i = [], [], 0
    while len(a) < NUM_PERM:
        h = hashlib.sha256(_rng + i.to_bytes(4, "big")).digest()
        a.append(int.from_bytes(h[:4], "big") or 1)
        b.append(int.from_bytes(h[4:8], "big"))
        i += 1
    return a, b


_A, _B = _params()


def shingle_hashes(toks: List[str]) -> List[int]:
    if len(toks) < SHINGLE:
        grams = [" ".join(toks)] if toks else []
    else:
        grams = {" ".join(toks[i:i + SHINGLE]) for i in range(len(toks) - SHINGLE + 1)}
    return sorted({int.from_bytes(hashlib.blake2b(g.encode(), digest_size=4).digest(), "big") for g in grams})


def minhash(hashes: List[int]) -> Tuple[int, ...]:
    """128 values of min((a*h + b) mod P). a, h < 2**32, so a*h + b < 2**64: exact in numpy uint64."""
    if not hashes:
        return tuple([_P] * NUM_PERM)
    try:
        import numpy as np
        h = np.asarray(hashes, dtype=np.uint64)
        a = np.asarray(_A, dtype=np.uint64)[:, None]
        b = np.asarray(_B, dtype=np.uint64)[:, None]
        return tuple(int(x) for x in ((a * h + b) % np.uint64(_P)).min(axis=1))
    except ImportError:
        return tuple(min((a * x + b) % _P for x in hashes) for a, b in zip(_A, _B))


def jaccard_estimate(m1, m2) -> float:
    return sum(1 for x, y in zip(m1, m2) if x == y) / NUM_PERM


def describe(text: str, compiler_version: Optional[str] = None) -> Dict:
    """Everything the inventory needs from one source text."""
    from data.p4_libs import imports_of, declared_units
    norm = normalise(text)
    constraint, major = pragma_info(text)
    return {"imports": imports_of(text), "declared": sorted(declared_units(text)), "raw_sha256": sha256_text(text), "normalised_sha256": sha256_text(norm),
            "pragma": constraint, "solc_major": major or major_from_compiler(compiler_version),
            "solc_major_from": "pragma" if major else ("compiler_version" if compiler_version else None),
            "compiler_version": compiler_version, "line_count": text.count("\n") + (0 if text.endswith("\n") else 1),
            "minhash": minhash(shingle_hashes(tokens(norm)))}


# ------------------------------------------------------------------ families (union-find, as data/family_manifest.py)
class UnionFind:
    def __init__(self):
        self.parent: Dict[str, str] = {}

    def add(self, k: str) -> None:
        self.parent.setdefault(k, k)

    def find(self, k: str) -> str:
        p = self.parent
        while p[k] != k:
            p[k] = p[p[k]]
            k = p[k]
        return k

    def union(self, a: str, b: str) -> None:
        a, b = self.find(a), self.find(b)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


def _band_sigs(mh) -> List[bytes]:
    return [hashlib.blake2b(repr(mh[b * ROWS:(b + 1) * ROWS]).encode(), digest_size=8).digest() for b in range(BANDS)]


def group_families(items: Dict[str, Tuple[int, ...]], bucket_check: int = 50) -> Dict[str, str]:
    """items: normalised_sha256 -> minhash. Returns normalised_sha256 -> family_id.

    Representative-based (no single-linkage chaining): keys are processed in sorted order; only family
    representatives are indexed in the LSH bands. A key joins the candidate family whose representative has
    the highest estimated Jaccard >= JACCARD (ties: smaller representative id); up to bucket_check most recent
    representatives per band bucket are compared. Otherwise the key is a new representative. The result
    depends only on the set of keys, not on input order."""
    buckets: Dict[Tuple[int, bytes], List[str]] = defaultdict(list)
    rep_of: Dict[str, str] = {}
    for key in sorted(items):
        mh = items[key]
        sigs = _band_sigs(mh)
        cands = set()
        for band, sig in enumerate(sigs):
            cands.update(buckets.get((band, sig), ())[-bucket_check:])
        best, best_j = None, -1.0
        for rep in sorted(cands):
            j = jaccard_estimate(items[rep], mh)
            if j >= JACCARD and j > best_j:
                best, best_j = rep, j
        if best is None:
            rep_of[key] = key
            for band, sig in enumerate(sigs):
                buckets[(band, sig)].append(key)
        else:
            rep_of[key] = best
    return {k: "fam-" + rep_of[k][:16] for k in items}


def group_families_chained(items: Dict[str, Tuple[int, ...]], bucket_check: int = 20) -> Dict[str, str]:
    """The P4.1 rule (single linkage: a key joins if similar to any earlier member of a shared band bucket).
    Kept only to measure the before / after family sizes; not used for splits."""
    uf = UnionFind()
    buckets: Dict[Tuple[int, bytes], List[str]] = defaultdict(list)
    for key in sorted(items):
        uf.add(key)
        mh = items[key]
        for band, sig in enumerate(_band_sigs(mh)):
            members = buckets[(band, sig)]
            for other in members[-bucket_check:]:
                if uf.find(other) != uf.find(key) and jaccard_estimate(items[other], mh) >= JACCARD:
                    uf.union(other, key)
            members.append(key)
    return {k: "fam-" + uf.find(k)[:16] for k in items}


# ------------------------------------------------------------------ splits / sampling
def _u(seed: int, key: str) -> float:
    return int.from_bytes(hashlib.sha256(f"{seed}:{key}".encode()).digest()[:8], "big") / 2 ** 64


SPLIT_TARGETS = (("train", 0.70), ("validation", 0.15), ("test", 0.15))


FAMILY_STRATA = ((1, "1"), (5, "2-5"), (50, "6-50"), (1000, "51-1000"))   # family size (sources); else ">1000"
LARGEST_FIRST = ">1000"


def family_stratum(n: int) -> str:
    for hi, name in FAMILY_STRATA:
        if n <= hi:
            return name
    return ">1000"


def assign_splits(family_datasets: Dict[str, Iterable[str]], seed: int = SEED,
                  sizes: Optional[Dict[str, int]] = None) -> Dict[str, str]:
    """Seeded family assignment within family-size strata (1, 2-5, 6-50, 51-1000, >1000 sources), so that both
    family counts and source counts are close to 70/15/15. Families holding a SmartBugs Curated or
    verification/cases source go to test first (a SolidiFI family sharing a family with them stays test with it) (and count towards test in their stratum). Inside a stratum the
    rest are taken in seeded order u = sha256(f'{seed}:{family_id}') (in the >1000 stratum largest first, seeded
    ties, because a few very large families dominate its source count), each into the split furthest below its
    70/15/15 target by the stratum's source count (ties train, validation, test). Within a narrow size band
    seeded order keeps the family shares close to the source shares. A family is one unit: no family is in two
    splits. sizes: family -> source count (default 1 each)."""
    sizes = sizes or {}
    size = lambda f: sizes.get(f, 1)
    strata: Dict[str, List[str]] = defaultdict(list)
    for fam in family_datasets:
        strata[family_stratum(size(fam))].append(fam)
    out = {}
    for name in sorted(strata):
        fams = strata[name]
        n_src = sum(size(f) for f in fams)
        cs = {s: 0 for s, _ in SPLIT_TARGETS}
        rest = []
        for fam in fams:
            if set(family_datasets[fam]) & set(FORCED_TEST):
                out[fam] = "test"
                cs["test"] += size(fam)
            else:
                rest.append(fam)
        for fam in sorted(rest, key=lambda f: (-size(f) if name == LARGEST_FIRST else 0, _u(seed, f), f)):
            split = max(SPLIT_TARGETS, key=lambda st: st[1] * n_src - cs[st[0]])[0]
            out[fam] = split
            cs[split] += size(fam)
    return dict(sorted(out.items()))


def allocate(sizes: Dict[str, int], total: int) -> Dict[str, int]:
    """Largest-remainder proportional allocation of `total` over strata (deterministic, capped by size)."""
    n = sum(sizes.values())
    if n <= total:
        return dict(sizes)
    raw = {k: total * v / n for k, v in sizes.items()}
    alloc = {k: min(sizes[k], int(r)) for k, r in raw.items()}
    rest = total - sum(alloc.values())
    for k in sorted(raw, key=lambda k: (-(raw[k] - int(raw[k])), k)):
        if rest <= 0:
            break
        if alloc[k] < sizes[k]:
            alloc[k] += 1
            rest -= 1
    return alloc


SCAN_IMPORT_STATUS = ("none", "resolvable", "flattened")
PREPROCESSING = {"flattened": "strip_imports+dedupe_spdx+reorder_units+dedupe_pragmas"}   # build-time only; index hashes are of the original text


def scan_set(records: List[Dict], target: int = SCAN_TARGET, cap: int = FAMILY_CAP, seed: int = SEED) -> List[Dict]:
    """Only sources whose import_status is none or resolvable; at most `cap` sources per family (seeded
    order), then proportional allocation over (solc major, size bucket) strata, seeded order inside each."""
    by_fam: Dict[str, List[Dict]] = defaultdict(list)
    for r in records:
        if r.get("import_status", "none") in SCAN_IMPORT_STATUS:
            by_fam[r["family_id"]].append(r)
    pool = []
    for fam in sorted(by_fam):
        pool += sorted(by_fam[fam], key=lambda r: _u(seed, "cap:" + r["source_id"]))[:cap]
    strata: Dict[str, List[Dict]] = defaultdict(list)
    for r in pool:
        strata[f"{r.get('solc_major') or 'unknown'}|{r['size_bucket']}"].append(r)
    alloc = allocate({k: len(v) for k, v in strata.items()}, target)
    out = []
    for k in sorted(strata):
        out += sorted(strata[k], key=lambda r: _u(seed, "scan:" + r["source_id"]))[:alloc[k]]
    return sorted(out, key=lambda r: r["source_id"])


def pilot(records: List[Dict], size: int = PILOT_SIZE, seed: int = SEED) -> List[Dict]:
    """Stratified by (dataset, pragma major) over TRAIN records of the scan set."""
    strata: Dict[str, List[Dict]] = defaultdict(list)
    for r in records:
        if r["split"] == "train":
            strata[f"{'+'.join(r['datasets'])}|{r.get('solc_major') or 'unknown'}"].append(r)
    alloc = allocate({k: len(v) for k, v in strata.items()}, size)
    out = []
    for k in sorted(strata):
        out += sorted(strata[k], key=lambda r: _u(seed, "pilot:" + r["source_id"]))[:alloc[k]]
    return sorted(out, key=lambda r: r["source_id"])


# ------------------------------------------------------------------ readers (corpus outside the repo)
def _zip_sources(zpath: Path, dataset: str, raw_root: Path) -> Iterator[Tuple[str, str, str, Optional[str]]]:
    with zipfile.ZipFile(zpath) as zf:
        for name in sorted(zf.namelist()):
            if name.endswith(".sol"):
                text = zf.read(name).decode("utf-8", "replace")
                yield dataset, f"{zpath.relative_to(raw_root).as_posix()}!{name}", text, None


def _parquet_sources(path: Path, dataset: str, raw_root: Path, text_col: str,
                     compiler_col: Optional[str], lang_col: Optional[str], excluded: Counter):
    import pyarrow.parquet as pq
    pf = pq.ParquetFile(path)
    cols = [c for c in (text_col, compiler_col, lang_col) if c]
    row = 0
    rel = path.relative_to(raw_root).as_posix()
    for batch in pf.iter_batches(batch_size=2000, columns=cols):
        d = batch.to_pydict()
        for i, text in enumerate(d[text_col]):
            where = f"{rel}#{row}"
            row += 1
            if lang_col and (d[lang_col][i] or "").lower() not in ("solidity", ""):
                excluded[f"{dataset}: language {d[lang_col][i]}"] += 1
                continue
            if not text or not text.strip():
                excluded[f"{dataset}: empty source"] += 1
                continue
            yield dataset, where, text, (d[compiler_col][i] if compiler_col else None)


def _slither_rows(path: Path, raw_root: Path, excluded: Counter):
    """slither-audited raw parquet: source_code may hold a multi-file JSON bundle; each file is a source."""
    import pyarrow.parquet as pq
    pf = pq.ParquetFile(path)
    names = pf.schema_arrow.names
    text_col = "source_code"
    comp = "compiler_version" if "compiler_version" in names else None
    rel = path.relative_to(raw_root).as_posix()
    row = 0
    for batch in pf.iter_batches(batch_size=1000, columns=[c for c in (text_col, comp) if c]):
        d = batch.to_pydict()
        for i, text in enumerate(d[text_col]):
            where = f"{rel}#{row}"
            row += 1
            if not text or not text.strip():
                excluded["slither-audited: empty source"] += 1
                continue
            yield "slither-audited", where, text, (d[comp][i] if comp else None)


def iter_sources(corpus: Path, excluded: Counter, datasets: Optional[List[str]] = None):
    raw = corpus / "raw"
    want = lambda d: not datasets or d in datasets
    for ds in ("smartbugs-wild", "smartbugs-curated", "solidifi"):
        if want(ds):
            for z in sorted((raw / ds).glob("*.zip")):
                yield from _zip_sources(z, ds, raw)
    for sdir in sorted(raw.glob("sanctuary-*")):
        if want(sdir.name):
            base = sdir / "repo" / "contracts" / "mainnet"
            for f in sorted(base.rglob("*.sol")) if base.is_dir() else []:
                yield sdir.name, f.relative_to(raw).as_posix(), f.read_bytes().decode("utf-8", "replace"), None
    if want("disl"):
        for p in sorted((raw / "disl" / "data" / "decomposed").glob("*.parquet"),
                        key=lambda p: int(p.stem.split(".")[1])):
            yield from _parquet_sources(p, "disl", raw, "source_code", "compiler_version", "language", excluded)
    if want("slither-audited"):
        for p in sorted((raw / "slither-audited" / "data" / "raw").glob("*.parquet"),
                        key=lambda p: int(re.sub(r"\D", "", p.stem) or 0)):
            yield from _slither_rows(p, raw, excluded)
    if want("amasca-cases"):
        for p in sorted((REPO / "verification" / "cases").rglob("*.sol")):
            yield "amasca-cases", p.relative_to(REPO).as_posix(), p.read_text(encoding="utf-8"), None


class _Siblings:
    """Does a relative import resolve to a file next to the source in its dataset?"""

    def __init__(self, corpus: Path):
        self.raw = corpus / "raw"
        self.zips: Dict[str, frozenset] = {}

    def checker(self, raw_path: str):
        if "#" in raw_path:                                   # parquet row: no directory
            return lambda rel: False
        if "!" in raw_path:
            z, member = raw_path.split("!", 1)
            if z not in self.zips:
                with zipfile.ZipFile(self.raw / z) as zf:
                    self.zips[z] = frozenset(zf.namelist())
            names = self.zips[z]
            return lambda rel: _rel(member, rel) in names
        base = (REPO / raw_path) if raw_path.startswith("verification/") else (self.raw / raw_path)
        return lambda rel: Path(_rel(base.as_posix(), rel)).is_file()


def _rel(member: str, rel: str) -> str:
    import posixpath
    return posixpath.normpath(posixpath.join(posixpath.dirname(member), rel))


def _describe_job(args):
    ds, where, text, comp = args
    d = describe(text, comp)
    d.update(dataset=ds, raw_path=where)
    return d


def build_index(corpus: Path, workers: int = 16, datasets: Optional[List[str]] = None) -> Dict:
    from multiprocessing import Pool
    excluded: Counter = Counter()
    raw_count: Counter = Counter()
    raw_unique: Dict[str, set] = defaultdict(set)
    all_raw: set = set()
    by_norm: Dict[str, Dict] = {}
    mh_path = corpus / "minhash.jsonl"
    from data.p4_libs import import_status_from, DEFAULT_LIBS
    siblings = _Siblings(corpus)
    with Pool(workers) as pool, open(mh_path, "w", encoding="utf-8") as mh_out:
        for d in pool.imap(_describe_job, iter_sources(corpus, excluded, datasets), chunksize=64):
            ds = d["dataset"]
            raw_count[ds] += 1
            raw_unique[ds].add(d["raw_sha256"])
            rec = by_norm.get(d["normalised_sha256"])
            if rec is None:
                rec = by_norm[d["normalised_sha256"]] = {
                    "source_id": "src-" + d["normalised_sha256"][:16], "normalised_sha256": d["normalised_sha256"],
                    "raw_sha256": [], "datasets": [], "raw_paths": [], "occurrences": 0,
                    "pragma": d["pragma"], "solc_constraint": d["pragma"], "solc_major": d["solc_major"],
                    "solc_major_from": d["solc_major_from"], "compiler_version": d["compiler_version"],
                    "line_count": d["line_count"], "size_bucket": size_bucket(d["line_count"]),
                    "import_status": import_status_from(d["imports"], d["pragma"], siblings.checker(d["raw_path"]),
                                                        corpus / "libs", d["declared"])}
                rec["preprocessing"] = PREPROCESSING.get(rec["import_status"])
                mh_out.write(json.dumps([d["normalised_sha256"], d["minhash"]]) + "\n")
            rec["occurrences"] += 1
            if ds not in rec["datasets"]:
                rec["datasets"] = sorted(rec["datasets"] + [ds])
            if d["raw_sha256"] not in rec["raw_sha256"] and len(rec["raw_sha256"]) < 5:
                rec["raw_sha256"].append(d["raw_sha256"])
            if len(rec["raw_paths"]) < 5:
                rec["raw_paths"].append(d["raw_path"])
            if sum(raw_count.values()) % 50000 == 0:
                print(f"  read {sum(raw_count.values())} sources, {len(by_norm)} unique normalised", flush=True)
    with open(corpus / "index.jsonl", "w", encoding="utf-8") as fh:
        for k in sorted(by_norm):
            fh.write(json.dumps(by_norm[k]) + "\n")
    norm_by_ds = Counter(ds for r in by_norm.values() for ds in r["datasets"])
    # cumulative raw-unique count, adding datasets in CUMULATIVE_ORDER (non-sanctuary first, then chains by size)
    order = [d for d in raw_unique if not d.startswith("sanctuary-")] + \
        [f"sanctuary-{c}" for c in SANCTUARY_ORDER if f"sanctuary-{c}" in raw_unique]
    cumulative = []
    for ds in order:
        all_raw |= raw_unique[ds]
        cumulative.append([ds, len(all_raw)])
    stats = {"raw_files_read": dict(raw_count), "raw_files_read_total": sum(raw_count.values()),
             "unique_raw_sha256_per_dataset": {k: len(v) for k, v in raw_unique.items()},
             "unique_raw_sha256_total": len(all_raw), "unique_raw_sha256_cumulative": cumulative, "unique_normalised_total": len(by_norm),
             "unique_normalised_per_dataset": dict(norm_by_ds), "excluded": dict(excluded),
             "import_status": dict(Counter(r["import_status"] for r in by_norm.values())),
             "import_status_per_solc_major": {m: dict(c) for m, c in sorted(_by_major(by_norm.values()).items())}}
    (corpus / "index_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    return stats


def _status_job(args):
    corpus, r = args
    from data.p4_libs import import_status
    text = read_text(corpus, r["raw_paths"][0])
    return r["source_id"], import_status(text, r["pragma"], _Siblings(corpus).checker(r["raw_paths"][0]),
                                         corpus / "libs")


def imports_step(corpus: Path, workers: int = 16) -> Dict:
    """Recompute import_status / preprocessing for an existing index (same rule as the index step)."""
    from multiprocessing import Pool
    records = load_index(corpus)
    todo = [(corpus, r) for r in records if r.get("import_status") != "none"]
    new = {}
    with Pool(workers) as pool:
        for sid, st in pool.imap_unordered(_status_job, todo, chunksize=200):
            new[sid] = st
    for r in records:
        r["import_status"] = new.get(r["source_id"], r.get("import_status", "none"))
        r["preprocessing"] = PREPROCESSING.get(r["import_status"])
    write_index(corpus, records)
    stats = json.loads((corpus / "index_stats.json").read_text(encoding="utf-8"))
    stats["import_status"] = dict(Counter(r["import_status"] for r in records))
    stats["import_status_per_solc_major"] = {m: dict(c) for m, c in sorted(_by_major(records).items())}
    stats["preprocessing"] = dict(Counter(r["preprocessing"] or "none" for r in records))
    (corpus / "index_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    return {k: stats[k] for k in ("import_status", "preprocessing")}


def _by_major(records) -> Dict[str, Counter]:
    out: Dict[str, Counter] = defaultdict(Counter)
    for r in records:
        out[r.get("solc_major") or "unknown"][r["import_status"]] += 1
    return out


def load_index(corpus: Path) -> List[Dict]:
    with open(corpus / "index.jsonl", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def write_index(corpus: Path, records: List[Dict]) -> None:
    tmp = corpus / "index.jsonl.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")
    tmp.replace(corpus / "index.jsonl")


def families_step(corpus: Path, compare: bool = True) -> Dict:
    items = {}
    with open(corpus / "minhash.jsonl", encoding="utf-8") as fh:
        for line in fh:
            k, mh = json.loads(line)
            items[k] = tuple(mh)
    fam = group_families(items)
    records = load_index(corpus)
    for r in records:
        r["family_id"] = fam[r["normalised_sha256"]]
    write_index(corpus, records)
    sizes = Counter(r["family_id"] for r in records)
    stats = {"families": len(sizes), "singleton_families": sum(1 for v in sizes.values() if v == 1),
             "largest_families": sizes.most_common(10),
             "method": {"rule": "representative (first member by sorted id), no chaining", "jaccard": JACCARD,
                        "shingle_tokens": SHINGLE, "num_perm": NUM_PERM, "bands": BANDS, "rows": ROWS}}
    if compare:   # the P4.1 single-linkage rule on the same inventory, for the before / after report
        chained = Counter(group_families_chained(items).values())
        stats["single_linkage_same_inventory"] = {
            "families": len(chained), "singleton_families": sum(1 for v in chained.values() if v == 1),
            "largest_families": chained.most_common(10)}
    (corpus / "family_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    return stats


def splits_step(corpus: Path, seed: int = SEED) -> Dict:
    records = load_index(corpus)
    fam_ds: Dict[str, set] = defaultdict(set)
    for r in records:
        fam_ds[r["family_id"]].update(r["datasets"])
    sizes = Counter(r["family_id"] for r in records)
    split = assign_splits(fam_ds, seed, sizes)
    for r in records:
        r["split"] = split[r["family_id"]]
        r["preprocessing"] = PREPROCESSING.get(r.get("import_status", "none"))
    write_index(corpus, records)
    forced = sorted(f for f, ds in fam_ds.items() if set(ds) & set(FORCED_TEST))
    fam_pct = Counter(split.values())
    doc = {"schema": "amasca.p4-splits/v1", "seed": seed,
           "rule": "family-level, within family-size strata (1, 2-5, 6-50, 51-1000, >1000 sources): families "
                   "containing smartbugs-curated or amasca-cases sources are test (solidifi families are assigned like "
                   "the rest); inside each stratum "
                   "the rest in seeded order u = sha256(f'{seed}:{family_id}') (>1000 stratum: largest first, "
                   "seeded ties), each into the split furthest below its 70/15/15 target by the stratum's "
                   "source count",
           "family_strata": dict(Counter(family_stratum(sizes[f]) for f in split)),
           "counts": {"families": dict(fam_pct),
                      "families_pct": {k: round(100 * v / len(split), 2) for k, v in fam_pct.items()},
                      "sources": dict(Counter(r["split"] for r in records)),
                      "sources_pct": {k: round(100 * v / len(records), 2)
                                      for k, v in Counter(r["split"] for r in records).items()},
                      "forced_test_families": len(forced)},
           "forced_test_families": forced,
           "families": {s: sorted(f for f, v in split.items() if v == s) for s in ("train", "validation", "test")}}
    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    (SPLITS_DIR / "p4-splits.json").write_text(json.dumps(doc, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    return doc["counts"]


def scanset_step(corpus: Path) -> Dict:
    records = load_index(corpus)
    chosen = scan_set(records)
    doc = {"schema": "amasca.p4-scan-set/v1", "seed": SEED, "target": SCAN_TARGET, "family_cap": FAMILY_CAP,
           "strata": "solc major (pragma, else compiler_version) x size bucket (line count); at most "
                     f"{FAMILY_CAP} sources per family; import_status none, resolvable or flattened only",
           "eligible_import_status": list(SCAN_IMPORT_STATUS),
           "count": len(chosen),
           "counts": {"split": dict(Counter(r["split"] for r in chosen)),
                      "solc_major": dict(Counter(r.get("solc_major") or "unknown" for r in chosen)),
                      "size_bucket": dict(Counter(r["size_bucket"] for r in chosen)),
                      "import_status": dict(Counter(r["import_status"] for r in chosen)),
                      "families": len({r["family_id"] for r in chosen})},
           "fields": ["source_id", "normalised_sha256", "raw_sha256", "family_id", "split"],
           "rows": [[r["source_id"], r["normalised_sha256"], r["raw_sha256"][0], r["family_id"], r["split"]]
                    for r in chosen]}
    text = json.dumps({k: v for k, v in doc.items() if k != "rows"}, indent=1, sort_keys=True)
    rows = ",\n".join(json.dumps(row, separators=(",", ":")) for row in doc["rows"])
    body = (text[:-2] + ',\n "rows": [\n' + rows + "\n]\n}\n").encode("utf-8")
    with open(SCAN_SET_PATH, "wb") as raw_fh:      # fixed mtime / no name: same input, same bytes
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw_fh, mtime=0, compresslevel=9) as gz:
            gz.write(body)
    old = SPLITS_DIR / "p4-scan-set.json"
    if old.exists():
        old.unlink()
    return {k: doc[k] for k in ("count", "counts")}


def load_scan_set(path: Optional[Path] = None) -> Dict:
    """The committed scan set (data/splits/p4-scan-set.json.gz)."""
    with gzip.open(path or SCAN_SET_PATH, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def read_text(corpus: Path, raw_path: str) -> str:
    raw = corpus / "raw"
    if "!" in raw_path:
        z, member = raw_path.split("!", 1)
        with zipfile.ZipFile(raw / z) as zf:
            return zf.read(member).decode("utf-8", "replace")
    if "#" in raw_path:
        import pyarrow.parquet as pq
        f, row = raw_path.split("#")
        tbl = pq.read_table(raw / f, columns=["source_code"])
        return tbl.column("source_code")[int(row)].as_py()
    if raw_path.startswith("sanctuary-"):
        return (raw / raw_path).read_bytes().decode("utf-8", "replace")
    return (REPO / raw_path).read_text(encoding="utf-8")


def write_build_copies(out: Path, chosen: List[Dict]) -> None:
    """Build copies under <out>/build/ for sources with preprocessing; sources/ keeps the indexed text."""
    from data.p4_libs import preprocess
    for r in chosen:
        if r.get("preprocessing"):
            text = (out / "sources" / f"{r['source_id']}.sol").read_bytes().decode("utf-8")
            built = preprocess(text, r["preprocessing"])
            (out / "build").mkdir(exist_ok=True)
            (out / "build" / f"{r['source_id']}.sol").write_bytes(built.encode("utf-8", "surrogatepass"))
            r["build_sha256"] = sha256_text(built)


def pilot_step(corpus: Path, run_id: str) -> Dict:
    """Select the pilot from the scan set (TRAIN only) and export its sources into artifacts/<run_id>/."""
    scan = load_scan_set()
    ids = {row[0] for row in scan["rows"]}
    records = [r for r in load_index(corpus) if r["source_id"] in ids]
    chosen = pilot(records)
    out = REPO / "artifacts" / run_id / "pilot"
    (out / "sources").mkdir(parents=True, exist_ok=False)
    # group reads by parquet file so each file is read once
    by_file: Dict[str, List[Tuple[Dict, str]]] = defaultdict(list)
    for r in chosen:
        p = r["raw_paths"][0]
        by_file[p.split("#")[0] if "#" in p else p.split("!")[0] if "!" in p else p].append((r, p))
    for f, items in sorted(by_file.items()):
        if items[0][1].count("#"):
            import pyarrow.parquet as pq
            col = pq.read_table(corpus / "raw" / f, columns=["source_code"]).column("source_code")
            for r, p in items:
                (out / "sources" / f"{r['source_id']}.sol").write_text(col[int(p.split('#')[1])].as_py(),
                                                                        encoding="utf-8", newline="")
        else:
            for r, p in items:
                (out / "sources" / f"{r['source_id']}.sol").write_text(read_text(corpus, p), encoding="utf-8",
                                                                        newline="", errors="surrogatepass")
    for r in chosen:   # the exported bytes must be the indexed source
        text = (out / "sources" / f"{r['source_id']}.sol").read_bytes().decode("utf-8")
        if sha256_text(normalise(text)) != r["normalised_sha256"]:
            raise ValueError(f"exported {r['source_id']} does not match its normalised sha256")
    write_build_copies(out, chosen)
    sel = {"run_id": run_id, "count": len(chosen), "seed": SEED,
           "strata": dict(Counter(f"{'+'.join(r['datasets'])}|{r.get('solc_major') or 'unknown'}" for r in chosen)),
           "import_status": dict(Counter(r.get("import_status", "none") for r in chosen)),
           "sources": [{**{k: r[k] for k in ("source_id", "normalised_sha256", "family_id", "split", "datasets",
                                             "solc_major", "pragma", "line_count", "size_bucket")},
                        "import_status": r.get("import_status"), "preprocessing": r.get("preprocessing"),
                        "build_sha256": r.get("build_sha256")} for r in chosen]}
    (out / "selection.json").write_text(json.dumps(sel, indent=1), encoding="utf-8")
    return {"count": len(chosen), "strata": sel["strata"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m data.p4_corpus")
    ap.add_argument("step", choices=("index", "imports", "families", "splits", "scanset", "pilot"))
    ap.add_argument("--corpus", type=Path, default=Path("C:/MajorProject/corpus"))
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--datasets", nargs="*")
    ap.add_argument("--run-id")
    a = ap.parse_args(argv)
    if a.step == "index":
        res = build_index(a.corpus, a.workers, a.datasets)
    elif a.step == "imports":
        res = imports_step(a.corpus, a.workers)
    elif a.step == "families":
        res = families_step(a.corpus)
    elif a.step == "splits":
        res = splits_step(a.corpus)
    elif a.step == "scanset":
        res = scanset_step(a.corpus)
    else:
        res = pilot_step(a.corpus, a.run_id)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
