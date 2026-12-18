"""Real stage implementations for pipeline.run (each one can be replaced by a stub in tests).

scan      Slither on one contract (agent.scan: pinned image in container mode, pinned solc), raw JSON kept,
          detectors turned into shared Finding records (schema 0.1.0-proposal) plus the internal finding
          form the agent and the report read. Case-seed findings are added only for approved targets whose
          source sha256 equals the contract's (join by content hash, never by name).
features  triage.features.base_features over each shared Finding (scanner impact / confidence as metadata).
rank      a trained XGBoost ranker: --xgb-dir if given; else the promoted C1 entry of the model registry
          (artifacts/models/registry.json, triage.model_registry, rule promotion-v1); with no registry (or no
          promoted C1 in it) the P4.3c rule triage.p43_train.find_pipeline_model (latest
          artifacts/models/*/manifest.json with a pipeline_model), else the scanner-severity baseline from
          triage.ml_data. The model actually used and where it came from are returned and reported.
          --ranker c2: the promoted C2 slice GNN of the registry (triage.gnn.infer; per-finding slice graph, the
          C2 training metadata fallback counted with reasons); no promoted C2 fails the stage (an unknown, never
          a switch to another model). --ranker severity: the scanner-severity baseline only.
run_job   agent.bounded.run_job: the bounded check-sequence agent, whose every try goes through the
          independent verifier (route A + two fresh route B replays).
evidence  agent.report: report entries, local AuditRegistry commitment (signed), re-verification.
export    evidence.export: attempts.jsonl + index.json.
warmup    (Ollama only) unload other resident models, then load the agent's model once with keep_alive,
          retried once; every request and the resulting GPU / CPU split (/api/ps) are recorded.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from agent import records
from agent.scan import CATEGORY, _anchor, _rel, _run_slither, build_id, scanner_record
from evidence.canonical import canonical_sha256, write_canonical
from verification import sandbox
from verification.toolchain import ToolchainMissing

FALLBACK_MODEL_ID = "baseline:scanner-severity (triage.ml_data.baseline_scores)"
XGB_COMPONENT = "ranking-xgb"
WARMUP_KEEP_ALIVE = "30m"
WARMUP_TIMEOUT_S = 300
WARMUP_RETRY_WAIT_S = 5


def shared_finding(*, source_id: str, build: str, path: str, function: Optional[str], lines: List[int],
                   category: str, scanner_name: str, scanner_version: str, rule_id: str,
                   raw_ref: str, finding_id: Optional[str] = None) -> Dict[str, Any]:
    """A Finding with exactly the proposal schema's fields; id content-addressed unless given."""
    body = {"source_id": source_id, "build_id": build,
            "location": {"path": path, "function": function or None,
                         "start_line": lines[0] if lines else None, "end_line": lines[-1] if lines else None},
            "category": category,
            "scanner": [{"name": scanner_name, "version": scanner_version, "rule_id": rule_id,
                         "raw_record_ref": raw_ref}]}
    fid = finding_id or "fd-" + canonical_sha256(body)[:16]
    return {"schema_version": records.SCHEMA_VERSION, "finding_id": fid, **body}


