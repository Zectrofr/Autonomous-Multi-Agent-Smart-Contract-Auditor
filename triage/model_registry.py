"""Model registry for the trained rankers (C1 XGBoost, C2 slice GNN) and the promotion rule.

    python -m triage.model_registry show
    python -m triage.model_registry register-baseline [--models-dir artifacts/models/p43c-first-20261210]
    python -m triage.model_registry decide --candidate artifacts/models/<run_id>
    python -m triage.model_registry compare --run-id <run_id>     (read only: old vs new metrics)

File: artifacts/models/registry.json (schema amasca.model-registry/v1). Append-only: entries are never edited or
removed. Every entry carries seq, the sha256 of the previous entry and its own sha256 (canonical JSON); loading checks
that chain, so an edited or dropped entry is detected and the registry is refused.

Entry: model_id, kind (C1 | C2), created (registration time), trained_utc, models dir + manifest (+ sha256), data hashes
(the manifest's input sha256), label_snapshot (version + labels sha256, or null), metrics (validation and test pools,
as reported in the manifest for the pipeline setting), selection, model files + sha256, promoted (true / false),
decision (the promotion decision record), parent (the model_id that was promoted for this kind when the entry was
written; null for the baseline).

The current model of a kind is its latest entry with promoted true. Rollback: a rejected candidate never replaces it;
a promoted candidate keeps the previous promoted model as its parent, which stays in the registry and can be
re-selected with --xgb-dir <its models dir>.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
from pathlib import Path
from typing import Dict, List, Optional

SCHEMA = "amasca.model-registry/v1"
KINDS = {"C1": ("C1_xgboost", "xgb"), "C2": ("C2_slice_gnn", "gnn")}
PIPELINE_SETTING = "unmatched_as_0"   # triage.p43_train.PIPELINE_SETTING
BASELINE_RULE_ID = "baseline-registration"
BASELINE_RUN = "p43c-first-20261210"

PROMOTION_RULE_ID = "promotion-v1"
PROMOTION_TOLERANCE = 0.01
PROMOTION_RULE = (
    "promotion-v1: a candidate of kind K is promoted only if (1) its validation PR-AUC (seed mean, pipeline setting "
    "unmatched_as_0, as reported in its models manifest) is >= the current promoted K model's validation PR-AUC - "
    "0.01, (2) both were evaluated on the same validation split (same sha256 of the split manifest), and (3) its "
    "manifest records that no test data was used for model selection. Test metrics are recorded and reported but "
    "never read by the decision. A rejected candidate is registered with promoted false and the reason; the current "
    "promoted model stays current and is the candidate's parent.")
"""The rule text recorded with every decision (see promotion_decision)."""


class RegistryError(ValueError):
    """The registry file is malformed, its chain is broken, or a request would rewrite history."""


# ------------------------------------------------------------------ file

def default_path() -> Path:
    from verification.attempt import DEFAULT_ARTIFACTS
    return (DEFAULT_ARTIFACTS / "models").resolve() / "registry.json"


def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _entry_sha(entry: dict) -> str:
    return hashlib.sha256(_canon({k: v for k, v in entry.items() if k != "entry_sha256"})).hexdigest()


def load(path) -> dict:
    """Read and verify the registry; an absent file is an empty registry."""
    path = Path(path)
    if not path.is_file():
        return {"schema": SCHEMA, "entries": []}
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("schema") != SCHEMA:
        raise RegistryError(f"{path}: unsupported schema {doc.get('schema')}")
    prev = None
    for i, e in enumerate(doc.get("entries", [])):
        if e.get("seq") != i or e.get("prev_entry_sha256") != prev or e.get("entry_sha256") != _entry_sha(e):
            raise RegistryError(f"{path}: entry {i} breaks the append-only chain (edited, reordered or removed)")
        prev = e["entry_sha256"]
    return doc


def append(path, entry: dict) -> dict:
    """Append one entry (after verifying the existing chain); writes atomically. Returns the stored entry."""
    path = Path(path)
    doc = load(path)
    entries = doc["entries"]
    if any(e["model_id"] == entry["model_id"] for e in entries):
        raise RegistryError(f"{entry['model_id']} is already registered; entries are never rewritten")
    stored = {**entry, "seq": len(entries), "prev_entry_sha256": entries[-1]["entry_sha256"] if entries else None}
    stored["entry_sha256"] = _entry_sha(stored)
    out = {"schema": SCHEMA, "rules": {PROMOTION_RULE_ID: PROMOTION_RULE}, "entries": entries + [stored]}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(out, indent=1, sort_keys=True), encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return stored


def current(doc: dict, kind: str) -> Optional[dict]:
    """The promoted model of a kind: its latest entry with promoted true."""
    for e in reversed(doc.get("entries", [])):
        if e["kind"] == kind and e["promoted"]:
            return e
    return None


# ------------------------------------------------------------------ entries from a models manifest

def _manifest_path(models_dir) -> Path:
    """Resolved (junctions / links followed), so registry paths stay valid from any checkout."""
    p = Path(models_dir)
    return (p / "manifest.json" if p.is_dir() else p).resolve()


def selection_uses_test(doc: dict) -> Optional[bool]:
    """True / False from the manifest's selection record; None when the manifest does not say (then: not promotable).
    P4.3c manifests (amasca.p43-models/v1) have no record but their code selects on validation PR-AUC only (XGB grid
    per seed, GNN epoch per seed); that is the only inference made."""
    sel = doc.get("selection")
    if isinstance(sel, dict) and isinstance(sel.get("test_used_for_selection"), bool):
        return sel["test_used_for_selection"]
    if doc.get("schema") == "amasca.p43-models/v1" and \
            (doc.get("xgb") or {}).get("selection") == "validation PR-AUC per seed":
        return False
    return None


def entry_from_manifest(models_dir, kind: str) -> dict:
    """Registry fields of one kind from a models manifest (P4.3c or P5). promoted / decision / parent are added by
    the caller. Refuses a model whose files no longer match the manifest sha256."""
    from triage.ml_data import file_sha256
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {sorted(KINDS)}")
    method, comp = KINDS[kind]
    mpath = _manifest_path(models_dir)
    doc = json.loads(mpath.read_text(encoding="utf-8"))
    st = (doc.get("settings") or {}).get(PIPELINE_SETTING) or {}
    if not st.get("trained"):
        raise ValueError(f"{mpath}: setting {PIPELINE_SETTING} was not trained")
    model = st["models"][comp]
    for name, fpath in model["files"].items():
        if file_sha256(fpath) != model["sha256"][name]:
            raise ValueError(f"{fpath} does not match the sha256 in {mpath}")
    metrics = {}
    for pool, res in (st.get("metrics") or {}).items():
        m = res["methods"].get(method) or {}
        metrics[pool] = {"pool": {k: res.get(k) for k in ("pool", "families", "positive", "negative", "unknown")},
                         "pr_auc": m.get("pr_auc"),
                         "at_k": {k: v for k, v in m.items() if k != "pr_auc"}}
    snap = doc.get("label_snapshot")
    entry = {"model_id": f"{kind}:{doc['run_id']}/{PIPELINE_SETTING}", "kind": kind, "method": method,
             "created": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "trained_utc": doc.get("created_utc"), "run_id": doc["run_id"], "setting": PIPELINE_SETTING,
             "models_dir": str(mpath.parent), "manifest": str(mpath), "manifest_sha256": file_sha256(mpath),
             "manifest_schema": doc.get("schema"), "code_commit": doc.get("code_commit"),
             "data_hashes": doc.get("input_sha256"),
             "label_snapshot": {"version": snap.get("version"), "labels_sha256": snap.get("labels_sha256")}
             if snap else None,
             "label_counts": st.get("label_counts"), "metrics": metrics,
             "selection": {"test_used_for_selection": selection_uses_test(doc),
                           "record": doc.get("selection") or (doc.get("xgb") or {}).get("selection")},
             "model_files": {"files": model["files"], "sha256": model["sha256"]},
             "pipeline_model": ({k: doc["pipeline_model"][k] for k in ("path", "sha256", "seed", "rule")}
                                if kind == "C1" and doc.get("pipeline_model") else None)}
    return entry


def val_pr_auc(entry: dict) -> Optional[float]:
    return ((entry.get("metrics") or {}).get("validation") or {}).get("pr_auc", {}).get("mean")


# ------------------------------------------------------------------ rule

def promotion_decision(candidate: dict, baseline: dict) -> dict:
    """promotion-v1 (PROMOTION_RULE). Reads only validation PR-AUC, the split hash and the selection record; test
    metrics of either entry are not read. Returns the decision record (promoted, reason, values)."""
    cv, bv = val_pr_auc(candidate), val_pr_auc(baseline)
    dec = {"rule_id": PROMOTION_RULE_ID, "rule": PROMOTION_RULE, "compared_against": baseline["model_id"],
           "candidate_val_pr_auc": cv, "baseline_val_pr_auc": bv,
           "delta": None if cv is None or bv is None else cv - bv, "tolerance": PROMOTION_TOLERANCE,
           "candidate_validation_labels": (candidate.get("label_counts") or {}).get("validation"),
           "baseline_validation_labels": (baseline.get("label_counts") or {}).get("validation")}
    split_c = (candidate.get("data_hashes") or {}).get("splits")
    split_b = (baseline.get("data_hashes") or {}).get("splits")
    if candidate["kind"] != baseline["kind"]:
        reason = f"kind {candidate['kind']} differs from the baseline's {baseline['kind']}"
    elif not split_c or split_c != split_b:
        reason = f"validation split differs (splits sha256 {split_c} vs {split_b})"
    elif (candidate.get("selection") or {}).get("test_used_for_selection") is not False:
        reason = "the candidate manifest does not record selection without test data"
    elif cv is None or bv is None:
        reason = "validation PR-AUC missing"
    elif round(cv - bv, 12) >= -PROMOTION_TOLERANCE:
        dec.update(promoted=True, reason=f"validation PR-AUC {cv:.4f} >= {bv:.4f} - {PROMOTION_TOLERANCE} "
                                         f"(delta {cv - bv:+.4f})")
        return dec
    else:
        reason = f"validation PR-AUC {cv:.4f} < {bv:.4f} - {PROMOTION_TOLERANCE} (delta {cv - bv:+.4f})"
    dec.update(promoted=False, reason=reason)
    return dec


# ------------------------------------------------------------------ commands

def register_baseline(path, models_dir, kinds=("C1", "C2")) -> List[dict]:
    """Register an already trained run (P4.3c) as the promoted baseline of each kind, parent null. No retraining.
    Refused when the kind already has an entry."""
    doc = load(path)
    out = []
    for kind in kinds:
        if any(e["kind"] == kind for e in doc["entries"]):
            raise RegistryError(f"kind {kind} already has registry entries; a baseline is registered only once")
        entry = entry_from_manifest(models_dir, kind)
        if entry["selection"]["test_used_for_selection"] is not False:
            raise RegistryError(f"{entry['manifest']}: selection without test data is not recorded")
        entry.update(promoted=True, parent=None,
                     decision={"rule_id": BASELINE_RULE_ID, "compared_against": None,
                               "candidate_val_pr_auc": val_pr_auc(entry), "baseline_val_pr_auc": None, "delta": None,
                               "reason": "first registered model of this kind: existing trained run registered as the "
                                         "promoted baseline without retraining", "promoted": True})
        out.append(append(path, entry))
        doc = load(path)
    return out


def decide(path, candidate_dir, kinds=("C1", "C2")) -> List[dict]:
    """Apply promotion-v1 to each kind of a candidate run and append the outcome (promoted or rejected)."""
    out = []
    for kind in kinds:
        doc = load(path)
        base = current(doc, kind)
        if base is None:
            raise RegistryError(f"no promoted {kind} model; run register-baseline first")
        entry = entry_from_manifest(candidate_dir, kind)
        dec = promotion_decision(entry, base)
        entry.update(promoted=dec["promoted"], parent=base["model_id"], decision=dec)
        out.append(append(path, entry))
    return out


def promoted_c1(path) -> Optional[dict]:
    """The pipeline's model: the current promoted C1 entry (None without a registry or without one)."""
    if not Path(path).is_file():
        return None
    return current(load(path), "C1")


