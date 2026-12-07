"""Locate and identify the pinned toolchain (Foundry 1.8.1, solc per case).

The default compiler is solc 0.8.28 (the P1 fixtures, every proposal and the
route A harness). A case recipe may name another pinned version for its
target (0.4.x, 0.5.x ...). Every allowed version and the sha256 of its host
and linux-amd64 binaries are in verification/solc_pins.json, written once by
`python -m verification.solc_fetch`; a binary whose bytes differ from its pin
is refused.

Resolution order for each binary: environment override, PATH, the standard
install location. Nothing is downloaded here; a missing tool raises
ToolchainMissing so tests can skip with a clear message.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

SOLC_VERSION = "0.8.28"
FOUNDRY_VERSION = "1.8.1"
EVM_VERSION = "cancun"  # pinned for 0.8.28 solc output and the anvil hardfork

PINS_PATH = Path(__file__).resolve().parent / "solc_pins.json"
_EXE = ".exe" if os.name == "nt" else ""
_HOST_PLATFORM = "windows-amd64" if os.name == "nt" else "linux-amd64"
_VERIFIED: Dict[str, str] = {}


class ToolchainMissing(RuntimeError):
    """A required binary is not installed."""


def _first_existing(candidates) -> Optional[str]:
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(candidate)
    return None


def foundry_bin(name: str) -> str:
    """Path to anvil / forge / cast."""
    override = os.environ.get("AMASCA_FOUNDRY_BIN")
    found = _first_existing([
        Path(override) / f"{name}{_EXE}" if override else None,
        shutil.which(name),
        Path.home() / ".foundry" / "bin" / f"{name}{_EXE}",
    ])
    if not found:
        raise ToolchainMissing(
            f"{name} not found (set AMASCA_FOUNDRY_BIN or install Foundry {FOUNDRY_VERSION})"
        )
    return found


# ------------------------------------------------------------------ solc pins
def load_pins() -> Dict[str, dict]:
    if not PINS_PATH.is_file():
        return {}
    return json.loads(PINS_PATH.read_text(encoding="utf-8"))["versions"]


def pinned_versions() -> List[str]:
    return sorted(load_pins())


def long_version(version: str) -> str:
    pins = load_pins()
    if version not in pins:
        raise ToolchainMissing(f"solc {version} is not pinned in verification/solc_pins.json")
    return pins[version]["long_version"]


_HOST_REPORTED: Dict[str, str] = {}


def host_reported_version(version: str) -> str:
    """`solc --version` of the pinned host binary, measured (cached per process).

    The record of a build uses this measured string, never the pin: some official Windows
    builds differ from the Linux release they share a version number with (0.4.24 Windows
    reports commit 6ae8fb59, the release is e67f0147; 0.4.11 reports `.mod`; 0.4.15 reports a
    nightly prerelease).
    """
    if version not in _HOST_REPORTED:
        out = subprocess.run([str(solc_bin(version)), "--version"], capture_output=True, text=True,
                             timeout=60).stdout
        lines = [l for l in out.strip().splitlines() if l.startswith("Version:")]
        if not lines:
            raise ToolchainMissing(f"solc {version} host binary gave no version line")
        _HOST_REPORTED[version] = lines[-1].split(":", 1)[1].strip()
    return _HOST_REPORTED[version]


def host_solc_for_build(version: str) -> str:
    """The host binary for a build, refused when it identifies as a prerelease.

    A prerelease build rejects `pragma solidity ^X` for its own X, so it cannot build the
    sources pinned to it; container mode uses the Linux release build instead.
    """
    reported = host_reported_version(version)
    if "-nightly" in reported or "-develop" in reported:
        raise ToolchainMissing(f"host solc {version} identifies as a prerelease ({reported}); "
                               f"it cannot build sources pinned to {version}. Use container mode "
                               "(AMASCA_ISOLATION=container), which runs the Linux release build.")
    return str(solc_bin(version))


def evm_version_for(version: str) -> Optional[str]:
    """Default EVM target for a solc version when the recipe names none.

    0.8.28 -> cancun (the P1 pin). Any other version -> None: the compiler's
    own default for that release (0.4.11-0.4.20 have no evmVersion setting at
    all). A recipe can still name one explicitly (target.evm_version).
    """
    return EVM_VERSION if version == SOLC_VERSION else None


def linux_cache_dir() -> Path:
    base = os.environ.get("AMASCA_SOLC_CACHE")
    if base:
        return Path(base)
    root = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".cache")
    return Path(root) / "amasca" / "solc" / "linux-amd64"


def host_solc_candidates(version: str) -> List[Path]:
    appdata = os.environ.get("APPDATA")
    roots = [Path(appdata) / "svm" if appdata else None,
             Path.home() / ".svm", Path.home() / ".local" / "share" / "svm"]
    # svm on Windows stores the binary without an .exe suffix.
    names = [f"solc-{version}", f"solc-{version}.exe"]
    out = [root / version / name for root in roots if root for name in names]
    sel = Path.home() / ".solc-select" / "artifacts" / f"solc-{version}"
    out += [sel / name for name in names]
    return out


def _verify(path: str, want: Optional[str], what: str) -> str:
    if want is None:
        return path
    if _VERIFIED.get(path) != want:
        got = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        if got != want:
            raise ToolchainMissing(f"{what} at {path} has sha256 {got}, pinned {want}")
        _VERIFIED[path] = want
    return path


def solc_bin(version: str = SOLC_VERSION) -> str:
    """Host path to a pinned solc (svm or solc-select layout), sha256-checked against the pin."""
    pins = load_pins()
    if version != SOLC_VERSION and version not in pins:
        raise ToolchainMissing(f"solc {version} is not pinned (python -m verification.solc_fetch --pin {version})")
    override = os.environ.get("AMASCA_SOLC") if version == SOLC_VERSION else None
    found = _first_existing([override] + host_solc_candidates(version))
    if not found:
        raise ToolchainMissing(
            f"solc {version} not found (run `python -m verification.solc_fetch`, or set AMASCA_SOLC for {SOLC_VERSION})"
        )
    want = (pins.get(version) or {}).get(_HOST_PLATFORM, {}).get("binary_sha256")
    if override and found == override:
        return found   # an explicit override is the operator's responsibility
    return _verify(found, want, f"solc {version}")


def solc_linux(version: str) -> str:
    """Host path of the pinned linux-amd64 solc that is mounted read-only into containers."""
    pins = load_pins()
    if version not in pins:
        raise ToolchainMissing(f"solc {version} is not pinned in verification/solc_pins.json")
    entry = pins[version]["linux-amd64"]
    path = linux_cache_dir() / entry["file"]
    if not path.is_file():
        raise ToolchainMissing(f"linux solc {version} missing at {path} (run python -m verification.solc_fetch)")
    return _verify(str(path), entry["sha256"], f"linux solc {version}")


def _version_line(path: str) -> str:
    out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30)
    return out.stdout.strip()


def solc_version(version: str = SOLC_VERSION) -> str:
    text = _version_line(solc_bin(version))
    match = re.search(r"Version:\s*(\S+)", text)
    return match.group(1) if match else text


def versions() -> Dict[str, str]:
    """Version strings of every pinned tool, for evidence records."""
    report = {"solc": solc_version()}
    for tool in ("anvil", "forge", "cast"):
        report[tool] = _version_line(foundry_bin(tool)).splitlines()[0]
    return report


def require_pinned() -> None:
    """Fail loudly if the installed versions drift from the pins."""
    found = versions()
    if not found["solc"].startswith(SOLC_VERSION + "+"):
        raise ToolchainMissing(f"solc is {found['solc']}, expected {SOLC_VERSION}")
    if FOUNDRY_VERSION not in found["anvil"]:
        raise ToolchainMissing(f"anvil is {found['anvil']}, expected {FOUNDRY_VERSION}")


REQUIRE_ENV = "AMASCA_REQUIRE_TOOLCHAIN"


def required() -> bool:
    """True when AMASCA_REQUIRE_TOOLCHAIN=1: a missing toolchain is a failure, not a skip."""
    return os.environ.get(REQUIRE_ENV, "").strip() == "1"


def unavailable_reason() -> Optional[str]:
    """None if the pinned solc + Foundry (anvil, forge, cast) are usable, else why not."""
    try:
        require_pinned()
        return None
    except (ToolchainMissing, OSError, subprocess.SubprocessError) as exc:
        return f"Foundry/solc toolchain unavailable: {exc}"
