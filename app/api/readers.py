"""Read-only readers for the dashboard-style endpoints (overview, dataset, models, verification).

Every value is copied from a file; the only computed numbers are counts of records in a file that was read
(e.g. case.json files per review status). A file that is absent leaves the value null and its path in
`missing`. Absent keys are never filled with 0.
"""

from __future__ import annotations

import glob
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import config as C

_CACHE: Dict[str, Tuple[float, int, Any]] = {}
_LOCK = threading.Lock()
ACCEPTED_REVIEW = ("AUTO_VALIDATED", "REVIEWED")


def load_json(path: Path) -> Any:
    """Parsed JSON, cached by (mtime, size). Raises FileNotFoundError / ValueError."""
    p = Path(path)
    st = p.stat()
    key = str(p)
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
            return hit[2]
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    with _LOCK:
        _CACHE[key] = (st.st_mtime, st.st_size, data)
    return data


class Ctx:
    """Collects the paths read (sources) and the paths that were absent or unreadable (missing)."""

    def __init__(self) -> None:
        self.sources: List[str] = []
        self.missing: List[str] = []

    def load(self, path: Optional[Path], *, label: Optional[str] = None) -> Any:
        if path is None:
            if label:
                self.add_missing(label)
            return None
        p = Path(path)
        try:
            data = load_json(p)
        except (OSError, ValueError):
            self.add_missing(C.show(p))
            return None
        if C.show(p) not in self.sources:
            self.sources.append(C.show(p))
        return data

    def add_missing(self, what: str) -> None:
        if what not in self.missing:
            self.missing.append(what)

    def need(self, value: Any, path_hint: str) -> Any:
        """Record a value that should exist; a None goes into missing with the hint."""
        if value is None:
            self.add_missing(path_hint)
        return value

    def wrap(self, body: Dict[str, Any]) -> Dict[str, Any]:
        body["sources"] = list(self.sources)
        body["missing"] = list(self.missing)
        return body


def dig(obj: Any, *keys: str) -> Any:
    for k in keys:
        if not isinstance(obj, dict) or k not in obj:
            return None
        obj = obj[k]
    return obj


def newest(pattern: str) -> Optional[Path]:
    paths = glob.glob(pattern)
    return Path(max(paths, key=os.path.getmtime)) if paths else None


# ------------------------------------------------------------------------------------------- dataset

def funnel_path() -> Path:
    return C.artifacts_root() / "p42a-funnel" / "funnel.json"


def dataset(ctx: Optional[Ctx] = None) -> Dict[str, Any]:
    ctx = ctx or Ctx()
    fp = funnel_path()
    f = ctx.load(fp)
    ip = C.corpus_root() / "index_stats.json"
    istats = ctx.load(ip)
    pp = C.corpus_root() / "provenance.json"
    prov = ctx.load(pp)
    total = dig(f, "total") or {}
    funnel = {
        "raw_unique": ctx.need(dig(istats, "unique_raw_sha256_total"), C.show(ip) + "#unique_raw_sha256_total")
        if istats is not None else None,
        "inventory": total.get("inventory"),
        "scan_set": total.get("scan_set"),
        "compiled": total.get("compiled"),
        "scanned": total.get("scanned"),
        "sources_with_findings": total.get("sources_with_findings"),
        "findings": total.get("findings"),
        "scan_set_without_result": dig(f, "scan_set_without_result"),
        "results": dig(f, "results"),
    }
    if f is not None:
        for k in ("inventory", "scan_set", "compiled", "scanned", "findings"):
            if funnel[k] is None:
                ctx.add_missing(f"{C.show(fp)}#total.{k}")
    sources = []
    uniq = dig(istats, "unique_raw_sha256_per_dataset") or {}
    read = dig(istats, "raw_files_read") or {}
    for d in (dig(prov, "datasets") or []):
        name = d.get("dataset")
        sources.append({"name": name, "repo": d.get("repo"), "revision": d.get("revision"), "url": d.get("url"),
                        "licence": d.get("license"), "download_date": d.get("download_date"),
                        "status": d.get("status") or _archive_status(d.get("archives")),
                        "reason": d.get("reason"),
                        "count": d.get("file_count_sol") if "file_count_sol" in d else _archive_files(d.get("archives")),
                        "raw_files_read": read.get(name), "unique_raw": uniq.get(name)})
    return ctx.wrap({
        "funnel": funnel,
        "by_split": dig(f, "split"),
        "by_solc": dig(f, "solc_major"),
        "statuses": dig(f, "statuses"),
        "index_stats": {k: dig(istats, k) for k in ("raw_files_read_total", "unique_raw_sha256_total",
                                                     "unique_normalised_total", "import_status")}
        if istats is not None else None,
        "sources_list": sources if prov is not None else None,
        "provenance_schema": dig(prov, "schema"),
    })


