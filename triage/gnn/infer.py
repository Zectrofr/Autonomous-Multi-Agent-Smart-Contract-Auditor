"""C2 inference for the pipeline: score pipeline Finding records with a registered slice GNN.

Inputs follow training exactly (triage.p43_train.run, setting unmatched_as_0, meta_features "encoder",
stats_by "source"):
  * metadata vector: the encoder stored in the manifest (FindingEncoder over the re-derived P4.2 Finding,
    detector metadata, per-source stats), standardised with the training mean / std (meta_norm in the manifest);
  * slice graph: triage.gnn.json_slice.program_from_json over the run's Slither JSON, then slice_from_detector on
    the finding's own detector record (the same code that built graphs.jsonl.gz for training).

Metadata fallback (the one C2 training used, model.py / train_gnn.py): a finding whose slice cannot be extracted
gets failed_graph(reason) -> a single empty node with extraction_failed=1, scored through the same head from its
metadata features. Every fallback is counted with its reason. Scores are uncalibrated ranking scores (the model's
logits), not probabilities.

The model file (seed PIPELINE_SEED of the registry entry's setting) is refused when its sha256 differs from the
registry entry; the manifest is refused when its sha256 differs from the entry's manifest_sha256.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

RECIPE_SEED_REASON = "no Slither detector record (recipe-declared seed or non-Slither finding)"
NO_SCAN_REASON = "no Slither JSON for this run"


def _model_file(entry: dict, setting: str, seed: int) -> Tuple[Path, str]:
    """(path, sha256) of one seed's model file; the recorded path, else the same file under models_dir."""
    files = (entry.get("model_files") or {}).get("files") or {}
    shas = (entry.get("model_files") or {}).get("sha256") or {}
    key = f"seed{seed}"
    if key not in files or key not in shas:
        raise ValueError(f"registry entry {entry.get('model_id')} has no model file for {key}")
    p = Path(files[key])
    if not p.is_file():
        p = Path(entry["models_dir"]) / setting / "gnn" / f"model-seed{seed}.pt"
    return p, shas[key]


def load_c2(entry: dict):
    """Load the promoted C2 entry: (model, encoder, meta_norm, info). Raises ValueError on any mismatch."""
    import torch
    from triage.features import FindingEncoder
    from triage.gnn.model import SliceGNN
    from triage.ml_data import file_sha256
    from triage.p43_train import PIPELINE_SEED

    manifest = Path(entry["manifest"])
    if file_sha256(manifest) != entry["manifest_sha256"]:
        raise ValueError(f"{manifest} differs from the sha256 in registry entry {entry.get('seq')}")
    doc = json.loads(manifest.read_text(encoding="utf-8"))
    setting = entry.get("setting") or "unmatched_as_0"
    st = (doc.get("settings") or {}).get(setting) or {}
    gnn = (st.get("models") or {}).get("gnn")
    if not gnn:
        raise ValueError(f"{manifest} has no trained gnn model for setting {setting}")
    hp = doc.get("gnn") or {}
    if hp.get("meta_features", "encoder") != "encoder":
        raise ValueError(f"C2 meta_features {hp.get('meta_features')!r} is not supported by the pipeline")
    pm = doc.get("pipeline_model") or {}
    if not pm.get("encoder"):
        raise ValueError(f"{manifest} has no encoder (pipeline_model.encoder)")
    enc = FindingEncoder(pm["encoder"]["min_count"], pm["encoder"]["max_vocab"])
    enc.rules, enc.categories = list(pm["encoder"]["rules"]), list(pm["encoder"]["categories"])
    names = enc.feature_names()
    norm = gnn.get("meta_norm") or {}
    if len(norm.get("mean") or []) != len(names) or len(norm.get("std") or []) != len(names):
        raise ValueError("encoder feature count does not match the C2 meta_norm in the manifest")
    seed = PIPELINE_SEED
    path, sha = _model_file(entry, setting, seed)
    if file_sha256(path) != sha:
        raise ValueError(f"{path} differs from the sha256 in registry entry {entry.get('seq')}")
    model = SliceGNN(meta_dim=len(names), hidden=int(hp.get("hidden", 32)))
    model.load_state_dict(torch.load(str(path), map_location="cpu", weights_only=True))
    model.eval()
    info = {"manifest": str(manifest), "model_path": str(path), "model_sha256": sha, "setting": setting,
            "seed": seed, "run_id": doc.get("run_id"),
            "selection_rule": f"setting {setting}, C2 slice GNN, seed {seed} (same seed rule as the C1 pipeline model)"}
    return model, enc, norm, info