def _fmt(v) -> str:
    return "n/a" if v is None else f"{v:.4f}"


def show(path) -> str:
    doc = load(path)
    L = [f"registry {path}: {len(doc['entries'])} entries (chain verified)", "",
         "| seq | model_id | kind | promoted | val PR-AUC | test PR-AUC | label snapshot | parent | decision |",
         "|---|---|---|---|---|---|---|---|---|"]
    for e in doc["entries"]:
        test = ((e["metrics"].get("test") or {}).get("pr_auc") or {}).get("mean")
        snap = e.get("label_snapshot")
        L.append(f"| {e['seq']} | {e['model_id']} | {e['kind']} | {'yes' if e['promoted'] else 'no'} | "
                 f"{_fmt(val_pr_auc(e))} | {_fmt(test)} | "
                 f"{(snap['version'] + ' ' + snap['labels_sha256'][:12]) if snap else 'none'} | {e['parent']} | "
                 f"{e['decision']['rule_id']}: {e['decision']['reason']} |")
    L.append("")
    for kind in KINDS:
        c = current(doc, kind)
        L.append(f"current {kind}: {c['model_id'] + ' (seq ' + str(c['seq']) + ')' if c else 'none'}")
    return "\n".join(L)


def _pool_cells(entry: dict, pool: str) -> List[str]:
    m = (entry.get("metrics") or {}).get(pool) or {}
    pr = m.get("pr_auc") or {}
    ci = pr.get("ci95")
    cells = [_fmt(pr.get("mean")) + (f" [{ci[0]:.3f}, {ci[1]:.3f}]" if ci else "")]
    for k in ("recall@10", "recall@25"):
        cells.append(_fmt(((m.get("at_k") or {}).get(k) or {}).get("mean")))
    return cells