def _archive_status(archives: Any) -> Optional[str]:
    """Dataset status from its archive records: the common status if all agree, else None (unknown)."""
    sts = {a.get("status") for a in archives or [] if isinstance(a, dict)}
    return sts.pop() if len(sts) == 1 else None


def _archive_files(archives: Any) -> Optional[int]:
    """.sol files of a dataset without file_count_sol: sum of its archives' sol_files (all must be recorded)."""
    vals = [a.get("sol_files") for a in archives or [] if isinstance(a, dict)]
    return sum(vals) if vals and all(isinstance(v, int) for v in vals) else None


# ------------------------------------------------------------------------------------------- models

POOL_NAMES = {"test_curated": "curated_test", "test": "test", "validation": "validation",
              "test_solidifi": "solidifi_test"}
ARM_NAMES = {"C1": "C1 XGBoost", "C2": "C2 GNN", "severity": "severity baseline", "random": "random baseline"}


def registry_path() -> Path:
    return C.artifacts_root() / "models" / "registry.json"


def promoted(reg: Any) -> Dict[str, Dict[str, Any]]:
    """Latest promoted entry per kind (same rule as triage.model_registry.current)."""
    out: Dict[str, Dict[str, Any]] = {}
    for e in (dig(reg, "entries") or []):
        if e.get("promoted"):
            out[e.get("kind")] = e
    return out


def _pr(e: Optional[Dict[str, Any]], pool: str) -> Optional[Dict[str, Any]]:
    pr = dig(e or {}, "metrics", pool, "pr_auc")
    if not isinstance(pr, dict):
        return None
    return {"mean": pr.get("mean"), "ci95": pr.get("ci95"), "n_seeds": pr.get("n_seeds")}


def _run_and_setting(model_id: str) -> Tuple[Optional[str], Optional[str]]:
    m = re.match(r"^[^:]+:([^/]+)/(.+)$", model_id or "")
    return (m.group(1), m.group(2)) if m else (None, None)


def model_manifest_path(entry: Dict[str, Any]) -> Optional[Path]:
    """The models manifest of a registry entry: the recorded path if it exists, else
    <artifacts>/models/<run>/manifest.json (the registry records absolute paths from the training checkout)."""
    rec = entry.get("manifest")
    if rec and Path(rec).is_file() and Path(rec).resolve().is_relative_to(C.artifacts_root()):
        return Path(rec)
    run, _ = _run_and_setting(entry.get("model_id") or "")
    return C.artifacts_root() / "models" / run / "manifest.json" if run else None


