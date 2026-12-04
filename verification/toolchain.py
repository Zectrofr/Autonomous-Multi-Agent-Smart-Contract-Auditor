"""Locate and identify the pinned toolchain (Foundry 1.8.1, solc 0.8.28).

Resolution order for each binary: environment override, PATH, the standard
install location. Nothing is downloaded here; a missing tool raises
ToolchainMissing so tests can skip with a clear message.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Optional

SOLC_VERSION = "0.8.28"
FOUNDRY_VERSION = "1.8.1"
EVM_VERSION = "cancun"  # pinned for both solc output and the anvil hardfork

_EXE = ".exe" if os.name == "nt" else ""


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


def solc_bin() -> str:
    """Path to solc 0.8.28 (svm layout used by Foundry)."""
    appdata = os.environ.get("APPDATA")
    roots = [Path(appdata) / "svm" if appdata else None,
             Path.home() / ".svm", Path.home() / ".local" / "share" / "svm"]
    # svm on Windows stores the binary without an .exe suffix.
    names = [f"solc-{SOLC_VERSION}", f"solc-{SOLC_VERSION}.exe"]
    found = _first_existing([os.environ.get("AMASCA_SOLC")] + [
        root / SOLC_VERSION / name for root in roots if root for name in names
    ])
    if not found:
        raise ToolchainMissing(
            f"solc {SOLC_VERSION} not found (set AMASCA_SOLC, or run `forge build` once so svm installs it)"
        )
    return found


def _version_line(path: str) -> str:
    out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30)
    return out.stdout.strip()


def solc_version() -> str:
    text = _version_line(solc_bin())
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
