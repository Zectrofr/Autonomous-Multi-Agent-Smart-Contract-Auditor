"""Verifier labels: ReviewedLabel records (schema 0.1.0-proposal) from verifier exports, as versioned snapshots.

    python -m evidence.labels build [--exports DIR ...] [--artifacts-root DIR] [--labels-root DIR] [--no-inherit]
    python -m evidence.labels show [--labels-root DIR] [--version N]

Input: one or more export directories written by evidence.export (attempts.jsonl + index.json), each
inside its run directory (<run>/export/). With no --exports, every export under the artifacts root is
used (<root>/<run>/export/ and the batch layout <root>/<batch>/<target>/export/).

Rule (RULE_VERSION), per AttemptResult:
  CONFIRMED                + valid evidence manifest + accepted recipe review   -> POSITIVE candidate
  VERIFIED_NEGATIVE_SCOPE  + valid evidence manifest + accepted recipe review   -> NEGATIVE_SCOPE candidate
  anything else (UNCONFIRMED, null verdict, missing / invalid manifest,
  UNREVIEWED recipe, schema-invalid record)                                     -> no candidate
"Valid manifest": the file named by evidence_manifest_ref exists, its sha256 equals the reference, it names
the same attempt / finding / verdict, and evidence.validate (the independent validator, which also checks the
live trusted-set lock) reports no error. "Accepted recipe": the recipe entry of the manifest's trusted set; its
copy inside the attempt directory must hash to that entry, and its review must pass
verification.recipe.review_accepted (REVIEWED by a person or AUTO_VALIDATED). A v1 fixture recipe counts as
reviewed, exactly as the verifier's own gate (verification.recipe.reviewed) treats it.

Per finding (joined by finding_id, with the source sha256 from the run's scan records or the manifest; never
by file or contract name), over every attempt in every export:
  candidates {POSITIVE}        -> label POSITIVE, review_status APPROVED, attempt_ids = supporting attempts
  candidates {NEGATIVE_SCOPE}  -> label NEGATIVE_SCOPE, APPROVED
  both                         -> conflict: excluded from labels.jsonl, counted
  one finding_id, two sources  -> conflict (source): excluded, counted
  supporting attempts with different scopes -> conflict (scope): excluded, counted
  no candidate                 -> UNLABELED, review_status PENDING, attempt_ids = all its attempts
Unknown, failed, timed-out, untested and unconfirmed attempts never become NEGATIVE_SCOPE.

Attempt ids are qualified with the source run ("<run>/<attempt_id>") because attempt ids repeat across runs.
label_source.kind is EXECUTION_REVIEW (the schema's enum); reviewer_id is "verifier" and reviewed_at is the
verifier's manifest time for approved labels.

Snapshot: <labels_root>/v<N>/ with labels.jsonl, decisions.jsonl (one row per attempt and the rule outcome)
and manifest.json (counts by label_value, family and split, conflicts, labels sha256, parent version, sources
with their export sha256s, rule version). An existing version is never overwritten; the next build is N+1.
Family: the recipe's family_id (from the sha-checked recipe copy in the attempt's evidence); split: the P4
scan set (data/splits/p4-scan-set.json.gz) row whose raw_sha256 equals the source sha256. Either one missing
is "unassigned" (never guessed).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from evidence.canonical import canonical_sha256, sha256_file, write_canonical
from schemas.proposal_validation import validate_proposal

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ARTIFACTS = REPO_ROOT / "artifacts"
DEFAULT_LABELS_ROOT = DEFAULT_ARTIFACTS / "labels"
SCAN_SET = REPO_ROOT / "data" / "splits" / "p4-scan-set.json.gz"

RULE_VERSION = "verifier-labels-v1"
SNAPSHOT_SCHEMA = "amasca.label-snapshot/v1"
SCHEMA_VERSION = "0.1.0-proposal"
LABEL_SOURCE_KIND = "EXECUTION_REVIEW"
REVIEWER_ID = "verifier"
UNASSIGNED = "unassigned"
UNKNOWN = "unknown"

POSITIVE, NEGATIVE_SCOPE, UNLABELED = "POSITIVE", "NEGATIVE_SCOPE", "UNLABELED"
CANDIDATE_OF = {"CONFIRMED": POSITIVE, "VERIFIED_NEGATIVE_SCOPE": NEGATIVE_SCOPE}

Validator = Callable[[Path], List[str]]


class LabelError(RuntimeError):
    pass


# ---------------------------------------------------------------------------------------------
# inputs
# ---------------------------------------------------------------------------------------------

def find_exports(artifacts_root: Path) -> List[Path]:
    """Export dirs under the artifacts root: <root>/<run>/export and <root>/<batch>/<target>/export."""
    root = Path(artifacts_root)
    found = set()
    for pattern in ("*/export/attempts.jsonl", "*/*/export/attempts.jsonl"):
        for p in root.glob(pattern):
            rel = p.relative_to(root).parts
            if rel[0] == "labels":
                continue
            if (p.parent / "index.json").is_file():
                found.add(p.parent.resolve())
    return sorted(found, key=lambda p: p.as_posix())


def _source_key(export_dir: Path, artifacts_root: Path, index: Dict[str, Any]) -> str:
    run_dir = Path(export_dir).resolve().parent
    try:
        return run_dir.relative_to(Path(artifacts_root).resolve()).as_posix()
    except ValueError:
        return str(index.get("run_id") or run_dir.name)


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _run_findings(run_dir: Path) -> Dict[str, Dict[str, Any]]:
    """finding_id -> {source_id, build_id} from the run's own scan records (shared or internal form)."""
    out: Dict[str, Dict[str, Any]] = {}
    shared = run_dir / "scan" / "findings.shared.jsonl"
    internal = run_dir / "scan" / "findings.json"
    rows: List[Dict[str, Any]] = []
    if shared.is_file():
        rows = _read_jsonl(shared)
    elif internal.is_file():
        doc = json.loads(internal.read_text(encoding="utf-8"))
        rows = doc if isinstance(doc, list) else doc.get("findings", [])
    for f in rows:
        if f.get("finding_id"):
            out[f["finding_id"]] = {"source_id": f.get("source_id"), "build_id": f.get("build_id")}
    return out


