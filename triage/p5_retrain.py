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
    fixture runs produce their own findings) cannot join a training row; it is counted with that reason;
  * a verifier label of a GENERATED recipe (finding_id `gen:...`) is resolved by triage.p5_corpus_rows to the exact
    corpus scan Finding the verifier tested (decisions -> sha-checked recipe -> scan record by build sha256 -> the one
    finding on the tested function and category); that Finding is featurised with the benchmark code and added as a
    labelled row in its corpus family / split (train or validation; test-split labels never become rows). Labels
    that do not resolve are counted with their reason.

    python -m triage.p5_retrain --run-id RUN --verifier-labels DIR --dry-run [--compare-manifest M]
builds the inputs and the label assembly of every setting (no model fitted), writes training-input.json and, with
--compare-manifest, compares input sha256 and label counts with an earlier run (e.g. p5-retrain-v3).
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


def make_merge(ver: Dict[str, int], conflicts: Sequence[str], corpus: Optional[dict] = None):
    """label_merge for ml_data.load_inputs: verifier labels over the benchmark labels (see module docstring).
    corpus: triage.p5_corpus_rows.resolve output; a generated label joins the corpus finding it maps to."""
    conflicts = set(conflicts)
    mapping = (corpus or {}).get("mapping") or {}
    gen_reasons = (corpus or {}).get("not_joined") or {}

    def merge(bench: Dict[str, int], findings: Dict[str, dict], source_families: Dict[str, str],
              family_splits: Dict[str, str]):
        out = dict(bench)
        rep = Counter()
        by_split = Counter()
        not_joined: List[str] = []
        reasons = Counter()
        by_split_value = Counter()
        for label_fid in sorted(ver):
            value = ver[label_fid]
            fid = mapping.get(label_fid, label_fid)
            if fid not in findings:
                rep["not_joined"] += 1
                not_joined.append(label_fid)
                reasons[gen_reasons.get(label_fid, NOT_IN_TABLE)] += 1
                continue
            rep["joined"] += 1
            rep["joined_generated" if label_fid in mapping else "joined_benchmark_table"] += 1
            split = family_splits.get(source_families.get(findings[fid]["source_id"]))
            by_split[split or "no_split"] += 1
            by_split_value[f"{split or 'no_split'}:{'POSITIVE' if value == 1 else 'NEGATIVE_SCOPE'}"] += 1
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
                  "not_joined_reasons": dict(sorted(reasons.items())),
                  "not_joined_examples": not_joined[:EXAMPLES],
                  "joined_benchmark_table": rep.get("joined_benchmark_table", 0),
                  "joined_generated_corpus": rep.get("joined_generated", 0),
                  "joined_by_split": {s: by_split.get(s, 0) for s in ("train", "validation", "test", "no_split")},
                  "joined_by_split_and_value": {f"{s}:{v}": by_split_value.get(f"{s}:{v}", 0)
                                                for s in ("train", "validation", "test", "no_split")
                                                for v in ("POSITIVE", "NEGATIVE_SCOPE")},
                  "training_rows_contributed": by_split.get("train", 0),
                  "validation_rows_contributed": by_split.get("validation", 0),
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

def resolve_corpus(snap: dict, ver: Dict[str, int], verifier_dir: Path, label_dir: Path, splits_path: Path,
                   corpus_scan_dir: Path, index_path: Path, recipe_roots: Sequence[Path]) -> dict:
    """triage.p5_corpus_rows.resolve with the benchmark finding ids and the frozen family splits."""
    from triage import p5_corpus_rows
    from triage.ml_data import load_family_splits, read_json, read_jsonl
    bench_ids = {f["finding_id"] for f in read_jsonl(Path(label_dir) / "findings.jsonl")}
    return p5_corpus_rows.resolve(snap["records"], ver, verifier_dir, scan_dir=corpus_scan_dir,
                                  index_path=index_path, family_splits=load_family_splits(read_json(splits_path)),
                                  bench_finding_ids=bench_ids, recipe_roots=recipe_roots)