def models(ctx: Optional[Ctx] = None) -> Dict[str, Any]:
    ctx = ctx or Ctx()
    rp = registry_path()
    reg = ctx.load(rp)
    if reg is None:
        return ctx.wrap({"entries": None, "promoted": {"C1": None, "C2": None}, "comparison": [], "rules": None,
                         "schema": None})
    prom = promoted(reg)
    entries = []
    for e in reg.get("entries") or []:
        entries.append({
            "seq": e.get("seq"), "kind": e.get("kind"), "model_id": e.get("model_id"), "method": e.get("method"),
            "created": e.get("created"), "promoted": e.get("promoted"),
            "current": prom.get(e.get("kind")) is e,
            "decision": e.get("decision"), "label_snapshot": e.get("label_snapshot"),
            "label_counts": e.get("label_counts"), "entry_sha256": e.get("entry_sha256"),
            "code_commit": e.get("code_commit"),
            "pr_auc": {POOL_NAMES.get(p, p): _pr(e, p) for p in (e.get("metrics") or {})},
        })
    comparison: List[Dict[str, Any]] = []
    for kind in ("C1", "C2"):
        e = prom.get(kind)
        if e is None:
            ctx.add_missing(f"{C.show(rp)}#promoted {kind}")
            continue
        for pool in ("test_curated", "test", "validation"):
            pr = _pr(e, pool)
            if pr is None:
                ctx.add_missing(f"{C.show(rp)}#entries[seq={e.get('seq')}].metrics.{pool}.pr_auc")
                continue
            comparison.append({"arm": ARM_NAMES[kind], "model_id": e.get("model_id"), "pool": POOL_NAMES[pool],
                               **pr, "source": C.show(rp)})
    # baselines (severity, random) live in the promoted C1 run's models manifest, same setting
    c1 = prom.get("C1")
    if c1 is not None:
        mp = model_manifest_path(c1)
        man = ctx.load(mp, label="models manifest of the promoted C1 entry") if mp else None
        _, setting = _run_and_setting(c1.get("model_id") or "")
        for pool in ("test_curated", "test", "validation"):
            methods = dig(man, "settings", setting or "", "metrics", pool, "methods") if man else None
            for arm in ("severity", "random"):
                pr = dig(methods, arm, "pr_auc") if isinstance(methods, dict) else None
                if not isinstance(pr, dict):
                    if man is not None:
                        ctx.add_missing(f"{C.show(mp)}#settings.{setting}.metrics.{pool}.methods.{arm}.pr_auc")
                    continue
                comparison.append({"arm": ARM_NAMES[arm], "model_id": None, "pool": POOL_NAMES[pool],
                                   "mean": pr.get("mean"), "ci95": pr.get("ci95"), "n_seeds": pr.get("n_seeds"),
                                   "source": C.show(mp)})
    return ctx.wrap({
        "schema": reg.get("schema"),
        "entries": entries,
        "promoted": {k: _promoted_summary(prom.get(k)) for k in ("C1", "C2")},
        "comparison": comparison,
        "rules": reg.get("rules"),
        "note": "PR-AUC values measure ranking quality on benchmark labels; a model score is a ranking "
                "prediction, never a verdict.",
    })


