"""Property registry and content-addressed oracle ids.

oracle_id = PROPERTY_ID + "@sha256:" + sha256(bytes of the oracle file).
The hash is over the raw file bytes; verification/.gitattributes pins these
files to LF so a Windows checkout produces the same id.
"""

from __future__ import annotations

import hashlib
import importlib
from pathlib import Path
from types import ModuleType
from typing import Dict

_MODULES = {
    "VAULT-HONEST-SOLVENCY-01": "vault_honest_solvency",
    "OWNER-INTEGRITY-01": "owner_integrity",
    "HONEST-DEPOSITOR-SOLVENCY-02": "honest_solvency",
    "ACCESS-INTEGRITY-02": "access_integrity",
}

PROPERTY_IDS = tuple(_MODULES)


def oracle_module(property_id: str) -> ModuleType:
    try:
        name = _MODULES[property_id]
    except KeyError as exc:
        raise KeyError(f"unknown property {property_id!r}") from exc
    module = importlib.import_module(f"{__name__}.{name}")
    if module.PROPERTY_ID != property_id:
        raise RuntimeError(f"{module.__file__} declares {module.PROPERTY_ID}, expected {property_id}")
    return module


def oracle_path(property_id: str) -> Path:
    return Path(oracle_module(property_id).__file__)


def file_oracle_id(property_id: str, path: Path) -> str:
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return f"{property_id}@sha256:{digest}"


def oracle_id(property_id: str) -> str:
    return file_oracle_id(property_id, oracle_path(property_id))


def all_oracle_ids() -> Dict[str, str]:
    return {pid: oracle_id(pid) for pid in PROPERTY_IDS}
