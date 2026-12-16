"""Approved targets: the P1 fixture recipes and the case recipes (verification/cases/*/recipe.*.json).

Case recipes may be UNREVIEWED: they are approved for attempts, but the verifier will not let an
UNREVIEWED recipe confirm, so their outcomes are "replays violated, pending review" at most.

A finding becomes a candidate only if its source bytes hash to the target of
an approved recipe AND its category matches the recipe's property. The join
is by content hash and category, never by file or contract name.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from verification.recipe import REPO_ROOT, load_recipe, reviewed
from verification.toolchain import SOLC_VERSION

RECIPES_DIR = REPO_ROOT / "verification" / "recipes"
CASES_DIR = REPO_ROOT / "verification" / "cases"
GENERATED_DIR = REPO_ROOT / "artifacts" / "generated"

# Which finding category each property can test. A property outside this map
# cannot be reached from a scanner finding.
PROPERTY_CATEGORY = {
    "VAULT-HONEST-SOLVENCY-01": "reentrancy",
    "OWNER-INTEGRITY-01": "access-control",
    "HONEST-DEPOSITOR-SOLVENCY-02": "reentrancy",
    "ACCESS-INTEGRITY-02": "access-control",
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
    kind: str = "fixture"            # fixture | case | variant
    solc: str = SOLC_VERSION
    reviewed: bool = True
    family_id: Optional[str] = None
    review_status: Optional[str] = None   # REVIEWED / AUTO_VALIDATED / UNREVIEWED (cases); None for v1 fixtures


def _recipe_paths(recipes_dir: Path, cases_dir: Optional[Path], include_variants: bool = False
                  ) -> List[Tuple[str, Path]]:
    out = [("fixture", p) for p in sorted(Path(recipes_dir).glob("*.json"))]
    if cases_dir is not None:
        out += [("case", p) for p in sorted(Path(cases_dir).glob("*/recipe.*.json"))]
        if include_variants:
            # P6 paired variants: only accepted ones (verification/cases/<case>/variants/<id>/)
            from verification.variants import accepted_variant_recipes
            out += [("variant", p) for p in accepted_variant_recipes(Path(cases_dir))]
    return out


def load_targets(recipes_dir: Path = RECIPES_DIR, cases_dir: Optional[Path] = CASES_DIR,
                 include_variants: bool = False) -> List[Target]:
    out = []
    for kind, path in _recipe_paths(recipes_dir, cases_dir, include_variants):
        r = load_recipe(path)
        pid = r["property_id"]
        if pid not in PROPERTY_CATEGORY:
            continue
        src = REPO_ROOT / r["target"]["source"]
        case_id = r["case_id"]
        out.append(Target(case_id=case_id, recipe_path=r.path, property_id=pid,
                          category=PROPERTY_CATEGORY[pid], source_path=src, source_id=source_id(src),
                          contract=r["target"]["contract"], variant=r.data.get("variant", ""),
                          seed_finding_id=r["finding_id"], kind=kind,
                          solc=r["target"].get("solc") or SOLC_VERSION, reviewed=reviewed(r),
                          family_id=r.data.get("family_id"),
                          review_status=(r.data.get("review") or {}).get("status")))
    return out


def generated_target(recipe_path: Path) -> Optional[Target]:
    """A Target for one generated recipe's ORIGINAL side (kind "generated"). None if its property is
    outside PROPERTY_CATEGORY. Join remains by source sha256 + category."""
    r = load_recipe(recipe_path)
    pid = r["property_id"]
    if pid not in PROPERTY_CATEGORY:
        return None
    src = REPO_ROOT / r["target"]["source"]
    return Target(case_id=r["case_id"], recipe_path=r.path, property_id=pid, category=PROPERTY_CATEGORY[pid],
                  source_path=src, source_id=source_id(src), contract=r["target"]["contract"],
                  variant=r.data.get("variant", ""), seed_finding_id=r["finding_id"], kind="generated",
                  solc=r["target"].get("solc") or SOLC_VERSION, reviewed=reviewed(r),
                  family_id=r.data.get("family_id"), review_status=(r.data.get("review") or {}).get("status"))


def load_generated_targets(gen_root: Path = GENERATED_DIR) -> List[Target]:
    """Original-side targets for every generated recipe under the data dir (control recipes excluded)."""
    out = []
    for path in sorted(Path(gen_root).glob("*/recipe.json")) if Path(gen_root).is_dir() else []:
        t = generated_target(path)
        if t is not None:
            out.append(t)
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
