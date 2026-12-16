"""Minimal ABI encoding for the types the fixtures and cases use.

Selectors come from solc's methodIdentifiers (no keccak needed here).
Supported argument types: address, uint256 and the narrower uintN (N = 8..248, range-checked),
bool (static), and bytes / string (dynamic, given as a 0x-prefixed even-length hex string; a string
is its UTF-8 bytes, encoded exactly like bytes).
"""

from __future__ import annotations

import re
from typing import List, Sequence

_SIG = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\(([^()]*)\)$")
UINT_N = {f"uint{n}" for n in range(8, 257, 8)}
SUPPORTED = {"address", "bool", "bytes", "string"} | UINT_N
DYNAMIC = {"bytes", "string"}


class AbiError(ValueError):
    pass


def param_types(signature: str) -> List[str]:
    match = _SIG.match(signature)
    if not match:
        raise AbiError(f"bad function signature: {signature!r}")
    inner = match.group(2).strip()
    types = [t.strip() for t in inner.split(",")] if inner else []
    for t in types:
        if t not in SUPPORTED:
            raise AbiError(f"unsupported ABI type {t!r} in {signature}")
    return types


def constructor_types(abi: list) -> List[str]:
    for entry in abi:
        if entry.get("type") == "constructor":
            types = [i["type"] for i in entry.get("inputs", [])]
            for t in types:
                if t not in SUPPORTED:
                    raise AbiError(f"unsupported constructor type {t!r}")
            return types
    return []


def encode_word(abi_type: str, value) -> str:
    if abi_type == "address":
        if not isinstance(value, str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}", value):
            raise AbiError(f"bad address {value!r}")
        return value[2:].lower().rjust(64, "0")
    if abi_type in UINT_N:
        bits = int(abi_type[4:])
        if isinstance(value, bool):
            raise AbiError(f"bad {abi_type} {value!r}")
        try:
            number = int(value)
        except (TypeError, ValueError):
            # a malformed argument is a rejected step, never a crash of the attempt
            raise AbiError(f"bad {abi_type} {value!r}") from None
        if number < 0 or number >= 2 ** bits:
            raise AbiError(f"{abi_type} out of range: {value!r}")
        return format(number, "064x")
    if abi_type == "bool":
        if value not in (True, False, "true", "false"):
            raise AbiError(f"bad bool {value!r}")
        return format(1 if value in (True, "true") else 0, "064x")
    raise AbiError(f"unsupported type {abi_type}")


def _bytes_hex(value) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"0x([0-9a-fA-F]{2})*", value):
        raise AbiError(f"bad bytes value {value!r} (0x-prefixed even-length hex)")
    return value[2:].lower()


def encode_args(types: Sequence[str], values: Sequence) -> str:
    if len(types) != len(values):
        raise AbiError(f"expected {len(types)} args, got {len(values)}")
    head, tail = [], []
    tail_offset = 32 * len(types)
    for t, v in zip(types, values):
        if t in DYNAMIC:
            data = _bytes_hex(v)
            n = len(data) // 2
            padded = data + "0" * ((-len(data)) % 64)
            head.append(format(tail_offset, "064x"))
            tail.append(format(n, "064x") + padded)
            tail_offset += 32 + len(padded) // 2
        else:
            head.append(encode_word(t, v))
    return "".join(head) + "".join(tail)


def decode_uint(data: str) -> int:
    return int(data, 16) if data and data != "0x" else 0


def decode_address(data: str) -> str:
    if not data or len(data) < 42:
        raise AbiError(f"cannot decode address from {data!r}")
    return "0x" + data[-40:].lower()
