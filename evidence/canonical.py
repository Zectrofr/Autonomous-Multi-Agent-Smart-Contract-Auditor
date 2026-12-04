"""Canonical JSON encoding and hashing (amasca.canonical-json/v1).

Rules: keys sorted, UTF-8 (no ASCII escaping), 2-space indent, LF line
endings, exactly one trailing LF. Hash algorithm is named explicitly as
"sha256" wherever a digest is recorded.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

CANONICAL_FORM = "amasca.canonical-json/v1"
HASH_ALGORITHM = "sha256"


def canonical_bytes(obj: Any) -> bytes:
    text = json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)
    return (text.replace("\r\n", "\n") + "\n").encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def canonical_sha256(obj: Any) -> str:
    return sha256_bytes(canonical_bytes(obj))


def write_canonical(path: Path, obj: Any) -> str:
    """Write obj as canonical JSON (binary mode, so no CRLF). Returns its sha256."""
    data = canonical_bytes(obj)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return sha256_bytes(data)


def is_canonical(data: bytes) -> bool:
    try:
        return canonical_bytes(json.loads(data.decode("utf-8"))) == data
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
