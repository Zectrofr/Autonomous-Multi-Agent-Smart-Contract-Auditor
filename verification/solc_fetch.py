"""Fetch and pin the solc builds the case set needs (run once per machine).

    python -m verification.solc_fetch            # fetch every version in solc_pins.json
    python -m verification.solc_fetch --pin 0.4.24 0.5.17 ...   # add versions, then fetch

Host binaries come from solc-select (it checks the release sha256 against the
official list.json); 0.8.28 keeps the svm install Foundry already made.
The container uses the official linux-amd64 static builds, downloaded here and
checked against the same list.json. Both sha256 values end up in
verification/solc_pins.json, and toolchain.solc_bin() / solc_linux() refuse a
binary whose bytes do not match.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Dict, List

from evidence.canonical import write_canonical

from .toolchain import PINS_PATH, SOLC_VERSION, host_solc_candidates, linux_cache_dir, load_pins

LIST_URL = "https://binaries.soliditylang.org/{platform}/list.json"
BIN_URL = "https://binaries.soliditylang.org/{platform}/{path}"
HOST_PLATFORM = "windows-amd64" if os.name == "nt" else "linux-amd64"


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _get(url: str, timeout: float):
    # The binaries host rejects urllib's default user agent.
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "solc-fetch/1"}),
                                  timeout=timeout)


def _builds(platform: str) -> Dict[str, dict]:
    with _get(LIST_URL.format(platform=platform), 60) as resp:
        doc = json.loads(resp.read())
    return {b["version"]: b for b in doc["builds"]}


def _install_host(version: str) -> Path:
    if version != SOLC_VERSION:
        subprocess.run([sys.executable, "-c",
                        "import sys; from solc_select.__main__ import solc_select; "
                        f"sys.argv=['solc-select','install','{version}']; solc_select()"],
                       check=True, timeout=600)
    for cand in host_solc_candidates(version):
        if cand.is_file():
            return cand
    raise SystemExit(f"host solc {version} not found after install")


def _fetch_linux(build: dict) -> Path:
    dest = linux_cache_dir() / build["path"]
    want = build["sha256"].removeprefix("0x")
    if not dest.is_file() or _sha256(dest) != want:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".part")
        with _get(BIN_URL.format(platform="linux-amd64", path=build["path"]), 300) as r:
            tmp.write_bytes(r.read())
        if _sha256(tmp) != want:
            tmp.unlink()
            raise SystemExit(f"{build['path']}: sha256 does not match list.json")
        tmp.replace(dest)
    return dest


def fetch(versions: List[str]) -> Dict[str, dict]:
    linux, host = _builds("linux-amd64"), _builds(HOST_PLATFORM)
    pins = load_pins()
    for v in versions:
        if v not in linux or v not in host:
            raise SystemExit(f"solc {v} is not in the official {HOST_PLATFORM} / linux-amd64 lists")
        lb, hb = linux[v], host[v]
        host_bin = _install_host(v)
        linux_bin = _fetch_linux(lb)
        pins[v] = {
            "long_version": lb["longVersion"],
            "linux-amd64": {"file": lb["path"], "sha256": _sha256(linux_bin),
                            "release_sha256": lb["sha256"].removeprefix("0x")},
            HOST_PLATFORM: {"release_file": hb["path"], "release_sha256": hb["sha256"].removeprefix("0x"),
                            "binary_sha256": _sha256(host_bin)},
        }
        print(f"solc {lb['longVersion']}: host {host_bin}  linux {linux_bin.name}")
    write_canonical(PINS_PATH, {"schema": "amasca.solc-pins/v1",
                                "source": "https://binaries.soliditylang.org", "versions": pins})
    return pins


def main(argv: List[str]) -> int:
    pins = load_pins()
    if argv[:1] == ["--pin"]:
        versions = sorted(set(pins) | set(argv[1:]))
    elif not argv:
        versions = sorted(pins) or [SOLC_VERSION]
    else:
        print(__doc__, file=sys.stderr)
        return 2
    fetch(versions)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
