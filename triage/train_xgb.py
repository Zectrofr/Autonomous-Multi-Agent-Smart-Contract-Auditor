"""C1: XGBoost ranker on the frozen family splits.

    python -m triage.train_xgb --findings F.jsonl --labels L.jsonl --splits data/splits/p4-splits.json \
        --source-families MAP.json [--meta META.jsonl] --run-id RUN [--seeds 0 1 2] [--min-labels 50]

Trains only on verified (APPROVED) labels in the train split, selects hyperparameters on
validation PR-AUC, and reports PR-AUC / precision@k / recall@k on every split next to
random and scanner-severity orderings over the same pools. Refuses to train (exit 2) and
prints the counts when there are too few verified labels. Scores are uncalibrated ranking
scores, not probabilities. Single-threaded and seeded.

Outputs: artifacts/<run_id>/ranking-xgb/{report.json, model-seed<S>.json, scores-seed<S>.jsonl}
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence

from triage import ml_data
from triage.features import FindingEncoder, family_stats

COMPONENT = "ranking-xgb"
MODEL_VERSION = "1"
GRID = ({"max_depth": 2, "n_estimators": 100}, {"max_depth": 4, "n_estimators": 100},
        {"max_depth": 2, "n_estimators": 300}, {"max_depth": 4, "n_estimators": 300})


def _matrix(encoder, rows, findings, meta, fstats, stats_by="family"):
    import numpy as np
    from triage.features import stats_key
    return np.array([encoder.transform(findings[r["finding_id"]], meta.get(r["finding_id"]),
                                       fstats.get(stats_key(r, findings, stats_by))) for r in rows], dtype=float)


def _fit(params, x, y, seed, nthread=1, subsample=1.0):
    from xgboost import XGBClassifier
    pos = int(sum(y))
    model = XGBClassifier(objective="binary:logistic", tree_method="hist", learning_rate=0.1,
                          subsample=subsample, colsample_bytree=subsample, n_jobs=nthread, random_state=seed,
                          scale_pos_weight=(len(y) - pos) / pos, eval_metric="aucpr", **params)
    model.fit(x, y)
    return model


def _scores(model, x, rows) -> Dict[str, float]:
    if not rows:
        return {}
    return {r["finding_id"]: float(s) for r, s in zip(rows, model.predict_proba(x)[:, 1])}


def train_and_evaluate(findings, data, meta, source_families, seeds: Sequence[int],
                       ks: Sequence[int] = ml_data.DEFAULT_KS, min_labels: int = ml_data.DEFAULT_MIN_LABELS,
                       grid=GRID, stats_by: str = "family", nthread: int = 1, subsample: float = 1.0,
                       extra_stats=None):
    """Returns (report, {seed: (model, scores)}). Raises InsufficientLabels before any fitting.

    stats_by "family" (default) uses unlabeled family sizes; "source" uses the finding's own source only
    (1 source, its finding count), which is what a single-contract pipeline run can compute.
    subsample < 1 row / column subsampling makes the seeds differ (1.0: every seed fits the same model)."""
    from triage.features import source_stats
    counts = ml_data.check_label_sufficiency(data, min_labels)
    fstats = family_stats(findings, source_families) if stats_by == "family" else source_stats(findings)
    if extra_stats and stats_by == "source":
        # P5 verifier corpus rows: the table holds only the tested finding of a corpus source, so its source size
        # is the scan record's finding count (what a single-contract run computes), given by the caller.
        fstats.update(extra_stats)
    train_labeled = [r for r in data["train"] if r["label"] is not None]
    val_labeled = [r for r in data["validation"] if r["label"] is not None]
    # Vocabulary from training findings only (labeled or not: no label is read here).
    encoder = FindingEncoder().fit([findings[r["finding_id"]] for r in data["train"]])
    x_train = _matrix(encoder, train_labeled, findings, meta, fstats, stats_by)
    y_train = [r["label"] for r in train_labeled]
    x_val = _matrix(encoder, val_labeled, findings, meta, fstats, stats_by)
    y_val = [r["label"] for r in val_labeled]
    pools = {s: (rows, _matrix(encoder, rows, findings, meta, fstats, stats_by)) for s, rows in data.items()}

    per_seed, fitted = {}, {}
    for seed in seeds:
        tried = []
        for params in grid:
            model = _fit(params, x_train, y_train, seed, nthread, subsample)
            val_scores = model.predict_proba(x_val)[:, 1]
            tried.append((ml_data.average_precision(y_val, list(val_scores)) or -1.0, params, model))
        best_ap, best_params, best_model = max(tried, key=lambda t: t[0])
        scores = {}
        for split, (rows, x) in pools.items():
            scores.update(_scores(best_model, x, rows))
        per_seed[str(seed)] = {"params": best_params,
                               "validation_pr_auc_by_params": [{"params": p, "pr_auc": a} for a, p, _ in tried],
                               "metrics": {s: ml_data.ranking_metrics(rows, scores, ks) for s, (rows, _) in pools.items()}}
        fitted[seed] = (best_model, scores)

    baselines = {}
    for policy in ("random", "scanner-severity"):
        runs = {}
        for seed in (seeds if policy == "random" else seeds[:1]):
            runs[str(seed)] = {s: ml_data.ranking_metrics(rows, ml_data.baseline_scores(rows, meta, policy, seed), ks)
                               for s, (rows, _) in pools.items()}
        baselines[policy] = runs

    summary = {split: {"pr_auc_labeled": ml_data.mean_std(
        [per_seed[str(s)]["metrics"][split]["pr_auc_labeled"] for s in seeds])} for split in ml_data.SPLITS}
    report = {"model": f"xgboost-ranker:v{MODEL_VERSION}", "score_semantics": ml_data.SCORE_SEMANTICS,
              "seeds": list(seeds), "ks": list(ks), "min_labels": min_labels, "label_counts": counts,
              "stats_by": stats_by, "subsample": subsample, "features": encoder.feature_names(), "encoder": encoder.to_dict(),
              "per_seed": per_seed, "summary": summary, "baselines": baselines}
    return report, fitted


def main(argv: List[str] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--findings", required=True)
    parser.add_argument("--labels", required=True)
    parser.add_argument("--splits", required=True)
    parser.add_argument("--source-families", required=True)
    parser.add_argument("--meta")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    parser.add_argument("--ks", type=int, nargs="+", default=list(ml_data.DEFAULT_KS))
    parser.add_argument("--min-labels", type=int, default=ml_data.DEFAULT_MIN_LABELS)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    ml_data.add_label_arguments(parser)
    args = parser.parse_args(argv)

    findings, data, meta, input_report, hashes, source_families = ml_data.load_inputs(
        args.findings, args.labels, args.splits, args.source_families, args.meta,
        args.label_sources, args.benchmark_unmatched)
    try:
        report, fitted = train_and_evaluate(findings, data, meta, source_families, args.seeds,
                                            args.ks, args.min_labels)
    except ml_data.InsufficientLabels as exc:
        print(str(exc))
        print(json.dumps({"inputs": input_report, "label_counts": ml_data.label_counts(data)}, indent=2))
        return 2
    import xgboost
    out = ml_data.fresh_output_dir(Path(args.root), args.run_id, COMPONENT)
    report.update({"inputs": input_report, "input_sha256": hashes, "xgboost_version": xgboost.__version__,
                   "python_version": sys.version})
    for seed, (model, scores) in fitted.items():
        model.save_model(str(out / f"model-seed{seed}.json"))
        with open(out / f"scores-seed{seed}.jsonl", "w", encoding="utf-8") as fh:
            for fid in sorted(scores):
                fh.write(json.dumps({"finding_id": fid, "score": scores[fid],
                                     "score_semantics": ml_data.SCORE_SEMANTICS}) + "\n")
    report["model_sha256"] = {f"seed{s}": ml_data.file_sha256(out / f"model-seed{s}.json") for s in fitted}
    (out / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({"output": str(out), "summary": report["summary"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
