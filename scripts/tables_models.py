"""C1 / C2 / baseline ranking metrics from a model run manifest (artifacts/models/<run>/manifest.json)."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.regenerate_tables import sha, table

METHODS = ["C1_xgboost", "C2_slice_gnn", "severity", "random"]
SPLITS = ["validation", "test", "test_curated", "test_solidifi"]
METRICS = ["pr_auc", "precision@25", "recall@100"]


def _cell(m):
    if not m:
        return "n/a"
    if not m.get("ci95"):
        return f"{m['mean']:.3f} [no interval: {m.get('boot_valid')} valid resamples]" if m.get("mean") is not None else "n/a"
    lo, hi = m["ci95"]
    return f"{m['mean']:.3f} [{lo:.3f}, {hi:.3f}]"


def overlap(a, b) -> str:
    if not a or not b or not a.get("ci95") or not b.get("ci95"):
        return "n/a"
    return "overlap" if a["ci95"][0] <= b["ci95"][1] and b["ci95"][0] <= a["ci95"][1] else "disjoint"


def models_tables(manifest: Path) -> str:
    m = json.loads(manifest.read_text(encoding="utf-8"))
    out = ["# Ranking models: C1 vs C2 vs baselines (regenerated from the model manifest)", "",
           f"Model run `{m['run_id']}`; manifest sha256 `{sha(manifest)[:16]}`; seeds {m['seeds']}; family bootstrap "
           f"n = {m['n_boot']} (intervals: 95 % bootstrap over families, mean over seeds). Selection: "
           f"{m['selection']['xgb']} / {m['selection']['gnn']}; test used for selection: "
           f"{m['selection']['test_used_for_selection']}. Scores are ranking scores, not probabilities.", ""]
    for setting in sorted(m["settings"]):
        st = m["settings"][setting]
        if not st.get("trained"):
            out += [f"## Setting `{setting}`: not trained", "",
                    f"Recorded reason: {json.dumps(st.get('refusal') or st.get('evaluation_only'), sort_keys=True)[:400]}", ""]
            continue
        rows = []
        for sp in SPLITS:
            ms = st["metrics"].get(sp)
            if not ms:
                continue
            for meth in METHODS:
                r = ms["methods"].get(meth) or {}
                rows.append([sp, ms.get("families"), meth] + [_cell(r.get(k)) for k in METRICS])
        out += [f"## Setting `{setting}`", "", table(["split", "families", "method"] +
                                                    [f"{k} [95 %]" for k in METRICS], rows), ""]
        rows = []
        for sp in SPLITS:
            ms = st["metrics"].get(sp)
            if ms:
                a, b = ms["methods"].get("C1_xgboost", {}), ms["methods"].get("C2_slice_gnn", {})
                rows.append([sp, _cell(a.get("pr_auc")), _cell(b.get("pr_auc")),
                             overlap(a.get("pr_auc"), b.get("pr_auc"))])
        out += [f"C1 vs C2 PR-AUC intervals (`{setting}`):", "",
                table(["split", "C1 PR-AUC", "C2 PR-AUC", "intervals"], rows), ""]
    ib = m.get("input_build") or {}
    rows = [[k, v] for k, v in sorted(ib.items())]
    out += ["## C2 graph extraction (inputs of this run)", "", table(["count", "value"], rows), ""]
    return "\n".join(out)
