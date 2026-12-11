"""P5 retrain: the P4.3c training run (C1 XGBoost, C2 slice GNN) with verifier labels merged into the benchmark labels.

    python -m triage.p5_retrain --run-id RUN --verifier-labels artifacts/labels/v1 [--epochs 30] [--boot 1000]

Everything except the labels is the P4.3c run (triage.p43_train.run): the same frozen family splits
(data/splits/p4-splits.json, check_no_test_leak in every assembly), seeds, settings, feature derivation, XGBoost grid /
GNN epoch selection on validation PR-AUC, family-bootstrap metrics and manifest layout. The manifest schema is
`amasca.p5-models/v1`, so the pipeline's latest-manifest rule never picks an unreviewed candidate; a candidate reaches
the pipeline only through the model registry (triage.model_registry, rule promotion-v1) or an explicit --xgb-dir.

Verifier label snapshot (evidence/labels.py): <dir>/labels.jsonl (ReviewedLabel records) and <dir>/manifest.json
(counts, sha256 of labels.jsonl, parent, source run ids). Merge rules:
  * only records whose label_source is the verifier (the string "verifier", or kind EXECUTION_REVIEW / PATCH_REVIEW /
    verifier) are read; anything else in the snapshot is counted and ignored;
  * a record superseded by another record in the snapshot (label_source.supersedes_label_id) is ignored;
  * only review_status APPROVED with label_value POSITIVE (1) or NEGATIVE_SCOPE (0) is a label; UNLABELED and every
    other status are ignored (unknown, never negative);
  * two APPROVED verifier labels that disagree on one finding: the finding is excluded (its benchmark label is
    dropped too, so it stays unknown) and counted;
  * a verifier label overrides the benchmark label of the same finding_id (counted: same value / changed value);
  * joins are by finding_id only. A verifier label whose finding_id is not in the benchmark findings table (case /
    fixture runs produce their own findings) cannot join a training row; it is counted with that reason.
The snapshot's labels.jsonl sha256 must equal the one declared in its manifest.json (refused otherwise); the version and
sha256 are written into the models manifest (`label_snapshot`) and from there into the registry.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from triage import p43_train
from triage.p43_train import CORPUS, KS, REPO, SETTINGS

MANIFEST_SCHEMA = "amasca.p5-models/v1"
VERIFIER_KINDS = ("EXECUTION_REVIEW", "PATCH_REVIEW", "verifier", "VERIFIER")
LABEL_VALUE = {"POSITIVE": 1, "NEGATIVE_SCOPE": 0}
NOT_IN_TABLE = "finding_id not in the benchmark findings table (case / fixture finding, no feature row)"
SELECTION = {"split": "validation", "test_used_for_selection": False,
             "xgb": "grid point with the best validation PR-AUC per seed",
             "gnn": "epoch with the best validation PR-AUC per seed",
             "note": "test pools are evaluated after selection and never read by it"}
EXAMPLES = 10


# ------------------------------------------------------------------ snapshot

def _declared_sha(doc: dict) -> Optional[str]:
    """sha256 of labels.jsonl as declared in the snapshot manifest (several layouts accepted), or None."""
    for key in ("labels_sha256", "labels_jsonl_sha256"):
        if isinstance(doc.get(key), str):
            return doc[key]
    sha = doc.get("sha256")
    if isinstance(sha, str):
        return sha
    if isinstance(sha, dict):
        for key in ("labels.jsonl", "labels"):
            if isinstance(sha.get(key), str):
                return sha[key]
    files = doc.get("files")
    if isinstance(files, dict) and isinstance(files.get("labels.jsonl"), dict):
        return files["labels.jsonl"].get("sha256")
    return None


def _version(doc: dict, snapshot_dir: Path) -> Optional[str]:
    for key in ("version", "snapshot_version", "snapshot"):
        if doc.get(key) is not None:
            v = str(doc[key])
            return v if v.startswith("v") else f"v{v}"
    m = re.fullmatch(r"v\d+", snapshot_dir.name)
    return m.group(0) if m else None


def load_snapshot(snapshot_dir) -> dict:
    """Read and check a verifier label snapshot. Returns {"info": manifest record, "records": [ReviewedLabel]}."""
    from triage.ml_data import file_sha256, read_jsonl
    d = Path(snapshot_dir)
    labels_path, manifest_path = d / "labels.jsonl", d / "manifest.json"
    if not labels_path.is_file() or not manifest_path.is_file():
        raise FileNotFoundError(f"{d} needs labels.jsonl and manifest.json")
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    sha = file_sha256(labels_path)
    declared = _declared_sha(doc)
    if declared is not None and declared != sha:
        raise ValueError(f"{labels_path} sha256 {sha} differs from the snapshot manifest ({declared}); refused")
    info = {"dir": str(d), "version": _version(doc, d), "labels_sha256": sha, "declared_labels_sha256": declared,
            "labels_sha256_checked": declared is not None, "manifest_sha256": file_sha256(manifest_path),
            "parent": doc.get("parent"), "source_run_ids": doc.get("source_run_ids", doc.get("source_runs")),
            "snapshot_counts": doc.get("counts")}
    return {"info": info, "records": read_jsonl(labels_path)}


def _is_verifier(record: dict) -> bool:
    src = record.get("label_source")
    if isinstance(src, str):
        return src.lower() == "verifier"
    return isinstance(src, dict) and src.get("kind") in VERIFIER_KINDS


def verifier_labels(records: Sequence[dict]) -> Tuple[Dict[str, int], dict]:
    """{finding_id: 1/0} from APPROVED POSITIVE / NEGATIVE_SCOPE verifier records, and a count report."""
    from schemas.proposal_validation import validate_proposal
    rep = Counter()
    superseded = {(r.get("label_source") or {}).get("supersedes_label_id") for r in records
                  if isinstance(r.get("label_source"), dict)} - {None}
    seen: Dict[str, set] = {}
    for r in records:
        rep["records"] += 1
        if not _is_verifier(r):
            rep["ignored:not_verifier_source"] += 1
            continue
        if isinstance(r.get("label_source"), dict) and r["label_source"].get("kind") in ("EXECUTION_REVIEW",
                                                                                          "PATCH_REVIEW"):
            validate_proposal("ReviewedLabel", r)     # invalid snapshot records are an error, not a skip
        elif not {"finding_id", "label_value", "review_status", "label_id"} <= set(r):
            raise ValueError(f"verifier label record without the ReviewedLabel fields: {r}")
        if r.get("label_id") in superseded:
            rep["ignored:superseded"] += 1
            continue
        if r["review_status"] != "APPROVED":
            rep[f"ignored:status_{r['review_status']}"] += 1
            continue
        value = LABEL_VALUE.get(r["label_value"])
        if value is None:
            rep[f"ignored:{r['label_value']}"] += 1
            continue
        rep[f"approved:{r['label_value']}"] += 1
        seen.setdefault(r["finding_id"], set()).add(value)
    labels, conflicts = {}, []
    for fid, values in seen.items():
        if len(values) > 1:
            conflicts.append(fid)
        else:
            labels[fid] = values.pop()
    rep["verifier_findings"] = len(labels)
    rep["verifier_conflicting_findings"] = len(conflicts)
    out = dict(rep)
    out["conflicting_finding_ids"] = sorted(conflicts)
    return labels, out


def make_merge(ver: Dict[str, int], conflicts: Sequence[str]):
    """label_merge for ml_data.load_inputs: verifier labels over the benchmark labels (see module docstring)."""
    conflicts = set(conflicts)

    def merge(bench: Dict[str, int], findings: Dict[str, dict], source_families: Dict[str, str],
              family_splits: Dict[str, str]):
        out = dict(bench)
        rep = Counter()
        by_split = Counter()
        not_joined: List[str] = []
        for fid in sorted(ver):
            value = ver[fid]
            if fid not in findings:
                rep["not_joined"] += 1
                not_joined.append(fid)
                continue
            rep["joined"] += 1
            split = family_splits.get(source_families.get(findings[fid]["source_id"]))
            by_split[split or "no_split"] += 1
            if fid in bench:
                if bench[fid] == value:
                    rep["override_same_value"] += 1
                else:
                    rep["override_changed_value"] += 1
                    rep[f"override_changed:{bench[fid]}->{value}"] += 1
            else:
                rep["added_without_benchmark_label"] += 1
            out[fid] = value
        for fid in sorted(conflicts):
            if fid in out:
                del out[fid]
                rep["conflict_dropped_benchmark_label"] += 1
            rep["conflicts_in_table" if fid in findings else "conflicts_not_in_table"] += 1
        report = {"verifier_labels": len(ver), "joined": rep.get("joined", 0), "not_joined": rep.get("not_joined", 0),
                  "not_joined_reasons": {NOT_IN_TABLE: rep.get("not_joined", 0)} if not_joined else {},
                  "not_joined_examples": not_joined[:EXAMPLES],
                  "joined_by_split": {s: by_split.get(s, 0) for s in ("train", "validation", "test", "no_split")},
                  "training_rows_contributed": by_split.get("train", 0),
                  "override_same_value": rep.get("override_same_value", 0),
                  "override_changed_value": rep.get("override_changed_value", 0),
                  "override_changed_by_direction": {k.split(":", 1)[1]: v for k, v in rep.items()
                                                    if k.startswith("override_changed:")},
                  "added_without_benchmark_label": rep.get("added_without_benchmark_label", 0),
                  "verifier_conflicts": len(conflicts),
                  "conflict_dropped_benchmark_label": rep.get("conflict_dropped_benchmark_label", 0)}
        return out, report
    return merge


# ------------------------------------------------------------------ run

def run(run_id: str, models_root: Path, label_dir: Path, scan_dirs: Sequence[Path], index_path: Path,
        splits_path: Path, verifier_dir: Optional[Path], seeds=(0, 1, 2), epochs: int = 30, n_boot: int = 1000,
        threads: int = 4, settings: Sequence[str] = tuple(SETTINGS), log=print) -> dict:
    snapshot, merge, ver_report = None, None, None
    if verifier_dir is not None:
        snap = load_snapshot(verifier_dir)
        ver, ver_report = verifier_labels(snap["records"])
        merge = make_merge(ver, ver_report["conflicting_finding_ids"])
        snapshot = snap["info"]
        log(f"verifier snapshot {snapshot['version']} sha256 {snapshot['labels_sha256'][:16]}...: "
            f"{ver_report['records']} records, {len(ver)} usable labels")
    extra = {"label_snapshot": snapshot, "verifier_label_parse": ver_report, "selection": SELECTION,
             "retrain": {"base_run": "triage.p43_train.run (P4.3c settings, splits, seeds, metrics)",
                         "label_merge": "verifier APPROVED POSITIVE/NEGATIVE_SCOPE over benchmark labels by "
                                        "finding_id" if snapshot else "none (benchmark labels only)"},
             "label_sources": ["verifier-snapshot", "benchmark"] if snapshot else ["verifier", "benchmark"]}
    manifest = p43_train.run(run_id, models_root, label_dir, scan_dirs, index_path, splits_path, seeds, epochs,
                             n_boot, threads, settings, log, label_merge=merge, manifest_extra=extra,
                             schema=MANIFEST_SCHEMA)
    root = Path(models_root) / run_id
    (root / "report.md").write_text(render_report(manifest), encoding="utf-8", newline="\n")
    log(f"report: {root / 'report.md'}")
    return manifest


# ------------------------------------------------------------------ report (P4.3c table format)

def _cell(m: Optional[dict]) -> str:
    if not m or m.get("mean") is None:
        return "n/a"
    s = f"{m['mean']:.3f}"
    if m.get("n_seeds", 1) > 1:
        s += f" ± {m['std']:.3f}"
    if m.get("ci95"):
        s += f" [{m['ci95'][0]:.3f}, {m['ci95'][1]:.3f}]"
    return s


def _pool_table(name: str, res: dict, recall_only: bool = False) -> List[str]:
    if not res.get("pool"):
        return [f"**{name}**: empty pool", ""]
    cols = ([] if recall_only else ["pr_auc"] + [f"precision@{k}" for k in KS]) + [f"recall@{k}" for k in KS]
    L = [f"**{name}**: pool {res['pool']} findings, {res['families']} families, {res['positive']} positive / "
         f"{res['negative']} negative / {res['unknown']} unknown; {res['n_boot']} family resamples", "",
         "| method | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    unknown = {}
    for method, m in res["methods"].items():
        L.append(f"| {method} | " + " | ".join(_cell(m.get(c)) for c in cols) + " |")
        vals = [m[f"unknown@{k}"]["mean"] for k in KS if m.get(f"unknown@{k}", {}).get("mean") is not None]
        if vals:
            v = round(max(vals), 2)
            unknown[method] = 0 if v == 0 else v
    L += ["", f"max mean unknown rows in a top-k (k<={max(KS)}): {json.dumps(unknown)}", ""]
    return L


def render_report(manifest: dict) -> str:
    snap = manifest.get("label_snapshot")
    L = [f"# Retrain {manifest['run_id']} ({manifest['schema']})", "",
         f"Created {manifest['created_utc']}, code {manifest.get('code_commit')}, seeds {manifest['seeds']}, "
         f"{manifest['n_boot']} family resamples. Selection: {manifest['selection']['split']} only "
         f"(test used for selection: {manifest['selection']['test_used_for_selection']}).", "",
         "## Verifier labels", ""]
    if not snap:
        L += ["No verifier snapshot given: benchmark labels only.", ""]
    else:
        L += [f"Snapshot `{snap['dir']}` version {snap['version']}, labels.jsonl sha256 `{snap['labels_sha256']}` "
              f"(declared in its manifest: {'matches' if snap['labels_sha256_checked'] else 'not declared'}).", "",
              f"Parse: {json.dumps({k: v for k, v in manifest['verifier_label_parse'].items() if k != 'conflicting_finding_ids'}, sort_keys=True)}",
              ""]
        merge = None
        for setting, entry in manifest["settings"].items():
            merge = entry["label_report"].get("merge")
            if merge:
                break
        if merge:
            rows = merge["training_rows_contributed"]
            L += [f"- usable verifier labels {merge['verifier_labels']}; joined to the findings table by finding_id "
                  f"{merge['joined']}; not joined {merge['not_joined']}"
                  + (f" ({'; '.join(f'{r}: {n}' for r, n in merge['not_joined_reasons'].items())})"
                     if merge["not_joined_reasons"] else ""),
                  f"- joined by split: {json.dumps(merge['joined_by_split'])}",
                  f"- overrides of a benchmark label: same value {merge['override_same_value']}, changed value "
                  f"{merge['override_changed_value']} {json.dumps(merge['override_changed_by_direction'])}; added "
                  f"where no benchmark label existed {merge['added_without_benchmark_label']}",
                  f"- verifier conflicts (finding excluded) {merge['verifier_conflicts']}, benchmark labels dropped "
                  f"for them {merge['conflict_dropped_benchmark_label']}",
                  f"- **verifier labels contributed {rows} training rows**"
                  + (" (the trained content is benchmark-only)" if rows == 0 else ""), ""]
    L += ["## Settings", "", "| setting | ml_data mode | train pos / neg | validation pos / neg | test pos / neg | "
          "trained |", "|---|---|---|---|---|---|"]
    for setting, e in manifest["settings"].items():
        c = e["label_counts"]
        L.append(f"| {setting} | `{e['benchmark_unmatched']}` | "
                 + " | ".join(f"{c[s]['positive']} / {c[s]['negative']}" for s in ("train", "validation", "test"))
                 + f" | {'yes' if e.get('trained') else 'no (' + e.get('refusal', '') + ')'} |")
    L.append("")
    for setting, e in manifest["settings"].items():
        if e.get("trained"):
            L += [f"### Setting {setting}", ""]
            for pool, res in e["metrics"].items():
                L += _pool_table(pool, res)
        elif e.get("evaluation_only"):
            L += [f"### Setting {setting}: evaluation only ({e['evaluation_only']['note']})", ""]
            for pool, res in e["evaluation_only"].items():
                if pool != "note":
                    L += _pool_table(pool, res, recall_only=True)
    pm = manifest.get("pipeline_model")
    L += ["## Models", "", f"Pipeline model (if promoted): `{pm['path']}` sha256 `{pm['sha256']}` ({pm['rule']})"
          if pm else "No pipeline model (pipeline setting not trained).", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    from verification.attempt import DEFAULT_ARTIFACTS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--verifier-labels", default=None, help="verifier label snapshot dir (labels.jsonl + manifest.json)")
    ap.add_argument("--models-root", default=str(DEFAULT_ARTIFACTS / "models"))
    ap.add_argument("--labels-dir", default=str(CORPUS / "scan-bench" / "labels"))
    ap.add_argument("--scan-dirs", nargs="+", default=[str(CORPUS / "scan-bench"), str(CORPUS / "scan")])
    ap.add_argument("--index", default=str(CORPUS / "index.jsonl"))
    ap.add_argument("--splits", default=str(REPO / "data" / "splits" / "p4-splits.json"))
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--settings", nargs="+", default=list(SETTINGS), choices=list(SETTINGS))
    a = ap.parse_args(argv)
    p43_train.low_priority(a.threads)

    def log(msg):
        print(f"{_dt.datetime.now().strftime('%H:%M:%S')} {msg}", flush=True)
    run(a.run_id, Path(a.models_root), Path(a.labels_dir), [Path(d) for d in a.scan_dirs], Path(a.index),
        Path(a.splits), Path(a.verifier_labels) if a.verifier_labels else None, tuple(a.seeds), a.epochs, a.boot,
        a.threads, a.settings, log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