def run(run_id: str, models_root: Path, label_dir: Path, scan_dirs: Sequence[Path], index_path: Path,
        splits_path: Path, verifier_dir: Optional[Path], seeds=(0, 1, 2), epochs: int = 30, n_boot: int = 1000,
        threads: int = 4, settings: Sequence[str] = tuple(SETTINGS), log=print,
        corpus_scan_dir: Optional[Path] = None, recipe_roots: Sequence[Path] = (), dry_run: bool = False) -> dict:
    snapshot, merge, ver_report, corpus = None, None, None, None
    if verifier_dir is not None:
        snap = load_snapshot(verifier_dir)
        ver, ver_report = verifier_labels(snap["records"])
        snapshot = snap["info"]
        log(f"verifier snapshot {snapshot['version']} sha256 {snapshot['labels_sha256'][:16]}...: "
            f"{ver_report.get('records', 0)} records, {len(ver)} usable labels")
        corpus = resolve_corpus(snap, ver, Path(verifier_dir), label_dir, splits_path,
                                Path(corpus_scan_dir) if corpus_scan_dir else Path(scan_dirs[-1]), index_path,
                                recipe_roots or DEFAULT_RECIPE_ROOTS)
        log(f"generated-recipe labels -> corpus rows: {json.dumps(corpus['report']['corpus_rows_by_split'])}, "
            f"not joined {corpus['report']['not_joined']} {json.dumps(corpus['report']['not_joined_reasons'])}")
        merge = make_merge(ver, ver_report["conflicting_finding_ids"], corpus)
    extra = {"label_snapshot": snapshot, "verifier_label_parse": ver_report, "selection": SELECTION,
             "verifier_corpus_rows": corpus["report"] if corpus else None,
             "retrain": {"base_run": "triage.p43_train.run (P4.3c settings, splits, seeds, metrics)",
                         "label_merge": "verifier APPROVED POSITIVE/NEGATIVE_SCOPE over benchmark labels by "
                                        "finding_id" if snapshot else "none (benchmark labels only)"},
             "label_sources": ["verifier-snapshot", "benchmark"] if snapshot else ["verifier", "benchmark"]}
    manifest = p43_train.run(run_id, models_root, label_dir, scan_dirs, index_path, splits_path, seeds, epochs,
                             n_boot, threads, settings, log, label_merge=merge, manifest_extra=extra,
                             schema=MANIFEST_SCHEMA, extra_rows=corpus, dry_run=dry_run)
    root = Path(models_root) / run_id
    (root / "training-input.json").write_text(json.dumps(training_input_summary(manifest), indent=1, sort_keys=True),
                                              encoding="utf-8", newline="\n")
    (root / "report.md").write_text(render_report(manifest), encoding="utf-8", newline="\n")
    log(f"report: {root / 'report.md'}")
    return manifest


DEFAULT_RECIPE_ROOTS = (p43_train.REPO, Path("C:/MajorProject/AMASCA"))


def training_input_summary(manifest: dict) -> dict:
    """Per setting: labelled rows from the benchmark table vs verifier rows, per split and label value, C1 and C2."""
    return {"run_id": manifest["run_id"], "dry_run": bool(manifest.get("dry_run")),
            "label_snapshot": (manifest.get("label_snapshot") or {}).get("version"),
            "verifier_corpus_rows": manifest.get("verifier_corpus_rows"),
            "verifier_rows_c2_withheld": manifest.get("verifier_rows_c2_withheld"),
            "settings": {s: e.get("training_input") for s, e in manifest["settings"].items()},
            "input_sha256": manifest.get("input_sha256")}


