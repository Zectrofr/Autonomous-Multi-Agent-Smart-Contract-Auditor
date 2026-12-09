"""Benchmark locations are annotations, never automatic exploitability labels."""
from __future__ import annotations
import json
import warnings
from pathlib import Path
from typing import Dict, Optional, Set

def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent

def load_bug_lines(corpus_dir: Path) -> Dict[str, Set[int]]:
    result = {}
    for path in sorted(corpus_dir.glob("*.labels.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            lines = doc["bug_lines"]
            if not isinstance(lines, list) or any(type(n) is not int or n <= 0 for n in lines):
                raise ValueError("bug_lines must contain positive integer lines")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            warnings.warn(f"Unusable annotation {path.name}: {exc}", stacklevel=2)
            continue
        result[path.name[:-len(".labels.json")]] = set(lines)
    return result

def annotation_overlap(contract: str, line: int, bug_lines: Dict[str, Set[int]]) -> Optional[bool]:
    """False is non-overlap, not a negative security label."""
    if contract not in bug_lines or line <= 0:
        return None
    return line in bug_lines[contract]

def solidifi_truth(contract: str, line: int, bug_lines: Dict[str, Set[int]]) -> Optional[int]:
    """Compatibility entrypoint: overlap alone supplies no binary security truth.

    Both overlapping and unmatched findings require property/category matching
    and independent adjudication. Use annotation_overlap for descriptive counts.
    """
    return None