def load_split_index(path: Path = SCAN_SET) -> Dict[str, str]:
    """raw source sha256 -> split, from the P4 scan set. Missing file: empty (everything unassigned)."""
    path = Path(path)
    if not path.is_file():
        return {}
    doc = json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
    fields = doc["fields"]
    i_raw, i_split = fields.index("raw_sha256"), fields.index("split")
    return {row[i_raw]: row[i_split] for row in doc["rows"]}


# ---------------------------------------------------------------------------------------------
# per-attempt rule
# ---------------------------------------------------------------------------------------------

def _default_validator(attempt_dir: Path) -> List[str]:
    from evidence.validate import validate
    return validate(attempt_dir)


def _locate_manifest(ref_path: str, run_dir: Path) -> Optional[Path]:
    p = Path(ref_path)
    cands = [p] if p.is_absolute() else [REPO_ROOT / p]
    if len(p.parts) >= 3:
        cands.append(run_dir / Path(*p.parts[-3:]))     # <run>/verification/<attempt>/manifest.json
    for c in cands:
        if c.is_file():
            return c
    return None


def recipe_acceptance(manifest: Dict[str, Any], attempt_dir: Path) -> Dict[str, Any]:
    """The recipe named by the manifest's trusted set, read from its sha-checked copy in the evidence."""
    from verification.recipe import review_accepted
    entries = [e for e in ((manifest.get("trusted_set") or {}).get("entries") or []) if e.get("role") == "recipe"]
    out: Dict[str, Any] = {"path": None, "sha256": None, "review_status": None, "accepted": False,
                           "basis": None, "family_id": None, "split": None, "generated": False}
    if len(entries) != 1:
        out["basis"] = f"trusted set has {len(entries)} recipe entries (need exactly 1)"
        return out
    e = entries[0]
    out.update(path=e.get("path"), sha256=e.get("sha256"))
    copy = attempt_dir / str(e.get("artifact") or "")
    if not e.get("artifact") or not copy.is_file():
        out["basis"] = "recipe copy missing from the evidence"
        return out
    if sha256_file(copy) != e.get("sha256"):
        out["basis"] = "recipe copy does not match the trusted-set sha256"
        return out
    data = json.loads(copy.read_text(encoding="utf-8"))
    review = data.get("review") or {}
    generation = data.get("generation")
    out["review_status"] = review.get("status")
    out["family_id"] = data.get("family_id")
    if generation and generation.get("kind") == "generated":
        # a generated recipe carries its corpus split in the generation block; the generated source sha256
        # is not in the P4 scan set, so the split must come from here (never guessed).
        out["generated"] = True
        out["split"] = (generation.get("corpus") or {}).get("split")
    if data.get("schema") == "amasca.recipe/v1":
        out.update(accepted=True, basis="v1 fixture recipe (reviewed in P1; the verifier's own gate)")
    else:
        out["accepted"] = bool(review_accepted(review, generation))
        out["basis"] = f"review_accepted({review.get('status')!r}, generated={out['generated']}) = {out['accepted']}"
    return out


