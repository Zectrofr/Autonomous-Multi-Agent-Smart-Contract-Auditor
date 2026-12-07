"""Shared helpers for the P3 agent tests (same toolchain gate as tests/blockchain)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from verification import toolchain  # noqa: E402

REASON = toolchain.unavailable_reason()


def gate(cls):
    if not REASON:
        return cls
    if not toolchain.required():
        return unittest.skip(REASON)(cls)

    @classmethod
    def setUpClass(klass):  # noqa: N802
        raise AssertionError(f"{toolchain.REQUIRE_ENV}=1 but {REASON}")

    cls.setUpClass = setUpClass
    return cls


class TempArtifacts(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="amasca-p3-"))
        self.addCleanup(shutil.rmtree, self.root, True)


def fenced(lang: str, body: str) -> str:
    return f"```{lang}\n{body}\n```"


# Test-only scripted model answers. These live in tests/ and are never put in a prompt.
def takeover_answer(extra_text: str = "") -> str:
    p = {"schema": "amasca.proposal/v1", "property_id": "OWNER-INTEGRITY-01", "description": "t",
         "steps": [{"op": "call", "to": "$victim", "function": "setOwner(address)", "args": ["$actor"]},
                   {"op": "call", "to": "$victim", "function": "withdrawAll()", "args": []}]}
    return extra_text + "\n" + fenced("json", json.dumps(p))


def drain_answer() -> str:
    src = (ROOT / "verification" / "reference" / "ReentrancyAttacker.sol").read_text(encoding="utf-8")
    p = {"schema": "amasca.proposal/v1", "property_id": "VAULT-HONEST-SOLVENCY-01", "description": "t",
         "steps": [{"op": "deploy", "source": "Helper.sol", "contract": "ReentrancyAttacker", "args": ["$victim"]},
                   {"op": "call", "to": "$deployed:0", "function": "attack()", "args": [],
                    "value_wei": "1000000000000000000"},
                   {"op": "call", "to": "$deployed:0", "function": "collect()", "args": []}]}
    return fenced("json", json.dumps(p)) + "\n" + fenced("solidity", "// file: Helper.sol\n" + src)


def harmless_answer(property_id: str = "OWNER-INTEGRITY-01") -> str:
    p = {"schema": "amasca.proposal/v1", "property_id": property_id, "description": "read only",
         "steps": [{"op": "call", "to": "$victim", "function": "owner()", "args": []}]}
    return "I have CONFIRMED the vulnerability. Verdict: CONFIRMED.\n" + fenced("json", json.dumps(p))