def compare_inputs(manifest: dict, reference: dict) -> dict:
    """Input sha256 and label counts against an earlier manifest (graphs compared on their decompressed content,
    because the gzip header carries a write time)."""
    import gzip as _gz
    import hashlib as _hl
    out = {"reference_run": reference.get("run_id"), "input_sha256": {}, "label_counts": {}}
    for k, v in (manifest.get("input_sha256") or {}).items():
        ref = (reference.get("input_sha256") or {}).get(k)
        row = {"this": v, "reference": ref, "same": v == ref}
        if k == "graphs" and v != ref:
            try:
                a = _hl.sha256(_gz.decompress(Path(manifest["input_paths"][k]).read_bytes())).hexdigest()
                b = _hl.sha256(_gz.decompress(Path(reference["input_paths"][k]).read_bytes())).hexdigest()
                row.update(content_this=a, content_reference=b, same_content=a == b)
            except (OSError, KeyError) as exc:
                row["content_check"] = f"not possible: {exc}"
        out["input_sha256"][k] = row
    for s, e in manifest["settings"].items():
        ref = ((reference.get("settings") or {}).get(s) or {}).get("label_counts")
        out["label_counts"][s] = {"same": e["label_counts"] == ref, "this": e["label_counts"], "reference": ref}
    return out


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
                  + (" (the trained content is benchmark-only)" if rows == 0 else "")
                  + f"; validation rows {merge.get('validation_rows_contributed', 0)}; joined by split and value "
                  f"{json.dumps(merge.get('joined_by_split_and_value', {}))}", ""]
        vc = manifest.get("verifier_corpus_rows")
        if vc:
            L += ["### Generated-recipe labels (corpus rows)", "",
                  f"- generated labels {vc['generated_labels']} {json.dumps(vc['generated_labels_by_value'])}; "
                  f"corpus rows {vc['corpus_rows']} {json.dumps(vc['corpus_rows_by_split'])}; mapped to an existing "
                  f"benchmark row {vc['mapped_to_benchmark_row']}; not joined {vc['not_joined']} "
                  f"{json.dumps(vc['not_joined_reasons'])}",
                  f"- C2: {(manifest.get('verifier_rows_c2_withheld') or {}).get('count', 0)} rows withheld from "
                  f"training / selection (no slice graph extracted); they stay in the evaluation pools", ""]
        L += ["### Training input (labelled rows by origin)", "",
              "| setting | model | split | benchmark pos | benchmark neg | verifier pos | verifier neg |",
              "|---|---|---|---|---|---|---|"]
        for setting, e in manifest["settings"].items():
            ti = e.get("training_input")
            if not ti:
                continue
            for model in ("C1", "C2"):
                for split, c in ti[model].items():
                    L.append(f"| {setting} | {model} | {split} | {c['benchmark:POSITIVE']} | {c['benchmark:NEGATIVE']} "
                             f"| {c['verifier:POSITIVE']} | {c['verifier:NEGATIVE']} |")
        L.append("")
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
    ap.add_argument("--corpus-scan-dir", default=str(CORPUS / "scan"),
                    help="corpus scan dir (results.jsonl + raw/) for generated-recipe labels")
    ap.add_argument("--recipe-roots", nargs="+", default=[str(r) for r in DEFAULT_RECIPE_ROOTS],
                    help="roots for recipe paths when the evidence copy is not readable (sha256 checked)")
    ap.add_argument("--dry-run", action="store_true", help="inputs + label assembly only, no model fitted")
    ap.add_argument("--compare-manifest", default=None, help="earlier models manifest to compare inputs with")
    a = ap.parse_args(argv)
    p43_train.low_priority(a.threads)

    def log(msg):
        print(f"{_dt.datetime.now().strftime('%H:%M:%S')} {msg}", flush=True)
    m = run(a.run_id, Path(a.models_root), Path(a.labels_dir), [Path(d) for d in a.scan_dirs], Path(a.index),
            Path(a.splits), Path(a.verifier_labels) if a.verifier_labels else None, tuple(a.seeds), a.epochs, a.boot,
            a.threads, a.settings, log, corpus_scan_dir=Path(a.corpus_scan_dir),
            recipe_roots=[Path(r) for r in a.recipe_roots], dry_run=a.dry_run)
    root = Path(a.models_root) / a.run_id
    print(json.dumps(training_input_summary(m)["settings"], indent=1, sort_keys=True))
    if a.compare_manifest:
        cmp = compare_inputs(m, json.loads(Path(a.compare_manifest).read_text(encoding="utf-8")))
        (root / "compare-inputs.json").write_text(json.dumps(cmp, indent=1, sort_keys=True), encoding="utf-8",
                                                  newline="\n")
        for k, r in cmp["input_sha256"].items():
            extra = f" (decompressed content same: {r['same_content']})" if "same_content" in r else ""
            print(f"input {k}: {'same' if r['same'] else 'differs'} as {cmp['reference_run']}{extra}")
        for s, r in cmp["label_counts"].items():
            print(f"label counts {s}: {'same' if r['same'] else 'differ'} as {cmp['reference_run']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
