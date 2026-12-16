"""C2: train the slice GNN on the same family splits, labels and metrics as C1.

    python -m triage.gnn.train_gnn --findings F.jsonl --labels L.jsonl --splits data/splits/p4-splits.json \
        --source-families MAP.json --graphs GRAPHS.jsonl [--meta META.jsonl] --run-id RUN [--seeds 0 1 2]

GRAPHS.jsonl rows: {"finding_id": ..., "graph": <triage.gnn.slice_graph.build_slice output>}.
Findings without a usable graph use the metadata fallback and are counted per split.
Refuses to train (exit 2) with the same label-sufficiency rule as C1. CPU, one thread, seeded.

Outputs: artifacts/<run_id>/ranking-gnn/{report.json, model-seed<S>.pt, scores-seed<S>.jsonl}
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Dict, List, Sequence

from triage import ml_data
from triage.features import BASE_FEATURE_NAMES, base_features, family_stats

COMPONENT = "ranking-gnn"
MODEL_VERSION = "1"


def _graphs(records) -> Dict[str, dict]:
    return {r["finding_id"]: r["graph"] for r in records}


def coverage(data, graphs) -> Dict[str, dict]:
    from triage.gnn.slice_graph import GRAPH_FLAGS
    out = {}
    for split, rows in data.items():
        gs = [graphs.get(r["finding_id"]) for r in rows]
        ok = [g for g in gs if g and not g.get("flags", {}).get("extraction_failed") and g.get("nodes")]
        out[split] = {"findings": len(rows), "graph_extracted": len(ok), "metadata_fallback": len(rows) - len(ok),
                      **{f"flag_{f}": sum(bool(g["flags"].get(f)) for g in ok) for f in GRAPH_FLAGS
                         if f != "extraction_failed"}}
    return out


def train_and_evaluate(findings, data, meta, source_families, graphs, seeds: Sequence[int],
                       ks: Sequence[int] = ml_data.DEFAULT_KS, min_labels: int = ml_data.DEFAULT_MIN_LABELS,
                       epochs: int = 60, hidden: int = 32, batch_size: int = 32, lr: float = 0.005,
                       stats_by: str = "family", threads: int = 1, meta_features: str = "base",
                       extra_stats=None):
    """meta_features "base": base_features only; "encoder": the C1 feature vector (base features plus the
    scanner-rule / category one-hot, vocabulary fit on train findings), so C2 = C1 inputs + slice graph.
    stats_by as in train_xgb (family sizes, or the finding's own source only)."""
    from triage.features import FindingEncoder, source_stats, stats_key
    counts = ml_data.check_label_sufficiency(data, min_labels)
    import numpy as np
    import torch
    from torch_geometric.loader import DataLoader
    from triage.gnn.model import SliceGNN, graph_to_data
    from triage.gnn.slice_graph import failed_graph
    torch.set_num_threads(threads)

    fstats = family_stats(findings, source_families) if stats_by == "family" else source_stats(findings)
    if extra_stats and stats_by == "source":
        fstats.update(extra_stats)   # P5 verifier corpus rows, as in train_xgb
    encoder = FindingEncoder().fit([findings[r["finding_id"]] for r in data["train"]])
    featurise = encoder.transform if meta_features == "encoder" else base_features
    meta_names = encoder.feature_names() if meta_features == "encoder" else BASE_FEATURE_NAMES
    raw = {r["finding_id"]: featurise(findings[r["finding_id"]], meta.get(r["finding_id"]),
                                      fstats.get(stats_key(r, findings, stats_by)))
           for rows in data.values() for r in rows}
    train_meta = np.array([raw[r["finding_id"]] for r in data["train"]], dtype=float)
    mu, sd = train_meta.mean(axis=0), train_meta.std(axis=0)  # fit on train only
    sd[sd == 0] = 1.0
    norm = {fid: list((np.array(v) - mu) / sd) for fid, v in raw.items()}

    def to_data(row, with_label):
        graph = graphs.get(row["finding_id"]) or failed_graph("no graph record")
        return graph_to_data(graph, norm[row["finding_id"]], row["label"] if with_label else None)

    train_set = [to_data(r, True) for r in data["train"] if r["label"] is not None]
    val_rows = [r for r in data["validation"] if r["label"] is not None]
    pools = {s: (rows, [to_data(r, False) for r in rows]) for s, rows in data.items()}
    val_set = [to_data(r, False) for r in val_rows]
    y_train = [int(d.y.item()) for d in train_set]
    pos_weight = torch.tensor((len(y_train) - sum(y_train)) / sum(y_train))

    def predict(model, items) -> List[float]:
        if not items:
            return []
        model.eval()
        with torch.no_grad():
            return [float(s) for b in DataLoader(items, batch_size=256) for s in model(b)]

    per_seed, fitted = {}, {}
    for seed in seeds:
        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        model = SliceGNN(meta_dim=len(meta_names), hidden=hidden)
        opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
        loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)
        gen = torch.Generator().manual_seed(seed)
        best = (-1.0, -1, None)
        history = []
        for epoch in range(epochs):
            model.train()
            for batch in DataLoader(train_set, batch_size=batch_size, shuffle=True, generator=gen):
                opt.zero_grad()
                loss_fn(model(batch), batch.y).backward()
                opt.step()
            ap = ml_data.average_precision([r["label"] for r in val_rows], predict(model, val_set))
            history.append(ap)
            if ap is not None and ap > best[0]:
                best = (ap, epoch, {k: v.clone() for k, v in model.state_dict().items()})
        if best[2] is not None:
            model.load_state_dict(best[2])
        scores = {}
        for split, (rows, items) in pools.items():
            scores.update({r["finding_id"]: s for r, s in zip(rows, predict(model, items))})
        per_seed[str(seed)] = {"best_epoch": best[1], "validation_pr_auc_by_epoch": history,
                               "metrics": {s: ml_data.ranking_metrics(rows, scores, ks)
                                           for s, (rows, _) in pools.items()}}
        fitted[seed] = (model, scores)

    summary = {split: {"pr_auc_labeled": ml_data.mean_std(
        [per_seed[str(s)]["metrics"][split]["pr_auc_labeled"] for s in seeds])} for split in ml_data.SPLITS}
    report = {"model": f"slice-gnn:v{MODEL_VERSION}", "score_semantics": ml_data.SCORE_SEMANTICS,
              "seeds": list(seeds), "ks": list(ks), "min_labels": min_labels, "label_counts": counts,
              "graph_coverage": coverage(data, graphs),
              "hyperparameters": {"epochs": epochs, "hidden": hidden, "batch_size": batch_size, "lr": lr},
              "meta_features": meta_names, "meta_mode": meta_features, "stats_by": stats_by,
              "encoder": encoder.to_dict(), "meta_norm": {"mean": [float(v) for v in mu], "std": [float(v) for v in sd]},
              "per_seed": per_seed, "summary": summary,
              "fallback": "findings without an extracted slice are scored from metadata features "
                          "through the same head (single empty node, extraction_failed=1)"}
    return report, fitted