def compare(path, run_id: str) -> str:
    """Read only: for each kind, the entry of `run_id` and its parent (the promoted model it was decided against):
    validation PR-AUC (the promotion-v1 input), the decision, and test / test_curated metrics (reported, never read
    by the decision)."""
    doc = load(path)
    by_id = {}
    for e in doc["entries"]:
        by_id[e["model_id"]] = e     # the latest entry of a model id
    L = [f"registry {path}: run {run_id}", "",
         "| kind | role | model_id | promoted | val PR-AUC | test PR-AUC | test recall@10 | test recall@25 | "
         "test_curated PR-AUC | test_curated recall@10 | test_curated recall@25 |", "|---" * 11 + "|"]
    found = False
    for kind in KINDS:
        cand = [e for e in doc["entries"] if e["kind"] == kind and e.get("run_id") == run_id]
        if not cand:
            L.append(f"| {kind} | candidate | (no entry for {run_id}) |||||||||")
            continue
        found = True
        c = cand[-1]
        parent = by_id.get(c.get("parent")) if c.get("parent") else None
        for role, e in (("old (parent)", parent), ("new", c)):
            if e is None:
                L.append(f"| {kind} | {role} | none |||||||||")
                continue
            vm = ((e.get("metrics") or {}).get("validation") or {}).get("pr_auc") or {}
            ci = vm.get("ci95")
            val = _fmt(vm.get("mean")) + (f" [{ci[0]:.3f}, {ci[1]:.3f}]" if ci else "")
            L.append(f"| {kind} | {role} | {e['model_id']} | {'yes' if e['promoted'] else 'no'} | {val} | "
                     + " | ".join(_pool_cells(e, "test") + _pool_cells(e, "test_curated")) + " |")
        L.append(f"| {kind} | decision | {c['decision']['rule_id']}: {c['decision']['reason']} |||||||||")
    if not found:
        L += ["", f"no registry entry for run {run_id}: run `decide --candidate <models dir>` first"]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registry", type=Path, default=None, help="default: artifacts/models/registry.json")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    rb = sub.add_parser("register-baseline")
    rb.add_argument("--models-dir", type=Path, default=None, help=f"default: artifacts/models/{BASELINE_RUN}")
    dc = sub.add_parser("decide")
    dc.add_argument("--candidate", type=Path, required=True)
    for p in (rb, dc):
        p.add_argument("--kinds", nargs="+", default=list(KINDS), choices=list(KINDS))
    cp = sub.add_parser("compare")
    cp.add_argument("--run-id", required=True)
    a = ap.parse_args(argv)
    path = a.registry or default_path()
    if a.cmd == "compare":
        print(compare(path, a.run_id))
        return 0
    if a.cmd == "register-baseline":
        for e in register_baseline(path, a.models_dir or path.parent / BASELINE_RUN, a.kinds):
            print(f"registered {e['model_id']} (seq {e['seq']}), promoted baseline, val PR-AUC {_fmt(val_pr_auc(e))}")
    elif a.cmd == "decide":
        for e in decide(path, a.candidate, a.kinds):
            d = e["decision"]
            print(f"{e['model_id']}: {'PROMOTED' if e['promoted'] else 'REJECTED'} vs {d['compared_against']}: "
                  f"{d['reason']}")
    print(show(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
