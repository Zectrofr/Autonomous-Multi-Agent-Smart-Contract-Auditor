"""P4.1 corpus download: pinned revisions, outside the repository, with provenance.

    python -m data.p4_download --out C:/MajorProject/corpus

Writes <out>/raw/<dataset>/... and <out>/provenance.json. Standard library only. Each file is fetched
from a pinned revision URL; a failed file is retried once, then recorded as failed and skipped (the
other datasets continue). Nothing here is committed: corpus data stays outside the repository.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

HF = "https://huggingface.co/datasets/{repo}/resolve/{rev}/{path}"
SOURCES = [
    {"dataset": "disl", "repo": "ASSERT-KTH/DISL", "revision": "2d5770aab6b92920e21ff0ea6c870160243a7c25",
     "license": "MIT (dataset card)", "url": "https://huggingface.co/datasets/ASSERT-KTH/DISL",
     "files": [f"data/decomposed/part.{i}.parquet" for i in range(18)], "kind": "hf"},
    {"dataset": "slither-audited", "repo": "mwritescode/slither-audited-smart-contracts",
     "revision": "13594107c7afa216cb0c126f38b8ff6548112dcf", "license": "MIT (dataset card)",
     "url": "https://huggingface.co/datasets/mwritescode/slither-audited-smart-contracts",
     "files": [f"data/raw/contracts{i}.parquet" for i in range(9)] + ["data/label_mappings.json"], "kind": "hf"},
    {"dataset": "smartbugs-wild", "repo": "smartbugs/smartbugs-wild",
     "revision": "91ec17573d3e0f42cc7d4a6d2883b941901c26e5", "license": "Apache-2.0 (GitHub repository)",
     "url": "https://github.com/smartbugs/smartbugs-wild", "kind": "github"},
    # benchmark sources: every family containing one of them is forced to TEST
    {"dataset": "smartbugs-curated", "repo": "smartbugs/smartbugs-curated",
     "revision": "230e649123477eff332742a59a1c7cc6dc286cab", "license": "Apache-2.0 (GitHub repository)",
     "url": "https://github.com/smartbugs/smartbugs-curated", "kind": "github"},
    {"dataset": "solidifi", "repo": "DependableSystemsLab/SolidiFI-benchmark",
     "revision": "72ab2fc54b3f69f86692bbbd327b42659fb73612",
     "license": "not declared (GitHub reports NOASSERTION)",
     "url": "https://github.com/DependableSystemsLab/SolidiFI-benchmark", "kind": "github"},
]
# Optional inventory top-up: tintinweb smart-contract-sanctuary chains, mainnet subdirectory only, each pinned
# to a commit and fetched only when named with --only (largest first). GitHub reports no license for any of
# them: local research use only, never committed or redistributed.
_SANCTUARY_LICENSE = "none declared (GitHub reports no license); local research use only, not redistributed"
SANCTUARY_PINS = [   # (chain, commit) in order of repository size
    ("ethereum", "015d0105102504dc8733a18c3543f87f1829a5e8"),
    ("bsc", "74cf9ca766e80dc7fc2af7aee4ff6d896002b636"),
    ("polygon", "5e5bbae191cb03ae7ea58c80219e44edfb938a1d"),
    ("avalanche", "ede8e9c020fe9e883a6969a45540a74a13bca307"),
    ("arbitrum", "465b14914e025d2892dd0b484ef8bf8b1efbefe3"),
    ("fantom", "0d6afffbe34c4443d482d9710bf39347ec4c0b00"),
    ("optimism", "0fdedeb6844dabb8b311c70636e375edebaf2023"),
]
OPTIONAL = [
    {"dataset": f"sanctuary-{chain}", "repo": f"tintinweb/smart-contract-sanctuary-{chain}", "revision": rev,
     "license": _SANCTUARY_LICENSE, "url": f"https://github.com/tintinweb/smart-contract-sanctuary-{chain}",
     "kind": "git-sparse", "subdir": "contracts/mainnet"}
    for chain, rev in SANCTUARY_PINS
]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


CHUNK = 8 << 20
CONNECTIONS = 32


def _final(url: str):
    """Follow redirects with a 1-byte range request: (final URL, total size or None)."""
    req = urllib.request.Request(url, headers={"User-Agent": "corpus-fetch/1.0", "Range": "bytes=0-0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        rng = resp.headers.get("Content-Range") or ""
        size = int(rng.rsplit("/", 1)[1]) if "/" in rng and rng.rsplit("/", 1)[1].isdigit() else None
        return resp.geturl(), size


def _range(url: str, path: Path, start: int, end: int) -> None:
    for attempt in (1, 2):                 # one retry per chunk
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "corpus-fetch/1.0",
                                                       "Range": f"bytes={start}-{end}"})
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = resp.read()
            if len(data) != end - start + 1:
                raise IOError(f"short range {start}-{end}: {len(data)} bytes")
            with open(path, "r+b") as fh:
                fh.seek(start)
                fh.write(data)
            return
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3)


def _fetch(url: str, dest: Path) -> None:
    """Parallel ranged download (the CDN throttles single connections), else a plain stream."""
    from concurrent.futures import ThreadPoolExecutor
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    final, size = _final(url)
    if not size:
        req = urllib.request.Request(final, headers={"User-Agent": "corpus-fetch/1.0"})
        with urllib.request.urlopen(req, timeout=300) as resp, open(tmp, "wb") as fh:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
    else:
        with open(tmp, "wb") as fh:
            fh.truncate(size)
        spans = [(o, min(o + CHUNK, size) - 1) for o in range(0, size, CHUNK)]
        with ThreadPoolExecutor(CONNECTIONS) as pool:
            for f in [pool.submit(_range, final, tmp, a, b) for a, b in spans]:
                f.result()
    tmp.replace(dest)


def _get(url: str, dest: Path) -> dict:
    if dest.is_file():
        return {"status": "ok", "note": "already present"}
    last = None
    for attempt in (1, 2):                 # one retry, then record and move on
        try:
            _fetch(url, dest)
            return {"status": "ok", "attempts": attempt}
        except Exception as exc:          # network / HTTP errors are recorded, never hidden
            last = f"{type(exc).__name__}: {exc}"
            time.sleep(5)
    return {"status": "failed", "error": last}


def _git_sparse(s: dict, dest: Path) -> dict:
    """Shallow sparse clone of one subdirectory at the pinned commit. Identity: commit + git tree sha of
    the subdirectory (content-addressed), plus the checked-out file count."""
    import subprocess
    url = s["url"] + ".git"
    run = lambda *a, cwd=None: subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True)
    last = None
    for attempt in (1, 2):
        try:
            if not (dest / ".git").is_dir():
                dest.parent.mkdir(parents=True, exist_ok=True)
                run("git", "-c", "core.longpaths=true", "clone", "--filter=blob:none", "--no-checkout",
                    "--depth", "1", url, str(dest))
                run("git", "config", "core.longpaths", "true", cwd=dest)
                run("git", "sparse-checkout", "set", s["subdir"], cwd=dest)
            run("git", "fetch", "--depth", "1", "origin", s["revision"], cwd=dest)
            run("git", "checkout", "--force", s["revision"], cwd=dest)
            head = run("git", "rev-parse", "HEAD", cwd=dest).stdout.strip()
            tree = run("git", "rev-parse", f"HEAD:{s['subdir']}", cwd=dest).stdout.strip()
            count = sum(1 for p in (dest / s["subdir"]).rglob("*.sol"))
            return {"path": f"repo/{s['subdir']}", "url": url, "status": "ok", "attempts": attempt,
                    "commit": head, "git_tree_sha1": tree, "sol_files": count,
                    "note": "git checkout, not an archive: identity is the commit and the subdirectory tree hash"}
        except Exception as exc:
            last = f"{type(exc).__name__}: {getattr(exc, 'stderr', '') or exc}"[:500]
            time.sleep(5)
    return {"path": f"repo/{s['subdir']}", "url": url, "status": "failed", "error": last}


def download(out: Path, only=None) -> dict:
    raw = out / "raw"
    pfile = out / "provenance.json"
    prov = json.loads(pfile.read_text(encoding="utf-8")) if pfile.is_file() else {
        "schema": "amasca.p4-provenance/v1", "datasets": []}
    for s in SOURCES + OPTIONAL:
        if (only and s["dataset"] not in only) or (not only and s in OPTIONAL):
            continue
        prov["datasets"] = [d for d in prov["datasets"] if d["dataset"] != s["dataset"]]
        rec = {k: s[k] for k in ("dataset", "repo", "revision", "license", "url")}
        rec["download_date"] = _dt.date.today().isoformat()
        files = []
        if s["kind"] == "hf":
            for f in s["files"]:
                url = HF.format(repo=s["repo"], rev=s["revision"], path=f)
                dest = raw / s["dataset"] / f
                r = _get(url, dest)
                entry = {"path": f, "url": url, **r}
                if r["status"] == "ok":
                    entry.update(bytes=dest.stat().st_size, sha256=_sha256(dest))
                files.append(entry)
                print(s["dataset"], f, r["status"], flush=True)
        elif s["kind"] == "git-sparse":
            entry = _git_sparse(s, raw / s["dataset"] / "repo")
            files.append(entry)
            print(s["dataset"], entry["path"], entry["status"], flush=True)
        else:
            url = f"https://codeload.github.com/{s['repo']}/zip/{s['revision']}"
            dest = raw / s["dataset"] / f"{s['revision']}.zip"
            r = _get(url, dest)
            entry = {"path": dest.name, "url": url, **r}
            if r["status"] == "ok":
                entry.update(bytes=dest.stat().st_size, sha256=_sha256(dest))
            files.append(entry)
            print(s["dataset"], dest.name, r["status"], flush=True)
        rec["archives"] = files
        rec["archive_count"] = len(files)
        rec["failed"] = [f["path"] for f in files if f["status"] != "ok"]
        prov["datasets"].append(rec)
        (out / "provenance.json").write_text(json.dumps(prov, indent=1), encoding="utf-8")
    return prov


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m data.p4_download")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args(argv)
    prov = download(a.out, a.only)
    return 1 if any(d.get("failed") for d in prov["datasets"]) else 0


if __name__ == "__main__":
    sys.exit(main())