def main(argv: List[str] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--findings", "--labels", "--splits", "--source-families", "--graphs", "--run-id"):
        parser.add_argument(name, required=True)
    parser.add_argument("--meta")
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    parser.add_argument("--ks", type=int, nargs="+", default=list(ml_data.DEFAULT_KS))
    parser.add_argument("--min-labels", type=int, default=ml_data.DEFAULT_MIN_LABELS)
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    ml_data.add_label_arguments(parser)
    args = parser.parse_args(argv)

    findings, data, meta, input_report, hashes, source_families = ml_data.load_inputs(
        args.findings, args.labels, args.splits, args.source_families, args.meta,
        args.label_sources, args.benchmark_unmatched)
    graphs = _graphs(ml_data.read_jsonl(args.graphs))
    hashes["graphs"] = ml_data.file_sha256(args.graphs)
    try:
        report, fitted = train_and_evaluate(findings, data, meta, source_families, graphs, args.seeds,
                                            args.ks, args.min_labels, epochs=args.epochs)
    except ml_data.InsufficientLabels as exc:
        print(str(exc))
        print(json.dumps({"inputs": input_report, "label_counts": ml_data.label_counts(data),
                          "graph_coverage": coverage(data, graphs)}, indent=2))
        return 2
    import torch
    import torch_geometric
    out = ml_data.fresh_output_dir(Path(args.root), args.run_id, COMPONENT)
    report.update({"inputs": input_report, "input_sha256": hashes, "torch_version": torch.__version__,
                   "torch_geometric_version": torch_geometric.__version__, "python_version": sys.version})
    for seed, (model, scores) in fitted.items():
        torch.save(model.state_dict(), out / f"model-seed{seed}.pt")
        with open(out / f"scores-seed{seed}.jsonl", "w", encoding="utf-8") as fh:
            for fid in sorted(scores):
                fh.write(json.dumps({"finding_id": fid, "score": scores[fid],
                                     "score_semantics": ml_data.SCORE_SEMANTICS}) + "\n")
    (out / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({"output": str(out), "summary": report["summary"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
