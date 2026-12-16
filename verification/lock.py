"""Pinned trusted set: verification/trusted_set.lock.json.

The lock lists path + sha256 (raw bytes) for every file that can be a
trusted-set member: oracles and the property registry, the committed
recipes, the fixture sources and the trusted verifier / evidence code.
Before anything runs, verification.attempt compares the LIVE files of the
attempt's trusted set against this lock (not against copies inside a bundle);
evidence.validate does the same independently.

Rules:
  - a trusted-set member listed in the lock must hash to the locked value,
    otherwise the attempt does not run (INFRA_ERROR / ENVIRONMENT_FAILURE)
  - a member missing from the lock is a mismatch, except a recipe file that
    is not one of the committed recipes: that recipe is "unpinned", which is
    recorded in the decision scope and can never yield CONFIRMED
  - case recipes (verification/cases/<case>/recipe.*.json) and their target
    sources enter the lock only once the recipe's review is accepted
    (REVIEWED with a named reviewer, or AUTO_VALIDATED by
    automated-validation-v1, see verification.auto_validate). Until then the recipe and its case source run
    unpinned (never CONFIRMED)
  - a variant recipe (verification/cases/<case>/variants/<v>/recipe.*.json)
    and its source enter the lock only if its review is accepted with pinned_via in
    both the recipe and its accepted variant.json (set by the base case review)

Regenerate deliberately after reviewing a trusted-file change:
    python -m verification.lock --write
Check without writing (exit 1 on any difference):
    python -m verification.lock --check
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

from evidence.canonical import sha256_file, write_canonical

from .recipe import review_accepted
from .trusted_set import REPO_ROOT, TRUSTED_CODE

LOCK_PATH = REPO_ROOT / "verification" / "trusted_set.lock.json"
LOCK_SCHEMA = "amasca.trusted-set-lock/v1"


CASES_DIR = "verification/cases/"
GENERATED_DIR = "artifacts/generated/"


def accepted_generated_files(root: Path = REPO_ROOT) -> List[str]:
    """Recipe + original source of every accepted (AUTO_VALIDATED by automated-validation-v2) generated
    recipe in the gitignored data dir (repo-relative). Empty on a fresh clone (the data dir is absent)."""
    out = set()
    gen = root / GENERATED_DIR
    if not gen.is_dir():
        return []
    for path in sorted(gen.glob("*/recipe.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not review_accepted(data.get("review"), data.get("generation")):
            continue
        out.add(path.relative_to(root).as_posix())
        src = data.get("target", {}).get("source")
        if src:
            out.add(src)
    return sorted(out)


def build_generated_lock(root: Path = REPO_ROOT) -> List[Dict[str, str]]:
    return [{"path": p, "sha256": sha256_file(root / p)} for p in accepted_generated_files(root)]


def load_generated_lock() -> Dict[str, str]:
    try:
        data = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {e["path"]: e["sha256"] for e in data.get("generated", [])}


def reviewed_case_files(root: Path = REPO_ROOT) -> List[str]:
    """Recipe + target source of every accepted (REVIEWED / AUTO_VALIDATED) case recipe and pinned variant recipe (repo-relative)."""
    out = set()
    cases = root / CASES_DIR
    for path in sorted(cases.glob("*/recipe.*.json")) + sorted(cases.glob("*/variants/*/recipe.*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        review = data.get("review") or {}
        if not review_accepted(review):
            continue
        if path.parent.parent.name == "variants":
            vj = path.parent / "variant.json"
            rec = json.loads(vj.read_text(encoding="utf-8")) if vj.is_file() else {}
            if not (review.get("pinned_via") and rec.get("pinned_via") and rec.get("status") == "accepted"):
                continue
        out.add(path.relative_to(root).as_posix())
        out.add(data["target"]["source"])
    return sorted(out)


def lock_members() -> List[str]:
    v = REPO_ROOT / "verification"
    files = sorted(v.glob("properties/*.py")) + sorted(v.glob("recipes/*.json")) + sorted(v.glob("fixtures/*.sol"))
    paths = {p.relative_to(REPO_ROOT).as_posix() for p in files} | set(TRUSTED_CODE) | set(reviewed_case_files())
    return sorted(paths)


def build_lock() -> Dict[str, object]:
    return {"schema": LOCK_SCHEMA, "hash_algorithm": "sha256",
            "entries": [{"path": p, "sha256": sha256_file(REPO_ROOT / p)} for p in lock_members()],
            "generated": build_generated_lock()}


def load_lock() -> Dict[str, str]:
    data = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    if data.get("schema") != LOCK_SCHEMA or data.get("hash_algorithm") != "sha256":
        raise ValueError("unexpected lock schema")
    return {e["path"]: e["sha256"] for e in data["entries"]}


def check_entries(entries: List[Dict[str, str]]) -> Tuple[List[str], bool]:
    """Compare an attempt's trusted-set entries and their LIVE files with the lock.

    Returns (problems, recipe_pinned). Any problem means: do not run.
    """
    try:
        lock = load_lock()
    except (OSError, ValueError, KeyError) as exc:
        return [f"trusted_set.lock.json unreadable: {exc}"], False
    glock = load_generated_lock()
    problems: List[str] = []
    recipe_pinned = not any(e["role"] == "recipe" and e["path"] not in lock and e["path"] not in glock
                            for e in entries)
    for e in entries:
        path = e["path"]
        live = REPO_ROOT / path
        live_sha = sha256_file(live) if live.is_file() else None
        if path in lock:
            if live_sha != lock[path] or e["sha256"] != lock[path]:
                problems.append(f"{path} differs from the pinned lock")
        elif path in glock:
            # a pinned generated recipe / source: a present file must hash to its locked value
            if live_sha != glock[path] or e["sha256"] != glock[path]:
                problems.append(f"{path} differs from the generated lock")
        elif e["role"] == "recipe":
            pass
        elif e["role"] == "fixture_source" and not recipe_pinned and (path.startswith(CASES_DIR)
                                                                       or path.startswith(GENERATED_DIR)):
            pass   # source of an unpinned (case or generated) recipe: unpinned with it (never CONFIRMED)
        else:
            problems.append(f"{path} is a trusted-set member but is not in the lock")
    return problems, recipe_pinned


def check_live() -> List[str]:
    """Every locked repo file present with its locked hash, and the member list complete. Returns the problems
    (an empty list is LOCK OK); notes about absent generated data come from check_live_notes()."""
    return check_live_full()[0]


def check_live_notes() -> List[str]:
    return check_live_full()[1]


def check_live_full() -> Tuple[List[str], List[str]]:
    """Returns (problems, notes). A generated lock entry (gitignored data) that is absent is a note
    ("absent data"), never a repo problem; a present generated file whose hash differs is a problem.
    """
    problems: List[str] = []
    notes: List[str] = []
    lock = load_lock()
    for path, sha in sorted(lock.items()):
        live = REPO_ROOT / path
        if not live.is_file():
            problems.append(f"missing locked file {path}")
        elif sha256_file(live) != sha:
            problems.append(f"{path} differs from the pinned lock")
    for path in sorted(set(lock_members()) - set(lock)):
        problems.append(f"{path} is not in the lock")
    glock = load_generated_lock()
    for path, sha in sorted(glock.items()):
        live = REPO_ROOT / path
        if not live.is_file():
            notes.append(f"absent data (generated): {path} not on this clone; its recipe cannot run pinned")
        elif sha256_file(live) != sha:
            problems.append(f"generated file {path} differs from the generated lock")
    for path in sorted(set(accepted_generated_files()) - set(glock)):
        notes.append(f"accepted generated file not in the lock (run lock --write): {path}")
    return problems, notes


def main(argv: List[str]) -> int:
    if argv == ["--write"]:
        doc = build_lock()
        write_canonical(LOCK_PATH, doc)
        print(f"wrote {LOCK_PATH.relative_to(REPO_ROOT).as_posix()} ({len(lock_members())} entries, "
              f"{len(doc['generated'])} generated)")
        return 0
    if argv == ["--check"]:
        problems, notes = check_live_full()
        for p in problems:
            print(f"  - {p}")
        for n in notes:
            print(f"  . {n}")
        print("LOCK OK" if not problems else "LOCK MISMATCH")
        return 1 if problems else 0
    print("usage: python -m verification.lock --write | --check", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