def evaluate_attempt(result: Dict[str, Any], run_dir: Path, source_key: str, findings: Dict[str, Dict[str, Any]],
                     validator: Validator) -> Dict[str, Any]:
    """One AttemptResult -> decision row (candidate label or None, with the reason)."""
    aid, fid = result.get("attempt_id"), result.get("finding_id")
    verdict = result.get("verdict")
    d: Dict[str, Any] = {"attempt_ref": f"{source_key}/{aid}", "attempt_id": aid, "source_run": source_key,
                         "finding_id": fid, "execution_status": result.get("execution_status"),
                         "verdict": verdict, "reason_code": result.get("reason_code"), "candidate": None,
                         "reason": None, "manifest": None, "recipe": None, "family_id": None,
                         "scope": {"property_id": None, "environment_id": result.get("environment_id"),
                                   "source_id": (findings.get(fid) or {}).get("source_id"),
                                   "build_id": (findings.get(fid) or {}).get("build_id"),
                                   "attacker_model_ref": None},
                         "reviewed_at": None}
    try:
        validate_proposal("AttemptResult", result)
    except (ValueError, KeyError, TypeError) as exc:
        d["reason"] = f"AttemptResult fails the proposal schema: {exc}"
        return d

    ref = result.get("evidence_manifest_ref")
    ref = ref if isinstance(ref, dict) else ({"path": ref} if isinstance(ref, str) else None)
    manifest, attempt_dir, mpath = None, None, None
    if ref and ref.get("path"):
        mpath = _locate_manifest(ref["path"], run_dir)
        if mpath is not None:
            attempt_dir = mpath.parent
            try:
                manifest = json.loads(mpath.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                manifest = None
    if manifest is not None:
        sc = (manifest.get("decision") or {}).get("scope") or {}
        src_entries = [e for e in ((manifest.get("trusted_set") or {}).get("entries") or [])
                       if e.get("role") == "fixture_source"]
        actor = sc.get("actor_model_sha256")
        d["scope"]["property_id"] = manifest.get("property_id")
        d["scope"]["environment_id"] = d["scope"]["environment_id"] or manifest.get("environment_id")
        d["scope"]["attacker_model_ref"] = f"sha256:{actor}" if actor else None
        if not d["scope"]["source_id"]:
            target = [h for h in ((manifest.get("hashes") or {}).get("sources") or []) if h.get("role") == "target"]
            if len(target) == 1:
                d["scope"]["source_id"] = "sha256:" + target[0]["sha256"]
            elif len(src_entries) == 1:
                d["scope"]["source_id"] = "sha256:" + src_entries[0]["sha256"]
        d["reviewed_at"] = manifest.get("created_at")
        d["recipe"] = recipe_acceptance(manifest, attempt_dir)
        d["family_id"] = d["recipe"].get("family_id")

    want = CANDIDATE_OF.get(verdict)
    if want is None:
        d["reason"] = ("no verdict (" + str(result.get("reason_code")) + "): unknown, not a label"
                       if verdict is None else f"verdict {verdict}: not a label (never a negative)")
        return d
    if not ref or not ref.get("path"):
        d["reason"] = "security verdict without an evidence manifest reference"
        return d
    if mpath is None:
        d["reason"] = f"evidence manifest not found: {ref['path']}"
        return d
    msha = sha256_file(mpath)
    d["manifest"] = {"path": ref["path"], "sha256": msha, "errors": []}
    errors: List[str] = []
    if ref.get("sha256") and ref["sha256"] != msha:
        errors.append("manifest sha256 differs from the AttemptResult reference")
    if manifest is None:
        errors.append("manifest does not parse")
    else:
        if manifest.get("attempt_id") != aid:
            errors.append("manifest attempt_id differs")
        if manifest.get("finding_id") != fid:
            errors.append("manifest finding_id differs")
        if (manifest.get("decision") or {}).get("verdict") != verdict:
            errors.append("manifest decision verdict differs")
        errors.extend(validator(attempt_dir))
    d["manifest"]["errors"] = errors[:20]
    d["manifest"]["valid"] = not errors
    if errors:
        d["reason"] = f"{verdict} but the evidence manifest is invalid ({len(errors)} error(s): {errors[0]})"
        return d
    if not (d["recipe"] or {}).get("accepted"):
        d["reason"] = f"{verdict} but the recipe review is not accepted ({(d['recipe'] or {}).get('basis')})"
        return d
    missing = [k for k, v in d["scope"].items() if not v]
    if missing:
        d["reason"] = f"{verdict} but the label scope is incomplete ({', '.join(missing)})"
        return d
    d["candidate"] = want
    d["reason"] = f"{verdict}, manifest valid, recipe accepted ({d['recipe']['basis']})"
    return d


# ---------------------------------------------------------------------------------------------
# per-finding aggregation
# ---------------------------------------------------------------------------------------------

def _label_id(finding_id: str, attempt_refs: Iterable[str]) -> str:
    body = {"finding_id": finding_id, "attempt_ids": sorted(attempt_refs), "rule_version": RULE_VERSION}
    return "lbl-" + canonical_sha256(body)[:24]


def _scope(d: Dict[str, Any]) -> Dict[str, str]:
    return {k: (d["scope"].get(k) or UNKNOWN) for k in
            ("property_id", "environment_id", "source_id", "build_id", "attacker_model_ref")}


def _evidence_ref(d: Dict[str, Any]) -> Optional[str]:
    m = d.get("manifest")
    return f"{m['path']}#sha256={m['sha256']}" if m else None


def aggregate(decisions: List[Dict[str, Any]], split_index: Dict[str, str]
              ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, str]]:
    """decisions -> (label records, excluded conflicts, label_id -> family) ."""
    by_finding: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for d in decisions:
        by_finding[d["finding_id"]].append(d)
    labels, conflicts, meta = [], [], {}
    for fid in sorted(by_finding):
        ds = sorted(by_finding[fid], key=lambda x: x["attempt_ref"])
        refs = [d["attempt_ref"] for d in ds]
        sources = sorted({d["scope"]["source_id"] for d in ds if d["scope"].get("source_id")})
        cands = sorted({d["candidate"] for d in ds if d["candidate"]})
        if len(sources) > 1:
            conflicts.append({"finding_id": fid, "kind": "source", "detail": sources, "attempt_ids": refs})
            continue
        if len(cands) > 1:
            conflicts.append({"finding_id": fid, "kind": "label", "detail": cands, "attempt_ids": refs})
            continue
        if cands:
            sup = [d for d in ds if d["candidate"] == cands[0]]
            scopes = {json.dumps(_scope(d), sort_keys=True) for d in sup}
            if len(scopes) > 1:
                conflicts.append({"finding_id": fid, "kind": "scope", "detail": sorted(scopes), "attempt_ids": refs})
                continue
            sup_refs = [d["attempt_ref"] for d in sup]
            rec = {"schema_version": SCHEMA_VERSION, "label_id": _label_id(fid, sup_refs), "finding_id": fid,
                   "attempt_ids": sup_refs, "label_value": cands[0],
                   "label_source": {"kind": LABEL_SOURCE_KIND,
                                    "evidence_refs": sorted({_evidence_ref(d) for d in sup}),
                                    "reviewer_id": REVIEWER_ID,
                                    "reviewed_at": max(d["reviewed_at"] for d in sup),
                                    "supersedes_label_id": None},
                   "scope": _scope(sup[0]), "review_status": "APPROVED"}
            fam_src = sup
        else:
            known = [d for d in ds if d.get("manifest") or d["scope"].get("property_id")] or ds
            ev = sorted({r for r in (_evidence_ref(d) for d in ds) if r})
            rec = {"schema_version": SCHEMA_VERSION, "label_id": _label_id(fid, refs), "finding_id": fid,
                   "attempt_ids": refs, "label_value": UNLABELED,
                   "label_source": {"kind": LABEL_SOURCE_KIND, "evidence_refs": ev, "reviewer_id": None,
                                    "reviewed_at": None, "supersedes_label_id": None},
                   "scope": _scope(known[0]), "review_status": "PENDING"}
            fam_src = ds
        validate_proposal("ReviewedLabel", rec)
        fams = sorted({d["family_id"] for d in fam_src if d.get("family_id")})
        family = fams[0] if len(fams) == 1 else UNASSIGNED
        sha = (rec["scope"]["source_id"] or "").split("sha256:")[-1]
        # A generated recipe records its corpus split in its generation block (the generated source sha256 is
        # not a P4 scan-set raw sha). Prefer that split; otherwise the scan-set lookup; else unassigned.
        gen_splits = sorted({d["recipe"].get("split") for d in fam_src
                             if (d.get("recipe") or {}).get("generated") and d["recipe"].get("split")})
        split = gen_splits[0] if len(gen_splits) == 1 else split_index.get(sha, UNASSIGNED)
        meta[rec["label_id"]] = {"family": family, "split": split}
        labels.append(rec)
    return labels, conflicts, meta


