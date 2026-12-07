"""Approved targets: the fixtures that have a trusted recipe.

A finding becomes a candidate only if its source bytes hash to the target of
an approved recipe AND its category matches the recipe's property. The join
is by content hash and category, never by file or contract name.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from verification.recipe import REPO_ROOT, load_recipe

RECIPES_DIR = REPO_ROOT / "verification" / "recipes"

# Which finding category each property can test. A property outside this map
# cannot be reached from a scanner finding.
PROPERTY_CATEGORY = {
    "VAULT-HONEST-SOLVENCY-01": "reentrancy",
    "OWNER-INTEGRITY-01": "access-control",
}


def source_id(path: Path) -> str:
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


@dataclass(frozen=True)
class Target:
    case_id: str
    recipe_path: Path
    property_id: str
    category: str
    source_path: Path
    source_id: str
    contract: str
    variant: str
    seed_finding_id: str


def load_targets(recipes_dir: Path = RECIPES_DIR) -> List[Target]:
    out = []
    for path in sorted(Path(recipes_dir).glob("*.json")):
        r = load_recipe(path)
        pid = r["property_id"]
        if pid not in PROPERTY_CATEGORY:
            continue
        src = REPO_ROOT / r["target"]["source"]
        out.append(Target(case_id=r["case_id"], recipe_path=r.path, property_id=pid,
                          category=PROPERTY_CATEGORY[pid], source_path=src, source_id=source_id(src),
                          contract=r["target"]["contract"], variant=r.data.get("variant", ""),
                          seed_finding_id=r["finding_id"]))
    return out


def index(targets: List[Target]) -> Dict[Tuple[str, str], Target]:
    idx: Dict[Tuple[str, str], Target] = {}
    for t in targets:
        key = (t.source_id, t.category)
        if key in idx:
            raise ValueError(f"two recipes for one source and category: {idx[key].case_id}, {t.case_id}")
        idx[key] = t
    return idx


def match(finding: dict, idx: Dict[Tuple[str, str], Target]) -> Optional[Target]:
    return idx.get((finding["source_id"], finding["category"]))
