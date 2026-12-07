"""Compile Solidity sources with a pinned solc via standard JSON.

The default is solc 0.8.28 / cancun. A case recipe may name another pinned
version (target.solc) and optionally an EVM target (target.evm_version);
otherwise that compiler's own default applies. In container mode
(verification.sandbox) solc runs in a no-network container. Output stays in
memory; nothing is written to exploits/ (the generated-code workspace) or
anywhere else. Builds are cached in-process by (source sha256, contract,
compiler, settings, isolation mode).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional, Tuple

from . import sandbox
from .toolchain import SOLC_VERSION, evm_version_for, host_reported_version, host_solc_for_build

_CACHE: Dict[Tuple[str, ...], "Artifact"] = {}
SOLC_TIMEOUT_S = 120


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
    runtime_bytecode: str = "0x"  # 0x-prefixed deployed code
    settings: Dict = field(default_factory=dict)  # solc standard-JSON settings used
    solc_version: str = SOLC_VERSION
    solc_long_version: str = ""

    def build_record(self) -> Dict:
        """Hashable description of this build (for evidence)."""
        return {
            "contract": self.contract,
            "source_sha256": self.source_sha256,
            "solc_version": self.solc_long_version or self.solc_version,
            "solc_settings": self.settings,
            "abi": self.abi,
            "creation_bytecode": self.bytecode,
            "creation_bytecode_sha256": hashlib.sha256(bytes.fromhex(self.bytecode[2:])).hexdigest(),
            "runtime_bytecode": self.runtime_bytecode,
            "runtime_bytecode_sha256": hashlib.sha256(bytes.fromhex(self.runtime_bytecode[2:])).hexdigest(),
            "method_identifiers": self.selectors,
        }


def compile_contract(source: Path, contract: str, solc_version: Optional[str] = None,
                     evm_version: Optional[str] = None) -> Artifact:
    source = Path(source)
    text = source.read_text(encoding="utf-8")
    version = solc_version or SOLC_VERSION
    evm = evm_version or evm_version_for(version)
    settings: Dict = {"optimizer": {"enabled": True, "runs": 200}}
    if evm:
        settings["evmVersion"] = evm
    settings["outputSelection"] = {"*": {"*": ["abi", "evm.bytecode.object",
                                               "evm.deployedBytecode.object", "evm.methodIdentifiers"]}}
    request = {"language": "Solidity", "sources": {source.name: {"content": text}}, "settings": settings}
    key = (hashlib.sha256(text.encode("utf-8")).hexdigest(), source.name, contract, version,
           json.dumps(settings, sort_keys=True), sandbox.mode())
    if key in _CACHE:
        return _CACHE[key]
    if sandbox.mode() == "container":
        reported = sandbox.solc_reported_version(version)
        proc = sandbox.run_solc(version, json.dumps(request), SOLC_TIMEOUT_S)
    else:
        binary = host_solc_for_build(version)
        reported = host_reported_version(version)
        proc = subprocess.run([binary, "--standard-json"], input=json.dumps(request),
                              capture_output=True, text=True, timeout=SOLC_TIMEOUT_S)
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
    art = Artifact(
        contract=contract,
        source_path=str(source),
        source_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        abi=unit["abi"],
        bytecode="0x" + code,
        selectors=dict(unit["evm"]["methodIdentifiers"]),
        runtime_bytecode="0x" + unit["evm"]["deployedBytecode"]["object"],
        settings=request["settings"],
        solc_version=version,
        solc_long_version=reported,          # measured from the binary that ran, never the pin
    )
    _CACHE[key] = art
    return art