# ---------------------------------------------------------------------------------------------
# snapshot
# ---------------------------------------------------------------------------------------------

def existing_versions(labels_root: Path) -> List[int]:
    root = Path(labels_root)
    out = []
    for p in root.glob("v*") if root.is_dir() else []:
        if p.is_dir() and p.name[1:].isdigit():
            out.append(int(p.name[1:]))
    return sorted(out)


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def build_snapshot(export_dirs: Optional[List[Path]] = None, *, artifacts_root: Path = DEFAULT_ARTIFACTS,
                   labels_root: Path = DEFAULT_LABELS_ROOT, inherit: bool = True,
                   validator: Optional[Validator] = None, split_index: Optional[Dict[str, str]] = None,
                   note: Optional[str] = None) -> Dict[str, Any]:
    """Evaluate the exports and write the next version under labels_root. Returns the manifest."""
    artifacts_root = Path(artifacts_root)
    labels_root = Path(labels_root)
    validator = validator or _default_validator
    split_index = load_split_index() if split_index is None else split_index
    versions = existing_versions(labels_root)
    parent = versions[-1] if versions else None

    dirs = [Path(p).resolve() for p in (export_dirs if export_dirs is not None else find_exports(artifacts_root))]
    inherited, missing = [], []
    if inherit and parent is not None:
        pman = json.loads((labels_root / f"v{parent}" / "manifest.json").read_text(encoding="utf-8"))
        for s in pman.get("sources", []):
            p = Path(s["export_dir"])
            p = p if p.is_absolute() else (REPO_ROOT / p)
            if (p / "attempts.jsonl").is_file() and (p / "index.json").is_file():
                inherited.append(p.resolve())
            else:
                missing.append({"run_id": s["run_id"], "export_dir": s["export_dir"]})
    seen, order = set(), []
    for p in dirs + inherited:
        if p not in seen:
            seen.add(p)
            order.append(p)

    decisions: List[Dict[str, Any]] = []
    sources: List[Dict[str, Any]] = []
    keys = set()
    for ex in order:
        attempts, index_path = ex / "attempts.jsonl", ex / "index.json"
        if not attempts.is_file() or not index_path.is_file():
            raise LabelError(f"{ex} is not an evidence.export directory (attempts.jsonl + index.json)")
        index = json.loads(index_path.read_text(encoding="utf-8"))
        key = _source_key(ex, artifacts_root, index)
        if key in keys:
            raise LabelError(f"two exports map to the same source run id {key!r}")
        keys.add(key)
        rows = _read_jsonl(attempts)
        findings = _run_findings(ex.parent)
        by_aid: Dict[str, Dict[str, Any]] = {}
        dup = 0
        for r in rows:
            prev = by_aid.get(r.get("attempt_id"))
            if prev is not None:
                if prev != r:
                    raise LabelError(f"{attempts}: attempt {r.get('attempt_id')} appears with different content")
                dup += 1          # an identical repeated row (older exports): counted once
                continue
            by_aid[r.get("attempt_id")] = r
            decisions.append(evaluate_attempt(r, ex.parent, key, findings, validator))
        try:
            rel = ex.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            rel = ex.as_posix()
        sources.append({"run_id": key, "export_dir": rel, "attempts": len(rows), "duplicate_rows_dropped": dup,
                        "attempts_sha256": sha256_file(attempts), "index_sha256": sha256_file(index_path),
                        "inherited": ex in inherited and ex not in dirs})

    labels, conflicts, meta = aggregate(decisions, split_index)

    labels_root.mkdir(parents=True, exist_ok=True)
    n = (parent or 0) + 1
    out = labels_root / f"v{n}"
    out.mkdir(exist_ok=False)     # never overwrite: a race or a stale version fails here
    lines = "".join(json.dumps(r, sort_keys=True) + "\n" for r in labels)
    (out / "labels.jsonl").write_bytes(lines.encode("utf-8"))
    (out / "decisions.jsonl").write_bytes(
        "".join(json.dumps(d, sort_keys=True) + "\n" for d in decisions).encode("utf-8"))
    write_canonical(out / "conflicts.json", conflicts)

    by_value = Counter(r["label_value"] for r in labels)
    by_family: Dict[str, Counter] = defaultdict(Counter)
    by_split: Dict[str, Counter] = defaultdict(Counter)
    for r in labels:
        by_family[meta[r["label_id"]]["family"]][r["label_value"]] += 1
        by_split[meta[r["label_id"]]["split"]][r["label_value"]] += 1
    reasons = Counter()
    for d in decisions:
        if d["candidate"]:
            reasons["candidate:" + d["candidate"]] += 1
        elif d["verdict"] in CANDIDATE_OF:
            reasons[d["verdict"] + " not labelled"] += 1
        else:
            reasons[f"{d['execution_status']}/{d['verdict']}"] += 1
    manifest = {
        "schema": SNAPSHOT_SCHEMA, "version": n, "rule_version": RULE_VERSION, "built_at": _now(),
        "parent_version": parent,
        "parent_manifest_sha256": sha256_file(labels_root / f"v{parent}" / "manifest.json") if parent else None,
        "sources": sources, "inherited_sources_missing": missing,
        "labels_file": "labels.jsonl", "labels_sha256": sha256_file(out / "labels.jsonl"),
        "decisions_sha256": sha256_file(out / "decisions.jsonl"),
        "counts": {
            "attempts": len(decisions), "findings": len(labels) + len(conflicts), "records": len(labels),
            "by_label_value": {k: by_value.get(k, 0) for k in (POSITIVE, NEGATIVE_SCOPE, UNLABELED)},
            "by_family": {k: dict(sorted(v.items())) for k, v in sorted(by_family.items())},
            "by_split": {k: dict(sorted(v.items())) for k, v in sorted(by_split.items())},
            "attempt_outcomes": dict(sorted(reasons.items())),
            "conflicts": {"total": len(conflicts), "by_kind": dict(sorted(Counter(c["kind"] for c in conflicts).items()))},
        },
        "notes": {
            "family": "recipe family_id from the sha-checked recipe copy in the attempt evidence; else unassigned",
            "split": "P4 scan set row whose raw_sha256 equals the source sha256; else unassigned (not guessed)",
            "unlabeled": "UNLABELED / PENDING is not a negative: unknown, untested, failed and unconfirmed stay here",
            "conflicts": "findings with conflicting candidates, sources or scopes are excluded (conflicts.json)",
            **({"build": note} if note else {}),
        },
    }
    write_canonical(out / "manifest.json", manifest)
    manifest["path"] = str(out)
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evidence.labels", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--exports", type=Path, nargs="*", default=None, help="export dirs (default: all under the root)")
    b.add_argument("--artifacts-root", type=Path, default=DEFAULT_ARTIFACTS)
    b.add_argument("--labels-root", type=Path, default=DEFAULT_LABELS_ROOT)
    b.add_argument("--no-inherit", action="store_true", help="do not carry the parent version's sources forward")
    s = sub.add_parser("show")
    s.add_argument("--labels-root", type=Path, default=DEFAULT_LABELS_ROOT)
    s.add_argument("--version", type=int, default=None)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        man = build_snapshot(a.exports, artifacts_root=a.artifacts_root, labels_root=a.labels_root,
                             inherit=not a.no_inherit)
    else:
        vs = existing_versions(a.labels_root)
        if not vs:
            print(f"no label versions under {a.labels_root}")
            return 1
        v = a.version or vs[-1]
        man = json.loads((Path(a.labels_root) / f"v{v}" / "manifest.json").read_text(encoding="utf-8"))
        man["path"] = str(Path(a.labels_root) / f"v{v}")
    print(json.dumps({"path": man["path"], "version": man["version"], "parent_version": man["parent_version"],
                      "sources": len(man["sources"]), "counts": man["counts"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