def _promoted_summary(e: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if e is None:
        return None
    return {"model_id": e.get("model_id"), "seq": e.get("seq"), "method": e.get("method"),
            "curated_pr_auc": _pr(e, "test_curated"), "label_snapshot": e.get("label_snapshot"),
            "decision": e.get("decision")}


# ------------------------------------------------------------------------------------------- labels

def snapshot_paths() -> List[Path]:
    paths = glob.glob(str(C.artifacts_root() / "labels" / "v*" / "manifest.json"))
    return sorted((Path(p) for p in paths), key=lambda p: int(re.sub(r"\D", "", p.parent.name) or 0))


def snapshots(ctx: Ctx, reg: Any) -> List[Dict[str, Any]]:
    current = {dig(e, "label_snapshot", "version") for e in promoted(reg).values()} - {None}
    paths = snapshot_paths()
    if not paths:
        ctx.add_missing(C.show(C.artifacts_root() / "labels" / "v*" / "manifest.json"))
        return []
    latest = paths[-1].parent.name
    out = []
    for p in paths:
        m = ctx.load(p)
        c = dig(m, "counts") or {}
        out.append({"version": p.parent.name, "built_at": dig(m, "built_at"), "rule_version": dig(m, "rule_version"),
                    "records": c.get("records"), "findings": c.get("findings"), "attempts": c.get("attempts"),
                    "by_label_value": c.get("by_label_value"), "by_split": c.get("by_split"),
                    "attempt_outcomes": c.get("attempt_outcomes"),
                    "sources": len(m.get("sources") or []) if isinstance(m, dict) and "sources" in m else None,
                    "current": p.parent.name in current, "latest": p.parent.name == latest,
                    "path": C.show(p)})
    return out


# ------------------------------------------------------------------------------------------- cases

def reference_rerun(ctx: Ctx) -> Optional[Dict[str, Any]]:
    """The newest reference-trigger re-run (artifacts/auto-val-*/auto_validation/rerun.json, by mtime).

    Returns the run id, policy, file path, the file's write time and its attempts grouped per case; counts are
    counts of records in that file. None when no re-run file exists (recorded in `missing`)."""
    pattern = C.artifacts_root() / "auto-val-*" / "auto_validation" / "rerun.json"
    p = newest(str(pattern))
    data = ctx.load(p, label=C.show(pattern))
    if not isinstance(data, dict):
        return None
    from datetime import datetime, timezone
    written = datetime.fromtimestamp(os.path.getmtime(p), tz=timezone.utc).isoformat(timespec="seconds")
    by_case: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    totals: Dict[str, Dict[str, int]] = {}
    for a in data.get("attempts") or []:
        if not isinstance(a, dict):
            continue
        side = a.get("side")
        rec = {k: a.get(k) for k in ("target", "verdict", "execution_status", "reason_code", "attempt_id")}
        by_case.setdefault(a.get("case_id"), {}).setdefault(side, []).append(rec)
        t = totals.setdefault(side, {"targets": 0})
        t["targets"] += 1
        key = a.get("verdict") or a.get("execution_status") or "unknown"
        t[key] = t.get(key, 0) + 1
    return {"run_id": data.get("run_id"), "policy": data.get("policy"), "path": C.show(p),
            "written_at": written, "totals": totals, "by_case": by_case}


def _criterion_detail(name: str, crit: Any) -> Optional[str]:
    """A short, copied explanation of why a criterion failed (stale recipe hash, or no job in the seed runs)."""
    d = crit.get("detail") if isinstance(crit, dict) else None
    if isinstance(d, dict) and isinstance(d.get("stale"), str):
        return d["stale"]
    if name == "all_seeds" and isinstance(d, dict):
        no_job = [r for r, v in d.items() if isinstance(v, dict)
                  and all(isinstance(v.get(s), dict) and v[s].get("detail") == "no job" for s in ("faulty", "patched"))]
        if no_job and len(no_job) == len(d):
            return "no job for this case in seed runs " + ", ".join(sorted(no_job))
    if isinstance(d, dict) and d.get("verdict"):
        return f"recorded {d.get('verdict')} / {d.get('reason_code')}"
    return d if isinstance(d, str) else None


def cases(ctx: Ctx, rr: Optional[Dict[str, Any]] = None) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Case rows; `rr` is the reference re-run from reference_rerun() (None: no per-case re-run outcomes)."""
    cd = C.cases_dir()
    paths = sorted(glob.glob(str(cd / "*" / "case.json")))
    if not paths:
        ctx.add_missing(C.show(cd / "*" / "case.json"))
        return [], {}
    man = ctx.load(cd / "manifest.json")
    av = ctx.load(cd / "auto_validation.json")
    ref = {c.get("case_id"): c for c in (dig(man, "cases") or [])}
    avc = {c.get("case_id"): c for c in (dig(av, "cases") or [])}
    av_meta = None if not isinstance(av, dict) else {k: av.get(k) for k in ("policy", "checked_at", "seed_runs",
                                                                             "case_manifest_run")}
    out, counts = [], {}
    for p in paths:
        case = ctx.load(Path(p)) or {}
        cid = case.get("case_id") or Path(p).parent.name
        rv = case.get("review") or {}
        st = rv.get("status")
        key = st or "unknown"
        counts[key] = counts.get(key, 0) + 1
        ro = dig(ref.get(cid) or {}, "reference_outcome") or {}
        sides = {}
        for side in ("faulty", "patched"):
            o = ro.get(side)
            sides[side] = None if not o else {k: o.get(k) for k in ("verdict", "execution_status", "reason_code",
                                                                    "replays_violated", "attempt_id",
                                                                    "manifest_valid")}
        a = avc.get(cid)
        vdir = Path(p).parent / "variants"
        vfiles = sorted(glob.glob(str(vdir / "*" / "variant.json")))
        pinned = 0
        for vf in vfiles:
            vj = ctx.load(Path(vf)) or {}
            if vj.get("pinned_via"):
                pinned += 1
        out.append({"case_id": cid, "class": case.get("class"), "family_id": case.get("family_id"),
                    "description": case.get("description"), "review_status": st, "reviewer": rv.get("reviewer"),
                    "review_date": rv.get("date"),
                    "faulty": sides["faulty"], "patched": sides["patched"],
                    "review_note": rv.get("note"), "review_checked": rv.get("checked"),
                    "auto_validation": None if a is None else {
                        "qualifies": a.get("qualifies"), "failed": a.get("failed"),
                        "failed_detail": {f: _criterion_detail(f, dig(a, "criteria", f)) for f in (a.get("failed") or [])},
                        **(av_meta or {})},
                    "rerun": None if rr is None else (rr["by_case"].get(cid)),
                    "variants": {"total": len(vfiles), "pinned": pinned} if vdir.is_dir() else None})
    return out, counts


def case_kpis(case_rows: List[Dict[str, Any]], counts: Dict[str, int]) -> Dict[str, Any]:
    """Case figures shown on Overview and Verification (one computation for both pages). null when no case.json
    was found (unknown, never 0)."""
    if not case_rows:
        return {"validated_cases": None, "cases_total": None, "qualifies_now": None, "variants_total": None,
                "variants_pinned": None}
    av_known = [c for c in case_rows if isinstance(c.get("auto_validation"), dict)
                and c["auto_validation"].get("qualifies") is not None]
    var = [c["variants"] for c in case_rows if isinstance(c.get("variants"), dict)]
    return {"validated_cases": sum(v for k, v in counts.items() if k in ACCEPTED_REVIEW),
            "cases_total": len(case_rows),
            "qualifies_now": sum(1 for c in av_known if c["auto_validation"]["qualifies"] is True) if av_known else None,
            "variants_total": sum(v.get("total") or 0 for v in var) if var else None,
            "variants_pinned": sum(v.get("pinned") or 0 for v in var) if var else None}


def verification(ctx: Optional[Ctx] = None) -> Dict[str, Any]:
    ctx = ctx or Ctx()
    rr = reference_rerun(ctx)
    case_rows, counts = cases(ctx, rr)
    reg = ctx.load(registry_path())
    snaps = snapshots(ctx, reg)
    ar = C.artifacts_root()
    sel_p = newest(str(ar / "gen-sel-*" / "selection" / "summary.json"))
    bat_p = newest(str(ar / "gen-batch-*" / "generated-batch-summary.json"))
    sel = ctx.load(sel_p, label=C.show(ar / "gen-sel-*" / "selection" / "summary.json"))
    bat = ctx.load(bat_p, label=C.show(ar / "gen-batch-*" / "generated-batch-summary.json"))
    selection = None
    if isinstance(sel, dict):
        selection = {k: sel.get(k) for k in ("run_id", "policy_version", "model_id", "note", "candidates", "fillable",
                                             "budget", "selected", "rank_picks", "exploration_picks",
                                             "exploration_probability", "selected_by_split", "selected_by_category",
                                             "stage_a_skip_reasons", "written_at") if k in sel}
        selection["stage_c_outcomes"] = dig(sel, "stage_c", "outcomes")
    batch = None
    if isinstance(bat, dict):
        entries = []
        for e in bat.get("entries") or []:
            acc = e.get("accept") or {}
            conf = acc.get("confirm")
            entries.append({"gen_id": e.get("gen_id"), "category": e.get("category"), "seeds": e.get("seeds"),
                            "qualifies": acc.get("qualifies"), "failed": acc.get("failed"),
                            "confirm": {k: conf.get(k) for k in ("verdict", "execution_status", "reason_code")}
                            if isinstance(conf, dict) else None})
        batch = {"run_id": bat.get("run_id"), "updated_at": bat.get("updated_at"),
                 "status_counts": bat.get("status_counts"), "entries": entries}
    man = load_json(C.cases_dir() / "manifest.json") if (C.cases_dir() / "manifest.json").is_file() else None
    # The reference trigger outcomes per side were recorded by this case manifest run (before review).
    case_manifest = None if not isinstance(man, dict) else {"run_id": man.get("run_id"),
                                                            "written_at": man.get("written_at"),
                                                            "path": C.show(C.cases_dir() / "manifest.json")}
    rerun = None if rr is None else {k: rr[k] for k in ("run_id", "policy", "path", "written_at", "totals")}
    return ctx.wrap({"cases": case_rows, "status_counts": counts, "kpis": case_kpis(case_rows, counts),
                     "case_manifest": case_manifest,
                     "reference_rerun": rerun,
                     "snapshots": snaps, "generated": {"selection": selection, "batch": batch},
                     "note": "UNCONFIRMED means no violation was established within the budget; it is not "
                             "evidence of safety. Missing outcomes are unknown, not negative."})


# ------------------------------------------------------------------------------------------- overview

def overview(ctx: Optional[Ctx] = None, recent_runs: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    ctx = ctx or Ctx()
    ip = C.corpus_root() / "index_stats.json"
    istats = ctx.load(ip)
    fp = funnel_path()
    f = ctx.load(fp)

    def from_funnel(key: str) -> Any:
        if f is None:
            return None
        return ctx.need(dig(f, "total", key), f"{C.show(fp)}#total.{key}")

    inventory = ctx.need(dig(istats, "unique_raw_sha256_total"), f"{C.show(ip)}#unique_raw_sha256_total") \
        if istats is not None else None
    case_rows, counts = cases(ctx)
    ck = case_kpis(case_rows, counts)
    rp = registry_path()
    reg = ctx.load(rp)
    snaps = snapshots(ctx, reg)
    latest = next((s for s in snaps if s["latest"]), None)
    positives = None
    if latest is not None:
        positives = dig(latest, "by_label_value", "POSITIVE")
        if positives is None:
            ctx.add_missing(f"{latest['path']}#counts.by_label_value.POSITIVE")
    prom = promoted(reg) if reg is not None else {}
    prom_out = {}
    for kind in ("C1", "C2"):
        e = prom.get(kind)
        if e is None:
            if reg is not None:
                ctx.add_missing(f"{C.show(rp)}#promoted {kind}")
            prom_out[kind] = None
            continue
        pr = _pr(e, "test_curated")
        if pr is None:
            ctx.add_missing(f"{C.show(rp)}#entries[seq={e.get('seq')}].metrics.test_curated.pr_auc")
        prom_out[kind] = {"model_id": e.get("model_id"),
                          "curated_pr_auc": None if pr is None else {"mean": pr["mean"], "ci95": pr["ci95"]}}
    kpis = {
        "inventory": inventory,
        "scan_set": from_funnel("scan_set"),
        "scanned": from_funnel("scanned"),
        "findings": from_funnel("findings"),
        "validated_cases": ck["validated_cases"],
        "cases_total": ck["cases_total"],
        "qualifies_now": ck["qualifies_now"],
        "verifier_positives": positives,
        "latest_snapshot": latest["version"] if latest else None,
        "promoted": prom_out,
    }
    return ctx.wrap({"kpis": kpis, "case_status_counts": counts, "recent_runs": recent_runs or [],
                     "kpi_notes": {
                         "inventory": "unique raw source sha256 values in the corpus index (index_stats.json)",
                         "validated_cases": "case.json files with review status AUTO_VALIDATED or REVIEWED (counted)",
                         "verifier_positives": "POSITIVE labels in the latest label snapshot",
                     }})
