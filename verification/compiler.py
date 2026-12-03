"""Compile Solidity sources with the pinned solc via standard JSON.

Output stays in memory; nothing is written to exploits/ (the generated-code
workspace) or anywhere else.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

from .toolchain import EVM_VERSION, solc_bin


class CompileError(RuntimeError):
    pass


@dataclass(frozen=True)
class Artifact:
    contract: str
    source_path: str
    source_sha256: str
    abi: list
    bytecode: str               # 0x-prefixed creation code
    selectors: Dict[str, str]   # "withdraw()" -> "3ccfd60b"


def compile_contract(source: Path, contract: str) -> Artifact:
    source = Path(source)
    text = source.read_text(encoding="utf-8")
    request = {
        "language": "Solidity",
        "sources": {source.name: {"content": text}},
        "settings": {
            "optimizer": {"enabled": True, "runs": 200},
            "evmVersion": EVM_VERSION,
            "outputSelection": {"*": {"*": ["abi", "evm.bytecode.object", "evm.methodIdentifiers"]}},
        },
    }
    proc = subprocess.run(
        [solc_bin(), "--standard-json"],
        input=json.dumps(request), capture_output=True, text=True, timeout=120,
    )
    try:
        output = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise CompileError(f"solc gave no JSON: {proc.stderr.strip()}") from exc
    errors = [e for e in output.get("errors", []) if e.get("severity") == "error"]
    if errors:
        raise CompileError("; ".join(e.get("formattedMessage", e.get("message", "")) for e in errors))
    try:
        unit = output["contracts"][source.name][contract]
    except KeyError as exc:
        raise CompileError(f"{contract} not found in {source}") from exc
    code = unit["evm"]["bytecode"]["object"]
    if not code:
        raise CompileError(f"{contract} has no creation bytecode (abstract or interface?)")
    return Artifact(
        contract=contract,
        source_path=str(source),
        source_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        abi=unit["abi"],
        bytecode="0x" + code,
        selectors=dict(unit["evm"]["methodIdentifiers"]),
    )
