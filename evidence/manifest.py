"""Evidence manifest builder (amasca.evidence-manifest/v1).

The manifest is canonical JSON (evidence.canonical). Every artifact reference
is a dict {"artifact": <attempt-relative POSIX path>, "sha256": <hex>}, and
the "artifacts" inventory lists every file in the attempt directory except
manifest.json itself and attempt_result.json (which points AT the manifest by
hash, so it cannot be inside it without a circular hash).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from .canonical import CANONICAL_FORM, HASH_ALGORITHM, sha256_file, write_canonical

MANIFEST_SCHEMA = "amasca.evidence-manifest/v1"
MANIFEST_NAME = "manifest.json"
RESULT_NAME = "attempt_result.json"
EXCLUDED = {MANIFEST_NAME, RESULT_NAME}


def rel(attempt_dir: Path, path: Path) -> str:
    return Path(path).resolve().relative_to(Path(attempt_dir).resolve()).as_posix()


def ref(attempt_dir: Path, path: Path, **extra: Any) -> Dict[str, Any]:
    """Artifact reference with its sha256 recomputed from disk now."""
    return {"artifact": rel(attempt_dir, path), "sha256": sha256_file(path), **extra}


def inventory(attempt_dir: Path) -> List[Dict[str, Any]]:
    attempt_dir = Path(attempt_dir)
    items = []
    for path in sorted(p for p in attempt_dir.rglob("*") if p.is_file()):
        name = rel(attempt_dir, path)
        if name in EXCLUDED:
            continue
        items.append({"artifact": name, "sha256": sha256_file(path), "bytes": path.stat().st_size})
    return items


def write_manifest(attempt_dir: Path, body: Dict[str, Any]) -> str:
    """Add header + inventory to body, write manifest.json, return its sha256."""
    manifest = dict(body)
    manifest.update({
        "schema": MANIFEST_SCHEMA,
        "canonical_form": CANONICAL_FORM,
        "hash_algorithm": HASH_ALGORITHM,
        "artifacts": inventory(attempt_dir),
    })
    return write_canonical(Path(attempt_dir) / MANIFEST_NAME, manifest)