def score_c2(entry: dict, shared: List[dict], scan_ctx: Optional[dict]):
    """Score pipeline Findings with the promoted C2 entry. Returns (ranker info, scores)."""
    import numpy as np
    import torch
    from torch_geometric.loader import DataLoader
    from triage.gnn.json_slice import detector_index, program_from_json, slice_from_detector
    from triage.gnn.model import graph_to_data
    from triage.gnn.slice_graph import failed_graph
    from triage.p43_train import detector_meta, line_count, pipeline_features

    model, enc, norm, info = load_c2(entry)
    mu, sd = np.array(norm["mean"], dtype=float), np.array(norm["std"], dtype=float)
    ctx = scan_ctx or {}
    doc, pf, text = ctx.get("doc"), {}, ""
    dets = ((doc or {}).get("results") or {}).get("detectors") or []
    program = None
    if doc is not None:
        text = Path(ctx["target"]).read_text(encoding="utf-8", errors="replace")
        pf = pipeline_features(doc, ctx["source_id"], ctx["build_id"], ctx["version"], Path(ctx["target"]),
                               ctx["solc"], text)
        program = program_from_json(doc)
    stats = pf.get("_stats") or {"sources": 1, "findings": 0}
    items, reasons, n_gnn = [], Counter(), 0
    for f in shared:
        ref = (f.get("scanner") or [{}])[0].get("raw_record_ref") or ""
        entry_pf, det = None, None
        if ref.startswith("scan/slither.stdout.json#/results/detectors/"):
            i = detector_index(ref)[1]
            entry_pf = pf.get(i)
            det = dets[i] if i < len(dets) else None
        if entry_pf is not None:
            raw = enc.transform(entry_pf["finding"], entry_pf["meta"], stats)
        else:
            raw = enc.transform(f, detector_meta(f["finding_id"], None, ctx.get("solc"),
                                                 line_count(text) if text else None), stats)
        if program is None:
            graph = failed_graph(NO_SCAN_REASON)
        elif det is None:
            graph = failed_graph(RECIPE_SEED_REASON)
        else:
            try:
                graph = slice_from_detector(program, det)
            except Exception as exc:  # noqa: BLE001 - a slice failure is the metadata fallback, counted
                graph = failed_graph(f"slice error: {type(exc).__name__}: {exc}")
        if graph.get("nodes"):
            n_gnn += 1
        else:
            reasons[graph.get("error") or "empty slice"] += 1
        items.append(graph_to_data(graph, list((np.array(raw, dtype=float) - mu) / sd)))
    scores: Dict[str, float] = {}
    if items:
        with torch.no_grad():
            out = [float(s) for b in DataLoader(items, batch_size=256) for s in model(b)]
        scores = {f["finding_id"]: s for f, s in zip(shared, out)}
    counts = {"findings": len(shared), "gnn_slice": n_gnn, "metadata_fallback": len(shared) - n_gnn,
              "fallback_reasons": dict(sorted(reasons.items()))}
    info.update({
        "kind": "slice-gnn",
        "model_id": f"slice-gnn:v1 ({info['run_id']}/{info['setting']}/seed{info['seed']})",
        "features": "triage.p43_train.pipeline_features (encoder metadata, stats_by=source) + "
                    "triage.gnn.json_slice slice graph from the run's Slither JSON",
        "fallback_rule": "a finding without an extracted slice is scored from its metadata features through the "
                         "same head (single empty node, extraction_failed=1), as in C2 training",
        "scoring_counts": counts,
        "note": "trained ranking score (C2 slice GNN logit, uncalibrated, not a probability)"})
    return info, scores