class RealStages:
    """Default stage set. Every method may raise; the runner records the failure as an unknown."""

    def __init__(self, xgb_dir: Optional[Path] = None, models_root: Optional[Path] = None, ranker: str = "c1"):
        self.xgb_dir = xgb_dir
        self.models_root = models_root   # default: <DEFAULT_ARTIFACTS>/models
        self.ranker = ranker             # c1 (default) | c2 | severity

    # ---- scan ---------------------------------------------------------------------------
    def scan(self, contract: Path, solc: str, run_dir: Path, seed_targets) -> Dict[str, Any]:
        rec = scanner_record()
        src_id = records_source_id(contract)
        out_dir = run_dir / "scan"
        out_dir.mkdir(parents=True, exist_ok=True)
        status, error, doc = "findings", None, None
        try:
            proc = _run_slither(contract, solc, rec)
            (out_dir / "slither.stdout.json").write_text(proc.stdout or "", encoding="utf-8")
            doc = json.loads(proc.stdout)
            if not doc.get("success"):
                status, error = "failed", str(doc.get("error"))[:2000]
        except TimeoutError as exc:
            status, error = "timeout", str(exc)
        except Exception as exc:  # noqa: BLE001 - any scanner fault is an unknown, recorded as such
            import subprocess
            if isinstance(exc, subprocess.TimeoutExpired):
                status, error = "timeout", f"slither exceeded its budget: {exc}"
            elif isinstance(exc, (ToolchainMissing, sandbox.SandboxError, json.JSONDecodeError, OSError)):
                status, error = "failed", f"{type(exc).__name__}: {str(exc)[:2000]}"
            else:
                raise
        internal, shared = [], []
        bid = build_id(src_id, solc)
        # kept for the trained ranker's features (same Finding derivation as training)
        self._scan_ctx = {"doc": doc, "source_id": src_id, "build_id": bid, "version": str(rec["version"]),
                          "target": contract, "solc": solc} if status == "findings" else None
        if status == "findings":
            for i, det in enumerate((doc.get("results") or {}).get("detectors", [])):
                check = det.get("check", "unknown")
                anchor = _anchor(det.get("elements") or [])
                cat = CATEGORY.get(check, check)
                s = shared_finding(source_id=src_id, build=bid, path=_rel(contract), function=anchor["function"],
                                   lines=anchor["lines"], category=cat, scanner_name="slither",
                                   scanner_version=str(rec["version"]), rule_id=check,
                                   raw_ref=f"scan/slither.stdout.json#/results/detectors/{i}")
                shared.append(s)
                internal.append(records.finding(
                    finding_id=s["finding_id"], source_id=src_id, build_id=bid,
                    location={"path": _rel(contract), **anchor}, category=cat,
                    scanner={"name": "slither", "version": rec["version"], "check": check,
                             "impact": det.get("impact"), "confidence": det.get("confidence")}))
            if not shared:
                status = "zero_findings"
        # Recipe-declared seeds: only targets whose source bytes hash to this contract.
        for t in seed_targets:
            s = shared_finding(source_id=src_id, build=build_id(src_id, t.solc), path=_rel(contract),
                               function=None, lines=[], category=t.category, scanner_name=f"{t.kind}-seed",
                               scanner_version="1", rule_id=f"recipe-declared:{t.category}",
                               raw_ref=_rel(t.recipe_path), finding_id=t.seed_finding_id)
            shared.append(s)
            internal.append(records.finding(
                finding_id=t.seed_finding_id, source_id=src_id, build_id=build_id(src_id, t.solc),
                location={"path": _rel(contract), "contract": t.contract, "function": None, "lines": []},
                category=t.category,
                scanner={"name": f"{t.kind}-seed", "version": "1", "check": None, "impact": None,
                         "confidence": None, "recipe_case_id": t.case_id}))
        return {"status": status, "error": error, "scanner": rec, "solc": solc,
                "internal": internal, "shared": shared}

    # ---- generate (fallback recipe when no case recipe matches) ----------------------------
    def generate_recipes(self, contract: Path, shared: List[Dict[str, Any]], existing_targets,
                         solc: str, source_id: str,
                         internal_locs: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
        """For each generator-eligible finding category with no matching approved target, try to build a
        generated recipe (verification.generate) and add it as a target. Returns {"targets", "info"}; a
        category that cannot be generated records its machine-readable skip reason. Never raises for one
        finding: a failure is a recorded skip, not a crash."""
        from verification import generate as G
        from agent.targets import generated_target, source_id as tsid
        have = {(t.source_id, t.category) for t in existing_targets}
        text = Path(contract).read_text(encoding="utf-8", errors="replace")
        internal_locs = internal_locs or {}
        new_targets, info = [], {"generated": [], "skips": {}, "attempted": []}
        done = set()
        for f in shared:
            cat = f["category"] if f["category"] in G.TEMPLATE else None
            if cat is None or (source_id, cat) in have or cat in done:
                continue
            done.add(cat)
            # the contract name comes from the internal finding (the shared Finding location has none);
            # fall back to the shared location's function if there is no internal record.
            loc = {**(f.get("location") or {}), **internal_locs.get(f["finding_id"], {})}
            contract_name = loc.get("contract")
            fn = (loc.get("function") or "").split("(")[0].split(".")[-1]
            info["attempted"].append({"finding_id": f["finding_id"], "category": cat})
            if not contract_name or not fn:
                info["skips"][cat] = {"reason": "FLAGGED_FUNCTION_NOT_FOUND",
                                      "detail": f"finding has no contract/function: {loc}"}
                continue
            fids = sorted({g["finding_id"] for g in shared if g["category"] == cat})
            try:
                res = G.generate(text, cat, fn, contract_name, source_id=source_id, split="unassigned",
                                 finding_ids=fids, scan_compiler=solc)
            except G.GeneratorSkip as exc:
                info["skips"][cat] = {"reason": exc.code, "detail": exc.detail}
                continue
            except Exception as exc:  # noqa: BLE001 - recorded skip, never a crash
                info["skips"][cat] = {"reason": "GENERATOR_ERROR", "detail": f"{type(exc).__name__}: {exc}"[:300]}
                continue
            t = generated_target(res.recipe_path)
            if t is None or t.source_id != source_id:
                info["skips"][cat] = {"reason": "SOURCE_SHA_MISMATCH",
                                      "detail": f"generated source {getattr(t, 'source_id', None)} != {source_id}"}
                continue
            new_targets.append(t)
            info["generated"].append({"gen_id": res.gen_id, "category": cat, "recipe": _rel(res.recipe_path),
                                      "changed_lines": res.changed_lines, "review_status": t.review_status})
        return {"targets": new_targets, "info": info}

    # ---- features -------------------------------------------------------------------------
    def features(self, shared: List[Dict[str, Any]], meta: Dict[str, Dict[str, Any]]) -> Dict[str, List[float]]:
        from triage.features import base_features
        return {f["finding_id"]: base_features(f, meta.get(f["finding_id"])) for f in shared}

    # ---- rank -----------------------------------------------------------------------------
    def find_xgb(self) -> Optional[Path]:
        """The trained-ranker manifest: --xgb-dir (a manifest.json or the directory holding it), else the promoted
        C1 entry of <models_root>/registry.json, else (no registry / no promoted C1) triage.p43_train.
        find_pipeline_model over <models_root> (latest created_utc with a pipeline_model whose model file exists).
        None -> severity fallback. Where the model came from is kept in self.model_source for the report."""
        from verification.attempt import DEFAULT_ARTIFACTS
        root = Path(self.models_root) if self.models_root else DEFAULT_ARTIFACTS / "models"
        if self.xgb_dir is not None:
            p = Path(self.xgb_dir)
            p = p / "manifest.json" if p.is_dir() else p
            self.model_source = {"source": "--xgb-dir", "note": f"model given with --xgb-dir {self.xgb_dir}"}
            return p if p.is_file() else None
        from triage import model_registry
        reg = root / "registry.json"
        entry = model_registry.promoted_c1(reg)
        if entry is not None:
            pm = entry.get("pipeline_model") or {}
            self.model_source = {
                "source": "registry", "registry": str(reg), "registry_model_id": entry["model_id"],
                "registry_seq": entry["seq"], "registry_entry_sha256": entry["entry_sha256"],
                "decision": {k: entry["decision"].get(k) for k in ("rule_id", "compared_against", "reason")},
                "parent": entry["parent"],
                "note": f"promoted C1 model {entry['model_id']} (registry entry {entry['seq']})"}
            manifest = Path(entry["manifest"])
            from triage.ml_data import file_sha256
            if file_sha256(manifest) != entry["manifest_sha256"]:
                raise ValueError(f"{manifest} differs from the sha256 in registry entry {entry['seq']}")
            if pm.get("sha256") and file_sha256(pm["path"]) != pm["sha256"]:
                raise ValueError(f"{pm['path']} differs from the sha256 in registry entry {entry['seq']}")
            return manifest
        from triage.p43_train import find_pipeline_model
        why = "no model registry at" if not reg.is_file() else "no promoted C1 model in the registry"
        self.model_source = {"source": "latest-manifest", "registry": None,
                             "note": f"{why} {reg}; P4.3c rule used (latest models manifest with a pipeline_model)"}
        return find_pipeline_model(root)

    def find_c2(self) -> Dict[str, Any]:
        """The promoted C2 entry of <models_root>/registry.json. Raises when there is none: --ranker c2 never
        switches to another model. Where it came from is kept in self.model_source for the report."""
        from verification.attempt import DEFAULT_ARTIFACTS
        from triage import model_registry
        root = Path(self.models_root) if self.models_root else DEFAULT_ARTIFACTS / "models"
        reg = root / "registry.json"
        if not reg.is_file():
            raise LookupError(f"--ranker c2: no model registry at {reg}; no C2 model to rank with")
        entry = model_registry.current(model_registry.load(reg), "C2")
        if entry is None:
            raise LookupError(f"--ranker c2: no promoted C2 model in {reg}")
        self.model_source = {
            "source": "registry", "registry": str(reg), "registry_model_id": entry["model_id"],
            "registry_seq": entry["seq"], "registry_entry_sha256": entry["entry_sha256"],
            "decision": {k: (entry.get("decision") or {}).get(k) for k in ("rule_id", "compared_against", "reason")},
            "parent": entry.get("parent"),
            "note": f"promoted C2 model {entry['model_id']} (registry entry {entry['seq']})"}
        return entry

    def rank(self, shared: List[Dict[str, Any]], meta: Dict[str, Dict[str, Any]],
             features: Optional[Dict[str, List[float]]]) -> Tuple[Dict[str, Any], Dict[str, float]]:
        choice = getattr(self, "ranker", "c1") or "c1"
        if choice not in ("c1", "c2", "severity"):
            raise ValueError(f"unknown ranker {choice!r} (c1, c2 or severity)")
        if choice == "c2":
            entry = self.find_c2()
            from triage.gnn.infer import score_c2
            info, scores = score_c2(entry, shared, getattr(self, "_scan_ctx", None))
            return {**info, "requested": "c2", "model_source": self.model_source}, scores
        if choice == "severity":
            from triage.ml_data import baseline_scores
            rows = [{"finding_id": f["finding_id"]} for f in shared]
            return ({"kind": "severity-baseline", "model_id": FALLBACK_MODEL_ID, "requested": "severity",
                     "model_source": {"source": "--ranker severity", "note": "scanner-severity baseline requested"},
                     "note": "scanner-severity ordering (impact*10 + confidence), not a trained model, "
                             "not a probability"},
                    {k: float(v) for k, v in baseline_scores(rows, meta, "scanner-severity", 0).items()})
        manifest = self.find_xgb()
        source = getattr(self, "model_source", None)
        if manifest is not None:
            from triage.p43_train import score_with_manifest
            info, scores = score_with_manifest(manifest, shared, getattr(self, "_scan_ctx", None))
            return {**info, "model_source": source}, scores
        from triage.ml_data import baseline_scores
        rows = [{"finding_id": f["finding_id"]} for f in shared]
        return ({"kind": "fallback-baseline", "model_id": FALLBACK_MODEL_ID, "model_source": source,
                 "note": "no trained XGBoost ranker found; scanner-severity ordering (impact*10 + confidence), "
                         "not a trained model, not a probability"},
                {k: float(v) for k, v in baseline_scores(rows, meta, "scanner-severity", 0).items()})

    # ---- agent + verifier -----------------------------------------------------------------
    def run_job(self, store, job_id: str, provider, finding: Dict[str, Any], *, run_id: str,
                artifacts_root: Path) -> Dict[str, Any]:
        from agent.bounded import run_job
        return run_job(store, job_id, provider, finding, run_id=run_id, artifacts_root=artifacts_root)

    def untested(self, run_dir: Path, run_id: str, plan: Dict[str, Any], targets, artifacts_root: Path) -> None:
        from agent.pipeline import record_untested
        record_untested(run_dir, run_id, plan, targets, artifacts_root)

    # ---- evidence + registry --------------------------------------------------------------
    def warmup(self, provider) -> Dict[str, Any]:
        return ollama_warmup(provider)

    def evidence(self, run_dir: Path, registry_dir: Path) -> Dict[str, Any]:
        from agent.report import build_report, commit_report, verify_run
        report = build_report(run_dir)
        has_evidence = any(e["evidence"] for e in report["entries"])
        commitments = commit_report(run_dir, registry_dir) if has_evidence else []
        verification = verify_run(run_dir, registry_dir) if has_evidence else {
            "ok": None, "problems": ["no attempt produced evidence; nothing committed"]}
        return {"counts": report["counts"], "commitments": commitments, "verification": verification}

    # ---- export ---------------------------------------------------------------------------
    def export(self, run_id: str, artifacts_root: Path) -> Dict[str, Any]:
        from evidence.export import export_run
        return export_run(run_id, artifacts_root)


def ollama_warmup(provider, *, keep_alive: str = WARMUP_KEEP_ALIVE, timeout_s: float = WARMUP_TIMEOUT_S,
                  retry_wait_s: float = WARMUP_RETRY_WAIT_S, http=None) -> Dict[str, Any]:
    """Load the agent's Ollama model before the first agent call (at most 2 load requests).

    Other resident models are unloaded first (keep_alive 0), so the load does not race an eviction.
    The load uses the provider's num_ctx, so the agent's first call does not trigger a reload. A load
    that fails twice raises: the stage is recorded as failed and the agent's own calls decide each try
    (an LLM failure there is INFRA_ERROR, never a negative).
    """
    host, model = getattr(provider, "host", None), getattr(provider, "model", None)
    if getattr(provider, "name", None) != "ollama" or not host or not model:
        return {"warmed": False, "note": "no Ollama provider: nothing to warm up"}
    if http is None:
        import requests as http
    out: Dict[str, Any] = {"model": model, "keep_alive": keep_alive, "unloaded": [], "loads": []}

    def ps() -> List[Dict[str, Any]]:
        return http.get(f"{host}/api/ps", timeout=10).json().get("models", []) or []

    for m in ps():
        name = m.get("name") or m.get("model")
        if name and name != model:
            t0 = time.perf_counter()
            resp = http.post(f"{host}/api/generate", json={"model": name, "keep_alive": 0}, timeout=60)
            out["unloaded"].append({"model": name, "http": resp.status_code,
                                    "ms": int((time.perf_counter() - t0) * 1000)})
    body = {"model": model, "prompt": "", "keep_alive": keep_alive, "options": {"num_ctx": 8192}}
    for n in (1, 2):
        t0 = time.perf_counter()
        rec: Dict[str, Any] = {"request": n}
        try:
            resp = http.post(f"{host}/api/generate", json=body, timeout=timeout_s)
            rec["http"] = resp.status_code
            if resp.status_code != 200:
                rec["error"] = resp.text[:500]
        except Exception as exc:  # noqa: BLE001 - recorded; the second request or the stage error says the rest
            rec["error"] = f"{type(exc).__name__}: {str(exc)[:500]}"
        rec["ms"] = int((time.perf_counter() - t0) * 1000)
        out["loads"].append(rec)
        if rec.get("http") == 200:
            break
        if n == 1:
            time.sleep(retry_wait_s)
    out["warmed"] = out["loads"][-1].get("http") == 200
    out["retried"] = len(out["loads"]) > 1
    resident = [m for m in ps() if (m.get("name") or m.get("model")) == model]
    if resident:
        size, vram = int(resident[0].get("size") or 0), int(resident[0].get("size_vram") or 0)
        out["resident"] = {"size": size, "size_vram": vram, "context_length": resident[0].get("context_length"),
                           "gpu_share": round(vram / size, 3) if size else None,
                           "processor": ("100% GPU" if size and vram >= size else "100% CPU" if not vram
                                         else f"{round(100 * (size - vram) / size)}%/{round(100 * vram / size)}% CPU/GPU")}
    if not out["warmed"]:
        raise RuntimeError(f"ollama could not load {model} in 2 requests: {json.dumps(out['loads'])[:1500]}")
    return out


def records_source_id(path: Path) -> str:
    from agent.targets import source_id
    return source_id(path)


def write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


__all__ = ["RealStages", "shared_finding", "write_jsonl", "write_canonical", "FALLBACK_MODEL_ID"]
