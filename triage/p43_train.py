"""P4.3c: first trained rankers (C1 XGBoost, C2 slice GNN) on the benchmark labels, with family bootstrap CIs.

    python -m triage.p43_train --run-id RUN [--epochs 30] [--boot 1000] [--threads 4]

Inputs (read only): the P4.3b label directory (findings.jsonl, labels.jsonl, labels-meta.jsonl,
source-families.json), the bench scan (results.jsonl + raw/ Slither JSON), the main scan for the sources it holds,
the corpus index (line counts) and data/splits/p4-splits.json.

Settings (label policy; everything else identical):
  unmatched_as_0             POSITIVE = 1, every BENCHMARK_UNMATCHED = 0            (--benchmark-unmatched all)
  unmatched_excluded         BENCHMARK_UNMATCHED dropped; negatives can only be verifier NEGATIVE_SCOPE (exclude)
  unmatched_annotated_types  only BENCHMARK_UNMATCHED of a bug type annotated on that source = 0 (annotated-types)
A setting whose labels fail the sufficiency guard is not trained; its counts and the refusal are recorded.

Features are computed per finding from the Finding record plus detector metadata (impact, confidence), the
compiler version, the source line count and the finding's own source size (stats_by="source"): exactly what a
single-contract pipeline run can compute (pipeline/stages.py uses `pipeline_features`). No label, family or split
information is a feature.

Outputs: <models-root>/<run_id>/{manifest.json, inputs/, <setting>/{xgb,gnn}/...}. Scores are ranking scores.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence

REPO = Path(__file__).resolve().parents[1]
CORPUS = Path("C:/MajorProject/corpus")
SETTINGS = {"unmatched_as_0": "all", "unmatched_excluded": "exclude", "unmatched_annotated_types": "annotated-types"}
PIPELINE_SETTING = "unmatched_as_0"
PIPELINE_SEED = 0
KS = (10, 25, 50, 100)
STATS_BY = "source"
MANIFEST_SCHEMA = "amasca.p43-models/v1"


def low_priority(threads: int = 4) -> None:
    """Below-normal priority and a thread cap, before numpy / xgboost / torch start their pools."""
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[var] = str(threads)
    try:
        import psutil
        proc = psutil.Process()
        proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else 10)
    except Exception as exc:  # noqa: BLE001 - priority is best effort; recorded by the caller
        print(f"warning: could not lower priority: {exc}", file=sys.stderr)


# ------------------------------------------------------------------ features shared with the pipeline

def detector_meta(finding_id: str, detector: Optional[dict], solc: Optional[str], source_lines: Optional[int]) -> dict:
    """Whitelisted pre-execution metadata (triage.features.META_FIELDS) for one Finding."""
    det = detector or {}
    return {"finding_id": finding_id, "impact": det.get("impact"), "confidence": det.get("confidence"),
            "solc_version": solc, "source_lines": source_lines, "function_visibility": None}


def line_count(text: str) -> int:
    """Same rule as the corpus index (data/p4_corpus.py)."""
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def pipeline_features(doc: dict, source_id: str, build_id: str, version: str, target: Path, solc: str,
                      source_text: str) -> Dict[int, dict]:
    """For a single-contract Slither JSON: {detector index: {"finding", "meta"}} with the P4.2 scanner's Finding
    derivation (data.p4_scan._findings: anchor, category, line rule), so pipeline features match training."""
    from data.p4_scan import _findings
    from triage.gnn.json_slice import detector_index
    dets = ((doc or {}).get("results") or {}).get("detectors") or []
    recs = _findings(doc, source_id, build_id, version, target, [(1, 1, 10 ** 9)], "scan/slither.stdout.json")
    lines = line_count(source_text)
    out = {}
    for rec in recs:
        for sc in rec["scanner"]:
            _, i = detector_index(sc["raw_record_ref"])
            out[i] = {"finding": rec, "meta": detector_meta(rec["finding_id"], dets[i] if i < len(dets) else None,
                                                            solc, lines)}
    out["_stats"] = {"sources": 1, "findings": len(recs)}
    return out


# ------------------------------------------------------------------ input build (meta + graphs)

def _scan_results(paths: Sequence[Path], wanted: set) -> Dict[str, dict]:
    out = {}
    for path in paths:
        if not path.is_file():
            continue
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if '"source_id"' not in line:
                    continue
                sid = line[line.index('"source_id"') + 13: line.index('"source_id"') + 33]
                if sid not in wanted:
                    continue
                rec = json.loads(line)
                if rec["source_id"] in wanted and rec.get("status") == "scanned":
                    out[rec["source_id"]] = {"compiler": rec.get("compiler"), "results": str(path)}
    return out


def _line_counts(index_path: Path, wanted: set) -> Dict[str, int]:
    out = {}
    with open(index_path, encoding="utf-8") as fh:
        for line in fh:
            sid = line[15:35]   # {"source_id": "src-xxxxxxxxxxxxxxxx" ...
            if sid in wanted:
                rec = json.loads(line)
                out[rec["source_id"]] = rec.get("line_count")
    return out


def _write_source_rows(source_findings: List[dict], doc: Optional[dict], solc: Optional[str],
                       source_lines: Optional[int], mfh, gfh, report: Counter) -> None:
    """Meta + slice-graph rows of one source's findings (shared by the benchmark and the verifier corpus rows, so
    both are featurised by the same code)."""
    from triage.gnn.json_slice import detector_index, program_from_json, slice_from_detector
    dets = ((doc or {}).get("results") or {}).get("detectors") or []
    program = program_from_json(doc) if doc else {"functions": {}}
    for f in sorted(source_findings, key=lambda r: r["finding_id"]):
        _, i = detector_index(f["scanner"][0]["raw_record_ref"])
        det = dets[i] if i < len(dets) else None
        mfh.write(json.dumps(detector_meta(f["finding_id"], det, solc, source_lines), sort_keys=True) + "\n")
        try:
            graph = slice_from_detector(program, det)
        except Exception as exc:  # noqa: BLE001 - a slice failure is a fallback, counted
            from triage.gnn.slice_graph import failed_graph
            graph = failed_graph(f"slice error: {type(exc).__name__}: {exc}")
        report["graph_extracted" if graph.get("nodes") else "fallback:" + graph.get("error", "empty")] += 1
        gfh.write(json.dumps({"finding_id": f["finding_id"], "graph": graph}, sort_keys=True) + "\n")


def build_inputs(label_dir: Path, scan_dirs: Sequence[Path], index_path: Path, out_dir: Path) -> dict:
    """Write inputs/meta.jsonl and inputs/graphs.jsonl.gz; return counts (fallback reasons per source dataset)."""
    from triage.gnn.json_slice import detector_index, load_doc
    from triage.ml_data import read_jsonl
    findings = read_jsonl(label_dir / "findings.jsonl")
    sids = {f["source_id"] for f in findings}
    results = _scan_results([d / "results.jsonl" for d in scan_dirs], sids)
    lines = _line_counts(index_path, sids)
    by_source = defaultdict(list)
    for f in findings:
        by_source[f["source_id"]].append(f)
    out_dir.mkdir(parents=True, exist_ok=True)
    report = Counter()
    with open(out_dir / "meta.jsonl", "w", encoding="utf-8") as mfh, \
            gzip.open(out_dir / "graphs.jsonl.gz", "wt", encoding="utf-8") as gfh:
        for sid in sorted(by_source):
            ref = by_source[sid][0]["scanner"][0]["raw_record_ref"]
            raw_rel, _ = detector_index(ref)
            raw = next((d / raw_rel for d in scan_dirs if (d / raw_rel).is_file()), None)
            doc = load_doc(raw) if raw else None
            report["sources_raw_found" if doc else "sources_raw_missing"] += 1
            solc = (results.get(sid) or {}).get("compiler")
            report["sources_with_compiler" if solc else "sources_without_compiler"] += 1
            _write_source_rows(by_source[sid], doc, solc, lines.get(sid), mfh, gfh, report)
    return dict(report)


def build_extra_inputs(extra: dict, out_dir: Path) -> dict:
    """Verifier corpus rows (triage.p5_corpus_rows): write inputs/verifier-findings.jsonl, verifier-meta.jsonl and
    verifier-graphs.jsonl.gz with the benchmark featurisation (_write_source_rows). Each row carries its own scan
    context (raw Slither doc path, scan compiler, index line count), resolved and sha-checked by the resolver."""
    from triage.gnn.json_slice import load_doc
    out_dir.mkdir(parents=True, exist_ok=True)
    report = Counter()
    rows = sorted(extra["rows"], key=lambda r: r["finding"]["finding_id"])
    with open(out_dir / "verifier-findings.jsonl", "w", encoding="utf-8", newline="\n") as ffh:
        for r in rows:
            ffh.write(json.dumps(r["finding"], sort_keys=True) + "\n")
    with open(out_dir / "verifier-meta.jsonl", "w", encoding="utf-8", newline="\n") as mfh, \
            gzip.open(out_dir / "verifier-graphs.jsonl.gz", "wt", encoding="utf-8") as gfh:
        for r in rows:
            doc = load_doc(Path(r["raw_doc"])) if r.get("raw_doc") else None
            report["sources_raw_found" if doc else "sources_raw_missing"] += 1
            _write_source_rows([r["finding"]], doc, r.get("compiler"), r.get("source_lines"), mfh, gfh, report)
    return dict(report)


def source_datasets(label_dir: Path) -> Dict[str, str]:
    from triage.ml_data import read_jsonl
    return {m["source_id"]: m["benchmark"] for m in read_jsonl(label_dir / "labels-meta.jsonl")}


# ------------------------------------------------------------------ metrics with family bootstrap

def ap_np(y, s) -> Optional[float]:
    """Average precision (ties share one threshold), same definition as ml_data.average_precision."""
    import numpy as np
    y, s = np.asarray(y, dtype=float), np.asarray(s, dtype=float)
    total = y.sum()
    if len(y) == 0 or total == 0 or total == len(y):
        return None
    order = np.argsort(-s, kind="mergesort")
    ys, ss = y[order], s[order]
    ends = np.r_[np.nonzero(np.diff(ss))[0], len(ss) - 1]
    cum = np.cumsum(ys)[ends]
    prev = np.r_[0.0, cum[:-1]]
    return float(np.sum((cum - prev) / total * cum / (ends + 1)))


def metrics_np(label, score, tiebreak, ks=KS) -> dict:
    """label: 1 / 0 / -1 (unknown). PR-AUC over labeled rows; @k over the full pool ordered by (-score, tiebreak):
    precision = positives / labeled in the top k (unknowns are disclosed, not counted), recall = share of all
    positives in the top k, unknown_at_k = unknown rows in the top k."""
    import numpy as np
    label, score, tiebreak = np.asarray(label), np.asarray(score, dtype=float), np.asarray(tiebreak)
    m = label >= 0
    out = {"pr_auc": ap_np(label[m], score[m])}
    order = np.lexsort((tiebreak, -score))
    total_pos = int((label == 1).sum())
    for k in ks:
        top = label[order[:k]]
        pos, neg = int((top == 1).sum()), int((top == 0).sum())
        out[f"precision@{k}"] = pos / (pos + neg) if pos + neg else None
        out[f"recall@{k}"] = pos / total_pos if total_pos else None
        out[f"unknown@{k}"] = int((top < 0).sum())
    return out


def evaluate(rows: List[dict], methods: Dict[str, List[Dict[str, float]]], ks=KS, n_boot: int = 1000,
             seed: int = 12345) -> dict:
    """Per method: mean / std over its seeds on the full pool, and a 95% percentile interval of the seed-mean
    from resampling families with replacement (the same resamples for every method)."""
    import numpy as np
    if not rows:
        return {"pool": 0}
    fids = [r["finding_id"] for r in rows]
    tb = np.argsort(np.argsort(np.array(fids)))   # rank by finding_id, the ml_data tie-break
    lab = np.array([-1 if r["label"] is None else int(r["label"]) for r in rows])
    fam_rows = defaultdict(list)
    for i, r in enumerate(rows):
        fam_rows[r["family_id"]].append(i)
    fams = sorted(fam_rows)
    fam_idx = [np.array(fam_rows[f]) for f in fams]
    mats = {name: np.array([[s[f] for f in fids] for s in seeds], dtype=float) for name, seeds in methods.items()}
    names = list(metrics_np(lab[:1], [0.0], tb[:1], ks))

    def seed_mean(name, idx):
        vals = [metrics_np(lab[idx], mats[name][j, idx], tb[idx], ks) for j in range(mats[name].shape[0])]
        return vals

    out = {"pool": len(rows), "families": len(fams), "positive": int((lab == 1).sum()),
           "negative": int((lab == 0).sum()), "unknown": int((lab < 0).sum()), "n_boot": n_boot, "methods": {}}
    full = np.arange(len(rows))
    boot = {name: defaultdict(list) for name in mats}
    rng = np.random.default_rng(seed)
    for _ in range(n_boot):
        pick = rng.integers(0, len(fams), len(fams))
        idx = np.concatenate([fam_idx[p] for p in pick])
        for name in mats:
            for metric in names:
                vals = [v[metric] for v in seed_mean(name, idx) if v[metric] is not None]
                if vals:
                    boot[name][metric].append(float(np.mean(vals)))
    for name in mats:
        per_seed = seed_mean(name, full)
        res = {}
        for metric in names:
            vals = [v[metric] for v in per_seed if v[metric] is not None]
            b = boot[name][metric]
            res[metric] = {"mean": float(np.mean(vals)) if vals else None,
                           "std": float(np.std(vals)) if vals else None, "n_seeds": len(vals),
                           "ci95": [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))] if b else None,
                           "boot_valid": len(b)}
        out["methods"][name] = res
    return out


# ------------------------------------------------------------------ run

def _git_head() -> Optional[str]:
    try:
        return subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return None


def run(run_id: str, models_root: Path, label_dir: Path, scan_dirs: Sequence[Path], index_path: Path,
        splits_path: Path, seeds=(0, 1, 2), epochs: int = 30, n_boot: int = 1000, threads: int = 4,
        settings: Sequence[str] = tuple(SETTINGS), log=print, label_merge=None,
        manifest_extra: Optional[dict] = None, schema: str = MANIFEST_SCHEMA, extra_rows: Optional[dict] = None,
        dry_run: bool = False) -> dict:
    """Train and evaluate every setting; write <models_root>/<run_id>/manifest.json.

    extra_rows (P5 retrain): verifier corpus rows from triage.p5_corpus_rows.resolve ({"rows": [...]}); each row's
    Finding is featurised with the benchmark code (build_extra_inputs) and added to the findings table in its corpus
    family / split before the assembly (check_no_test_leak covers it). A row whose slice graph could not be extracted
    keeps its label for C1 but is withheld from C2 training / selection (counted in the manifest); it stays in the
    shared evaluation pools. dry_run: build the inputs and the per-setting label assembly, write the manifest
    (schema unchanged, "dry_run": true), no model is fitted.

    label_merge (P5 retrain): passed to ml_data.load_inputs, merges extra labels into the benchmark labels before
    the split assembly. manifest_extra: extra top-level manifest fields. schema: the manifest schema (P5 candidates
    use their own, so find_pipeline_model never picks an unreviewed candidate)."""
    import numpy as np
    import torch
    import torch_geometric
    import xgboost
    from triage import ml_data
    from triage.gnn import train_gnn
    from triage import train_xgb
    torch.set_num_threads(threads)
    if not __import__("re").fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id):
        raise ValueError("Invalid run ID")
    root = Path(models_root) / run_id
    if root.exists():
        raise ValueError(f"{root} already exists; use a fresh run ID")
    t0 = time.time()
    inputs = root / "inputs"
    build = build_inputs(label_dir, scan_dirs, index_path, inputs)
    log(f"inputs built in {time.time() - t0:.0f}s: {build}")
    datasets = source_datasets(label_dir)
    graphs = {r["finding_id"]: r["graph"] for r in ml_data.read_jsonl(inputs / "graphs.jsonl.gz")}
    paths = {"findings": label_dir / "findings.jsonl", "labels": label_dir / "labels.jsonl",
             "labels_meta": label_dir / "labels-meta.jsonl", "source_families": label_dir / "source-families.json",
             "splits": splits_path, "meta": inputs / "meta.jsonl", "graphs": inputs / "graphs.jsonl.gz"}
    extra, extra_stats, c2_withheld, extra_build = None, None, set(), None
    if extra_rows and extra_rows.get("rows"):
        extra_build = build_extra_inputs(extra_rows, inputs)
        log(f"verifier corpus rows: {len(extra_rows['rows'])}, inputs {extra_build}")
        extra_graphs = {r["finding_id"]: r["graph"] for r in ml_data.read_jsonl(inputs / "verifier-graphs.jsonl.gz")}
        overlap = set(extra_graphs) & set(graphs)
        if overlap:
            raise ValueError(f"verifier corpus rows repeat benchmark findings (e.g. {sorted(overlap)[0]})")
        graphs.update(extra_graphs)
        c2_withheld = {fid for fid, g in extra_graphs.items() if not g.get("nodes")}
        extra = {"findings_path": inputs / "verifier-findings.jsonl",
                 "source_families": {r["finding"]["source_id"]: r["family_id"] for r in extra_rows["rows"]},
                 "meta_path": inputs / "verifier-meta.jsonl"}
        extra_stats = {r["finding"]["source_id"]: {"sources": 1, "findings": r["source_findings"]}
                       for r in extra_rows["rows"]}
        paths.update(verifier_findings=extra["findings_path"], verifier_meta=extra["meta_path"],
                     verifier_graphs=inputs / "verifier-graphs.jsonl.gz")
    manifest = {"schema": schema, "run_id": run_id,
                "created_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "code_commit": _git_head(), "command": " ".join(sys.argv),
                "input_paths": {k: str(v) for k, v in paths.items()},
                "input_sha256": {k: ml_data.file_sha256(v) for k, v in paths.items()},
                "scan_dirs": [str(d) for d in scan_dirs], "input_build": build,
                **({"verifier_input_build": extra_build,
                    "verifier_rows_c2_withheld": {"count": len(c2_withheld), "finding_ids": sorted(c2_withheld),
                                                  "reason": "no slice graph extracted (metadata fallback only)"}}
                   if extra else {}),
                **({"dry_run": True} if dry_run else {}),
                "label_sources": ["verifier", "benchmark"], "seeds": list(seeds), "ks": list(KS),
                "stats_by": STATS_BY, "threads": threads, "n_boot": n_boot,
                "bootstrap": "families resampled with replacement within each pool, same resamples for every "
                             "method; interval = 2.5 / 97.5 percentiles of the seed-mean",
                "gnn": {"epochs": epochs, "hidden": 32, "batch_size": 32, "lr": 0.005, "meta_features": "encoder",
                        "graphs": "triage.gnn.json_slice (approximate slices from the kept Slither detector JSON)"},
                "xgb": {"grid": list(train_xgb.GRID), "subsample": 0.8, "selection": "validation PR-AUC per seed"},
                "versions": {"python": sys.version.split()[0], "numpy": np.__version__, "xgboost": xgboost.__version__,
                             "torch": torch.__version__, "torch_geometric": torch_geometric.__version__},
                "settings": {}}
    manifest.update(manifest_extra or {})
    for setting in settings:
        mode = SETTINGS[setting]
        ts = time.time()
        findings, data, meta, input_report, _, source_families = ml_data.load_inputs(
            paths["findings"], paths["labels"], splits_path, paths["source_families"], paths["meta"],
            "verifier,benchmark", mode, label_merge=label_merge, extra=extra)
        entry = {"benchmark_unmatched": mode, "label_report": input_report,
                 "label_counts": ml_data.label_counts(data), "models": {}, "metrics": {}}
        manifest["settings"][setting] = entry
        log(f"[{setting}] label counts {entry['label_counts']}")
        if extra_rows is not None:
            entry["training_input"] = training_input_report(data, set(extra_rows.get("finding_ids", ())),
                                                            c2_withheld)
        if dry_run:
            entry["trained"] = False
            entry["refusal"] = "dry run: no model fitted"
            continue
        try:
            ml_data.check_label_sufficiency(data)
        except ml_data.InsufficientLabels as exc:
            entry["trained"] = False
            entry["refusal"] = str(exc)
            log(f"[{setting}] not trained: {exc}")
            continue
        entry["trained"] = True
        out = root / setting
        rx, fx = train_xgb.train_and_evaluate(findings, data, meta, source_families, seeds, KS,
                                              stats_by=STATS_BY, nthread=threads, subsample=0.8,
                                              extra_stats=extra_stats)
        (out / "xgb").mkdir(parents=True)
        for seed, (model, scores) in fx.items():
            model.save_model(str(out / "xgb" / f"model-seed{seed}.json"))
            _write_scores(out / "xgb" / f"scores-seed{seed}.jsonl", scores)
        rx_slim = {k: rx[k] for k in ("model", "score_semantics", "features", "encoder", "stats_by", "subsample")}
        rx_slim["per_seed"] = {s: {"params": v["params"], "validation_pr_auc_by_params": v["validation_pr_auc_by_params"]}
                               for s, v in rx["per_seed"].items()}
        (out / "xgb" / "report.json").write_text(json.dumps(rx, indent=1, sort_keys=True), encoding="utf-8")
        entry["models"]["xgb"] = {**rx_slim, "files": {f"seed{s}": str(out / "xgb" / f"model-seed{s}.json") for s in fx},
                                  "sha256": {f"seed{s}": ml_data.file_sha256(out / "xgb" / f"model-seed{s}.json") for s in fx}}
        log(f"[{setting}] xgb done in {time.time() - ts:.0f}s")
        tg = time.time()
        data_gnn = data if not c2_withheld else {
            s: [dict(r, label=None) if r["finding_id"] in c2_withheld else r for r in rows] for s, rows in data.items()}
        rg, fg = train_gnn.train_and_evaluate(findings, data_gnn, meta, source_families, graphs, seeds, KS,
                                              epochs=epochs, stats_by=STATS_BY, threads=threads,
                                              meta_features="encoder", extra_stats=extra_stats)
        (out / "gnn").mkdir(parents=True)
        for seed, (model, scores) in fg.items():
            torch.save(model.state_dict(), out / "gnn" / f"model-seed{seed}.pt")
            _write_scores(out / "gnn" / f"scores-seed{seed}.jsonl", scores)
        (out / "gnn" / "report.json").write_text(json.dumps(rg, indent=1, sort_keys=True), encoding="utf-8")
        entry["models"]["gnn"] = {"model": rg["model"], "best_epoch": {s: v["best_epoch"] for s, v in rg["per_seed"].items()},
                                  "graph_coverage": rg["graph_coverage"], "meta_norm": rg["meta_norm"],
                                  "files": {f"seed{s}": str(out / "gnn" / f"model-seed{s}.pt") for s in fg},
                                  "sha256": {f"seed{s}": ml_data.file_sha256(out / "gnn" / f"model-seed{s}.pt") for s in fg}}
        log(f"[{setting}] gnn done in {time.time() - tg:.0f}s")
        entry["metrics"] = evaluate_setting(findings, data, meta, datasets, fx, fg, seeds, n_boot)
        entry["train_seconds"] = round(time.time() - ts, 1)
        log(f"[{setting}] evaluated, total {time.time() - ts:.0f}s")
    if manifest["settings"].get("unmatched_excluded", {}).get("trained") is False and \
            manifest["settings"].get(PIPELINE_SETTING, {}).get("trained"):
        manifest["settings"]["unmatched_excluded"]["evaluation_only"] = evaluate_positive_recall(
            paths, splits_path, datasets, manifest, root, n_boot, label_merge, extra)
    pm = manifest["settings"].get(PIPELINE_SETTING, {})
    if pm.get("trained"):
        manifest["pipeline_model"] = {
            "rule": f"setting {PIPELINE_SETTING}, C1 XGBoost, seed {PIPELINE_SEED}",
            "setting": PIPELINE_SETTING, "seed": PIPELINE_SEED,
            "path": pm["models"]["xgb"]["files"][f"seed{PIPELINE_SEED}"],
            "sha256": pm["models"]["xgb"]["sha256"][f"seed{PIPELINE_SEED}"],
            "encoder": pm["models"]["xgb"]["encoder"], "stats_by": STATS_BY,
            "features": pm["models"]["xgb"]["features"]}
    manifest["wall_seconds"] = round(time.time() - t0, 1)
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    log(f"manifest: {root / 'manifest.json'}")
    return manifest


def training_input_report(data, verifier_fids: set, c2_withheld: set = frozenset()) -> dict:
    """Labelled rows per split and label value, by origin (benchmark table vs verifier corpus row), for C1 and C2.
    verifier_fids: finding ids of the verifier corpus rows; c2_withheld: those withheld from C2 (no slice graph)."""
    out = {}
    for model in ("C1", "C2"):
        per = {}
        for split, rows in data.items():
            c = Counter()
            for r in rows:
                if r["label"] is None:
                    continue
                if model == "C2" and r["finding_id"] in c2_withheld:
                    c["verifier_skipped_no_graph"] += 1
                    continue
                origin = "verifier" if r["finding_id"] in verifier_fids else "benchmark"
                c[f"{origin}:{'POSITIVE' if r['label'] == 1 else 'NEGATIVE'}"] += 1
            per[split] = {k: c.get(k, 0) for k in ("benchmark:POSITIVE", "benchmark:NEGATIVE", "verifier:POSITIVE",
                                                    "verifier:NEGATIVE")}
            if model == "C2":
                per[split]["verifier_skipped_no_graph"] = c.get("verifier_skipped_no_graph", 0)
        out[model] = per
    out["note"] = ("benchmark NEGATIVE = BENCHMARK_UNMATCHED counted as 0 under the setting; verifier NEGATIVE = "
                   "APPROVED NEGATIVE_SCOPE; UNLABELED is never a row label. The test split is evaluation only.")
    return out


def _write_scores(path: Path, scores: Dict[str, float]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        for fid in sorted(scores):
            fh.write(json.dumps({"finding_id": fid, "score": scores[fid], "score_semantics": "RANKING_SCORE"}) + "\n")


def pools(findings, data, datasets) -> Dict[str, List[dict]]:
    """Evaluation pools: validation, test, and test split by benchmark (dataset of the finding's source)."""
    def ds(r):
        return datasets.get(findings[r["finding_id"]]["source_id"])
    return {"validation": data["validation"], "test": data["test"],
            "test_solidifi": [r for r in data["test"] if ds(r) == "solidifi"],
            "test_curated": [r for r in data["test"] if ds(r) == "smartbugs-curated"]}


def evaluate_setting(findings, data, meta, datasets, fx, fg, seeds, n_boot) -> dict:
    from triage import ml_data
    out = {}
    for name, rows in pools(findings, data, datasets).items():
        methods = {"C1_xgboost": [fx[s][1] for s in seeds], "C2_slice_gnn": [fg[s][1] for s in seeds],
                   "severity": [ml_data.baseline_scores(rows, meta, "scanner-severity", 0)],
                   "random": [ml_data.baseline_scores(rows, meta, "random", s) for s in seeds]}
        out[name] = evaluate(rows, methods, KS, n_boot)
    return out


def evaluate_positive_recall(paths, splits_path, datasets, manifest, root, n_boot, label_merge=None,
                             extra=None) -> dict:
    """unmatched_excluded has POSITIVE only (no negatives in any split): PR-AUC and precision are undefined, but
    recall@k of the positives and unknown@k are computable for rankers trained elsewhere (unmatched_as_0) and the
    baselines; BENCHMARK_UNMATCHED rows stay in the pool as unknown."""
    import xgboost  # noqa: F401
    from triage import ml_data
    findings, data, meta, _, _, source_families = ml_data.load_inputs(
        paths["findings"], paths["labels"], splits_path, paths["source_families"], paths["meta"],
        "verifier,benchmark", "exclude", label_merge=label_merge, extra=extra)
    out = {"note": "models trained in unmatched_as_0; evaluated with BENCHMARK_UNMATCHED as unknown"}
    seeds = manifest["seeds"]
    for name, rows in pools(findings, data, datasets).items():
        methods = {"C1_xgboost(unmatched_as_0)": [_load_scores(root, "xgb", s) for s in seeds],
                   "C2_slice_gnn(unmatched_as_0)": [_load_scores(root, "gnn", s) for s in seeds],
                   "severity": [ml_data.baseline_scores(rows, meta, "scanner-severity", 0)],
                   "random": [ml_data.baseline_scores(rows, meta, "random", s) for s in seeds]}
        out[name] = evaluate(rows, methods, KS, n_boot)
    return out


def _load_scores(root: Path, comp: str, seed: int) -> Dict[str, float]:
    from triage.ml_data import read_jsonl
    return {r["finding_id"]: r["score"] for r in read_jsonl(root / PIPELINE_SETTING / comp / f"scores-seed{seed}.jsonl")}


# ------------------------------------------------------------------ pipeline loading

def find_pipeline_model(models_root: Path) -> Optional[Path]:
    """The manifest the pipeline uses: among <models_root>/*/manifest.json with a pipeline_model whose model file
    exists, the latest created_utc (ties: larger run_id). None when there is none."""
    best = None
    for mpath in sorted(Path(models_root).glob("*/manifest.json")):
        try:
            doc = json.loads(mpath.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        pm = doc.get("pipeline_model")
        if doc.get("schema") != MANIFEST_SCHEMA or not pm or not Path(pm.get("path", "")).is_file():
            continue
        key = (doc.get("created_utc", ""), doc.get("run_id", ""))
        if best is None or key > best[0]:
            best = (key, mpath)
    return best[1] if best else None


def score_with_manifest(manifest_path: Path, shared: List[dict], scan_ctx: Optional[dict]):
    """Score pipeline Finding records with the manifest's pipeline_model (C1 XGBoost).

    Features follow training exactly: each scanner Finding is re-derived from its Slither detector record with the
    P4.2 scanner rule (pipeline_features) and gets detector impact / confidence, solc, the contract's line count and
    its own source size. Findings without a detector record (recipe-declared seeds) are encoded as they are, with
    no scanner metadata. Refuses a model file whose sha256 differs from the manifest. Returns (ranker info, scores)."""
    import numpy as np
    from xgboost import XGBClassifier
    from triage.features import FindingEncoder
    from triage.gnn.json_slice import detector_index
    from triage.ml_data import file_sha256
    doc = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    pm = doc["pipeline_model"]
    if file_sha256(pm["path"]) != pm["sha256"]:
        raise ValueError(f"model file {pm['path']} does not match the sha256 in {manifest_path}")
    enc = FindingEncoder(pm["encoder"]["min_count"], pm["encoder"]["max_vocab"])
    enc.rules, enc.categories = list(pm["encoder"]["rules"]), list(pm["encoder"]["categories"])
    if enc.feature_names() != pm["features"]:
        raise ValueError("encoder in the manifest does not reproduce the trained feature names")
    ctx = scan_ctx or {}
    pf, text = {}, ""
    if ctx.get("doc") is not None:
        text = Path(ctx["target"]).read_text(encoding="utf-8", errors="replace")
        pf = pipeline_features(ctx["doc"], ctx["source_id"], ctx["build_id"], ctx["version"], Path(ctx["target"]),
                               ctx["solc"], text)
    stats = pf.get("_stats") or {"sources": 1, "findings": 0}
    rows, from_det = [], 0
    for f in shared:
        entry = None
        ref = (f.get("scanner") or [{}])[0].get("raw_record_ref") or ""
        if ref.startswith("scan/slither.stdout.json#/results/detectors/"):
            entry = pf.get(detector_index(ref)[1])
        if entry is not None:
            from_det += 1
            rows.append(enc.transform(entry["finding"], entry["meta"], stats))
        else:
            rows.append(enc.transform(f, detector_meta(f["finding_id"], None, ctx.get("solc"),
                                                       line_count(text) if text else None), stats))
    model = XGBClassifier()
    model.load_model(str(pm["path"]))
    scores = {}
    if shared:
        probs = model.predict_proba(np.array(rows, dtype=float))[:, 1]
        scores = {f["finding_id"]: float(s) for f, s in zip(shared, probs)}
    info = {"kind": "xgboost", "model_id": f"xgboost-ranker:v1 ({doc['run_id']}/{pm['setting']}/seed{pm['seed']})",
            "model_path": pm["path"], "model_sha256": pm["sha256"], "manifest": str(manifest_path),
            "run_id": doc["run_id"], "setting": pm["setting"], "seed": pm["seed"], "selection_rule": pm["rule"],
            "features": "triage.p43_train.pipeline_features (P4.2 Finding derivation, detector metadata, "
                        "stats_by=source)",
            "findings_with_detector_features": from_det, "findings_without_detector": len(shared) - from_det,
            "note": "trained ranking score (C1 XGBoost on benchmark labels, uncalibrated, not a probability)"}
    return info, scores


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--models-root", default=str(Path("C:/MajorProject/AMASCA/artifacts/models")))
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
    low_priority(a.threads)

    def log(msg):
        print(f"{_dt.datetime.now().strftime('%H:%M:%S')} {msg}", flush=True)
    run(a.run_id, Path(a.models_root), Path(a.labels_dir), [Path(d) for d in a.scan_dirs], Path(a.index),
        Path(a.splits), tuple(a.seeds), a.epochs, a.boot, a.threads, a.settings, log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
