"""Independent evidence-manifest validator.

Recomputes every hash from the files on disk; a missing, altered, extra or
unreferenced file is a hard failure. Checks:
  - manifest.json exists, is canonical JSON, has the expected schema and
    names sha256 as its hash algorithm
  - every inventory entry exists with the recorded size and sha256, the path
    is relative and stays inside the attempt directory, and no file in the
    directory is missing from the inventory
  - every {"artifact", "sha256"} reference anywhere in the manifest matches
    the file on disk and is in the inventory
  - oracle_id == property_id@sha256:(copied oracle file)
  - trusted_set.sha256 recomputed from the copied trusted files
  - every trusted_set entry matches the pinned verification/trusted_set.lock.json
    (read directly here, not via the verifier), and every LIVE locked file
    still matches the lock; an unpinned recipe must be declared unpinned in
    decision.scope
  - route B has >= 2 runs, each with setup/transactions/receipts/observations/
    oracle/attribution files and one trace per window transaction; every JSON
    artifact parses
  - attempt_result.json (if present) references this manifest by sha256

Usage: python -m evidence.validate <attempt_dir>   (exit 0 valid, 1 invalid)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Iterator, List

from .canonical import HASH_ALGORITHM, canonical_sha256, is_canonical, sha256_file
from .manifest import EXCLUDED, MANIFEST_NAME, MANIFEST_SCHEMA, RESULT_NAME

REPO_ROOT = Path(__file__).resolve().parent.parent
LOCK_PATH = REPO_ROOT / "verification" / "trusted_set.lock.json"

ROUTE_B_FILES = ("setup.json", "rpc_log.json", "transactions.json", "receipts.json",
                 "observations.json", "oracle.json", "attribution.json", "window_blocks.json")


class ManifestInvalid(RuntimeError):
    def __init__(self, errors: List[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _refs(node: Any) -> Iterator[Dict[str, Any]]:
    if isinstance(node, dict):
        if "artifact" in node and "sha256" in node:
            yield node
        for value in node.values():
            yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)


def _lock_errors(manifest: Dict[str, Any], entries: List[Dict[str, Any]]) -> List[str]:
    errors: List[str] = []
    try:
        lock_doc = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        lock = {e["path"]: e["sha256"] for e in lock_doc["entries"]}
        glock = {e["path"]: e["sha256"] for e in lock_doc.get("generated", [])}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"trusted_set.lock.json unreadable: {exc}"]
    scope = (manifest.get("decision") or {}).get("scope") or {}
    unpinned_ok = ("verification/cases/", "artifacts/generated/")
    for e in entries:
        path = e.get("path", "")
        if path in lock:
            if e.get("sha256") != lock[path]:
                errors.append(f"trusted file {path} differs from the pinned lock")
        elif path in glock:
            if e.get("sha256") != glock[path]:
                errors.append(f"generated file {path} differs from the generated lock")
        elif e.get("role") == "recipe":
            if scope.get("recipe_pinned") is not False:
                errors.append(f"recipe {path} is not in the lock but the scope does not declare it unpinned")
        elif e.get("role") == "fixture_source" and path.startswith(unpinned_ok):
            if scope.get("recipe_pinned") is not False:
                errors.append(f"source {path} is not in the lock but the scope does not declare it unpinned")
        else:
            errors.append(f"trusted file {path} is not in the lock")
    for path, sha in sorted(lock.items()):
        live = REPO_ROOT / path
        if not live.is_file() or sha256_file(live) != sha:
            errors.append(f"live file {path} differs from the pinned lock")
    # a pinned generated file that is present must still match; absent generated data is not a repo error here
    for path, sha in sorted(glock.items()):
        live = REPO_ROOT / path
        if live.is_file() and sha256_file(live) != sha:
            errors.append(f"live generated file {path} differs from the generated lock")
    return errors


def _safe(name: str) -> bool:
    p = PurePosixPath(name)
    return bool(name) and not p.is_absolute() and ".." not in p.parts and "\\" not in name and ":" not in name


def validate(attempt_dir: Path) -> List[str]:
    attempt_dir = Path(attempt_dir)
    errors: List[str] = []
    mpath = attempt_dir / MANIFEST_NAME
    if not mpath.is_file():
        return [f"{MANIFEST_NAME} missing"]
    raw = mpath.read_bytes()
    if not is_canonical(raw):
        errors.append("manifest is not canonical JSON")
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return errors + [f"manifest does not parse: {exc}"]
    if manifest.get("schema") != MANIFEST_SCHEMA:
        errors.append(f"schema is {manifest.get('schema')!r}")
    if manifest.get("hash_algorithm") != HASH_ALGORITHM:
        errors.append("hash_algorithm must be sha256")

    # ---- inventory -------------------------------------------------------
    listed: Dict[str, Dict[str, Any]] = {}
    for item in manifest.get("artifacts", []):
        name = item.get("artifact", "")
        if not _safe(name):
            errors.append(f"unsafe artifact path {name!r}")
            continue
        listed[name] = item
        path = attempt_dir / name
        if not path.is_file():
            errors.append(f"missing artifact {name}")
            continue
        if path.stat().st_size != item.get("bytes"):
            errors.append(f"size mismatch {name}")
        if sha256_file(path) != item.get("sha256"):
            errors.append(f"sha256 mismatch {name}")
    on_disk = {p.relative_to(attempt_dir).as_posix() for p in attempt_dir.rglob("*") if p.is_file()}
    for extra in sorted(on_disk - set(listed) - EXCLUDED):
        errors.append(f"unlisted file {extra}")
    if not listed:
        errors.append("artifact inventory is empty")

    # ---- every reference -------------------------------------------------
    for r in _refs({k: v for k, v in manifest.items() if k != "artifacts"}):
        name = r["artifact"]
        if name not in listed:
            errors.append(f"reference to unlisted artifact {name}")
        elif listed[name]["sha256"] != r["sha256"]:
            errors.append(f"reference hash differs from inventory for {name}")
        elif (attempt_dir / name).is_file() and sha256_file(attempt_dir / name) != r["sha256"]:
            errors.append(f"reference hash differs from file for {name}")

    # ---- oracle id and trusted set ---------------------------------------
    ts = manifest.get("trusted_set") or {}
    entries = ts.get("entries") or []
    oracle_entries = [e for e in entries if e.get("role") == "oracle"]
    if len(oracle_entries) != 1:
        errors.append("trusted_set must contain exactly one oracle entry")
    else:
        copy = attempt_dir / oracle_entries[0].get("artifact", "")
        if copy.is_file():
            recomputed = f"{manifest.get('property_id')}@sha256:{sha256_file(copy)}"
            if recomputed != manifest.get("oracle_id"):
                errors.append("oracle_id does not match the copied oracle file")
    if entries:
        plain = []
        for e in entries:
            copy = attempt_dir / e.get("artifact", "")
            if copy.is_file() and sha256_file(copy) != e.get("sha256"):
                errors.append(f"trusted file copy altered: {e.get('path')}")
            plain.append({"role": e.get("role"), "path": e.get("path"), "sha256": e.get("sha256")})
        if canonical_sha256(sorted(plain, key=lambda x: x["path"])) != ts.get("sha256") \
                or ts.get("sha256") != manifest.get("trusted_set_sha256"):
            errors.append("trusted_set_sha256 does not match its entries")
    else:
        errors.append("trusted_set entries missing")
    errors.extend(_lock_errors(manifest, entries))

    # ---- route B evidence --------------------------------------------------
    runs = (manifest.get("routes") or {}).get("B") or []
    if len(runs) < 2:
        errors.append(f"route B has {len(runs)} run(s); two fresh replays are required")
    for run in runs:
        base = run.get("dir", "")
        for f in ROUTE_B_FILES:
            if f"{base}/{f}" not in listed:
                errors.append(f"route B run {run.get('run')}: {f} missing from manifest")
        n_tx = run.get("window_tx_count", 0)
        for i in range(n_tx):
            if f"{base}/traces/step-{i}.json" not in listed:
                errors.append(f"route B run {run.get('run')}: trace for tx {i} missing")
    for name in listed:
        if name.endswith(".json") and (attempt_dir / name).is_file():
            try:
                json.loads((attempt_dir / name).read_bytes().decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                errors.append(f"{name} is not valid JSON")

    # ---- result -> manifest link -------------------------------------------
    rpath = attempt_dir / RESULT_NAME
    if rpath.is_file():
        try:
            result = json.loads(rpath.read_bytes().decode("utf-8"))
            mref = result.get("evidence_manifest_ref") or {}
            if mref.get("sha256") != sha256_file(mpath):
                errors.append("attempt_result.json does not reference this manifest's sha256")
        except (UnicodeDecodeError, json.JSONDecodeError):
            errors.append("attempt_result.json is not valid JSON")
    return errors


def validate_or_raise(attempt_dir: Path) -> None:
    errors = validate(attempt_dir)
    if errors:
        raise ManifestInvalid(errors)


def main(argv: List[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m evidence.validate <attempt_dir>", file=sys.stderr)
        return 2
    errors = validate(Path(argv[0]))
    if errors:
        print("INVALID")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("VALID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
