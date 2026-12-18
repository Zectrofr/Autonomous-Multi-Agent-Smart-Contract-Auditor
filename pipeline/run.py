"""End-to-end runner for one contract.

    python -m pipeline.run --contract PATH [--top-k 5] [--run-id ID] [--provider ollama] [--model M (default qwen2.5-coder:14b)]
                           [--max-tries 3] [--time-s 180] [--solc 0.4.26] [--xgb-dir DIR]
                           [--ranker c1|c2|severity]

Stages, in order (each timed; status ok / failed / timeout / skipped):
  source    sha256 of the contract bytes; approved targets joined by that hash only
  scan      compile + Slither -> Finding records (schema 0.1.0-proposal), plus recipe-declared seeds
            for targets whose source sha256 matches
  features  triage feature vectors per Finding
  rank      trained XGBoost ranker: --xgb-dir MANIFEST|DIR, else the promoted C1 model of
            artifacts/models/registry.json (triage.model_registry), else (no registry) the latest
            artifacts/models/*/manifest.json with a pipeline_model, else the scanner-severity baseline;
            the model, its source and registry entry are named in the report.
            --ranker c2: the promoted C2 slice GNN of the registry; findings without an extracted slice use
            the C2 metadata fallback, counted with reasons (ranker.scoring_counts); no promoted C2 fails the
            stage (unknown). --ranker severity: the scanner-severity baseline. Default c1.
  select    top-k: the k best-ranked findings that have an approved target (source sha256 + category)
            become agent jobs; one job per target. Findings with no target are UNSUPPORTED_TARGET, the
            rest NOT_SCHEDULED. Neither is a negative.
  warmup    (Ollama) load the agent's model once before the first job (other models unloaded first,
            one retry); the GPU / CPU split is recorded. Skipped when there is no job.
  agent     bounded check-sequence agent; every try is judged by the independent verifier
            (route A + two fresh route B replays)
  evidence  report entries, signed local AuditRegistry commitment, re-verification
  export    attempts.jsonl + index.json (evidence.export format)
  report    artifacts/<run_id>/report.md + report.json

A failed or timed-out stage is recorded as an unknown: findings it would have produced carry no verdict
and are never counted as negatives. CONFIRMED comes only from the verifier (oracle + fresh replays) on an
accepted (REVIEWED / AUTO_VALIDATED) recipe.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from agent import jobs as J, records
from agent.bounded import DEFAULT_BUDGET
from agent.pipeline import write_summary
from agent.targets import load_targets, index, match, source_id
from evidence.canonical import write_canonical
from schemas.proposal_validation import validate_proposal
from verification import verdicts as V
from verification.attempt import DEFAULT_ARTIFACTS
from verification.recipe import REPO_ROOT
from verification.toolchain import SOLC_VERSION

from .stages import RealStages, write_jsonl

RUNNER_VERSION = "e2e-runner-v1"
REPORT_SCHEMA = "amasca.e2e-report/v1"
DEFAULT_OLLAMA_MODEL = "qwen2.5-coder:14b"
RANKERS = ("c1", "c2", "severity")
STAGES = ("source", "scan", "features", "rank", "select", "warmup", "agent", "evidence", "export", "report")
UNKNOWN_NOTE = "unknown: this stage did not finish, so nothing after it is a verdict and nothing is a negative"


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _rel(path: Path) -> str:
    p = Path(path).resolve()
    try:
        return p.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return p.as_posix()


class Runner:
    def __init__(self, run_id: str, artifacts_root: Path):
        self.run_id = run_id
        self.root = Path(artifacts_root)
        self.run_dir = self.root / run_id
        self.stages: List[Dict[str, Any]] = []

    def stage(self, name: str, fn: Callable[[], Any], *, skip: Optional[str] = None) -> Any:
        rec: Dict[str, Any] = {"stage": name, "started_at": _now()}
        if skip:
            rec.update(status="skipped", ms=0, note=skip)
            self.stages.append(rec)
            return None
        t0 = time.perf_counter()
        try:
            out = fn()
            rec["status"] = "ok"
        except TimeoutError as exc:
            out = None
            rec.update(status="timeout", error=str(exc)[:2000], note=UNKNOWN_NOTE)
        except Exception as exc:  # noqa: BLE001 - recorded, never turned into a result
            out = None
            rec.update(status="failed", error=f"{type(exc).__name__}: {str(exc)[:2000]}",
                       traceback=traceback.format_exc()[-4000:], note=UNKNOWN_NOTE)
        rec["ms"] = int((time.perf_counter() - t0) * 1000)
        self.stages.append(rec)
        return out

    def get(self, name: str) -> Dict[str, Any]:
        return next(s for s in self.stages if s["stage"] == name)


def _job_failed(store: J.JobStore, job: Dict[str, Any], exc: BaseException) -> None:
    """A job whose stage crashed or timed out: FAILED with a null-verdict AttemptResult (unknown)."""
    reason = V.TIME_BUDGET_EXCEEDED if isinstance(exc, TimeoutError) else V.ENVIRONMENT_FAILURE
    job = store.get(job["job_id"])
    if job["state"] == J.PENDING:
        job = store.transition(job, J.RUNNING, "start")
    if job["state"] == J.RUNNING:
        res = records.untested_result(attempt_id=f"{job['job_id']}.stage-error", finding_id=job["finding_id"],
                                      reason_code=reason)
        if job.get("outcome") is None:
            store.set_outcome(job, {**res, "result_path": None, "label": None, "attempt_ids": [],
                                    "stage_error": f"{type(exc).__name__}: {str(exc)[:500]}"})
        store.transition(store.get(job["job_id"]), J.FAILED, f"stage error: {type(exc).__name__}")


def run(contract: Path, *, run_id: str, top_k: int = 5, provider=None, stages=None,
        artifacts_root: Optional[Path] = None, budget: Optional[Dict[str, Any]] = None,
        solc: Optional[str] = None, max_retries: int = 1, targets=None,
        registry_dir: Optional[Path] = None, generate: bool = True, ranker: Optional[str] = None) -> Dict[str, Any]:
    """ranker: c1 | c2 | severity; None keeps the stages' own choice (RealStages default c1)."""
    stages = stages or RealStages(ranker=ranker or "c1")
    if ranker is not None:
        stages.ranker = ranker
    if getattr(stages, "ranker", "c1") not in RANKERS:
        raise ValueError(f"ranker must be one of {RANKERS}, got {stages.ranker!r}")
    r = Runner(run_id, artifacts_root or DEFAULT_ARTIFACTS)
    if (r.run_dir / "report.json").exists():
        raise FileExistsError(f"{r.run_dir} already has a report; pick a new --run-id")
    budget = {**DEFAULT_BUDGET, **(budget or {})}
    contract = Path(contract).resolve()
    t_run = time.perf_counter()
    ctx: Dict[str, Any] = {}

    # ---- source: content hash, approved targets by hash ------------------------------------
    def _source():
        tg = targets if targets is not None else load_targets()
        sid = source_id(contract)
        same = [t for t in tg if t.source_id == sid]
        pinned = sorted({t.solc for t in same})
        use = solc or (pinned[0] if len(pinned) == 1 else SOLC_VERSION)
        ctx.update(targets=tg, source_id=sid, seed_targets=same, solc=use)
        return {"source_id": sid, "path": _rel(contract), "solc": use,
                "solc_from": "--solc" if solc else ("recipe pin (sha256 join)" if len(pinned) == 1 else "default"),
                "matching_targets": [{"case_id": t.case_id, "category": t.category,
                                      "review_status": t.review_status, "reviewed": t.reviewed} for t in same]}
    src = r.stage("source", _source)

    # ---- scan --------------------------------------------------------------------------------
    scan = r.stage("scan", lambda: stages.scan(contract, ctx["solc"], r.run_dir, ctx["seed_targets"]),
                   skip=None if src else "source stage did not finish")
    shared: List[Dict[str, Any]] = []
    if scan is not None:
        r.get("scan").update(scanner_status=scan["status"], scanner_error=scan.get("error"),
                             scanner=scan.get("scanner"), findings=len(scan["shared"]))
        if scan["status"] in ("failed", "timeout"):
            r.get("scan")["note"] = ("scanner " + scan["status"] + ": its findings are unknown (not zero, not "
                                     "negative); only recipe-declared seeds, if any, continue")
        shared = scan["shared"]
        for f in shared:
            validate_proposal("Finding", f)
        write_canonical(r.run_dir / "scan" / "findings.json", scan["internal"])   # read by agent.report
        write_jsonl(r.run_dir / "scan" / "findings.shared.jsonl", shared)
    # ---- generate: a fallback recipe for findings with no case recipe (join by source sha256) -----
    generation_info: Dict[str, Any] = {"generated": [], "skips": {}, "attempted": []}
    gen_fn = getattr(stages, "generate_recipes", None)
    # the internal findings carry the contract name (the shared/proposal Finding location may not); the
    # generator needs it to locate the flagged function, so it is passed through by finding id.
    internal_locs = {f["finding_id"]: f.get("location") or {} for f in (scan or {}).get("internal", [])}
    if generate and gen_fn is not None and shared:
        try:
            ginfo = gen_fn(contract, shared, ctx["targets"], ctx["solc"], ctx["source_id"],
                           internal_locs=internal_locs)
            ctx["targets"] = list(ctx["targets"]) + ginfo["targets"]
            generation_info = ginfo["info"]
        except Exception as exc:  # noqa: BLE001 - never crash the run; recorded as unknown
            generation_info["error"] = f"{type(exc).__name__}: {str(exc)[:500]}"
    ctx["generation"] = generation_info

    internal = {f["finding_id"]: f for f in (scan or {}).get("internal", [])}
    meta = {fid: {"impact": (f["scanner"].get("impact") or ""), "confidence": (f["scanner"].get("confidence") or ""),
                  "solc_version": ctx.get("solc")} for fid, f in internal.items()}
    have = bool(shared)
    none_note = "no findings to process" if scan is not None else "scan stage did not finish"

    # ---- features ----------------------------------------------------------------------------
    feats = r.stage("features", lambda: stages.features(shared, meta), skip=None if have else none_note)
    if feats is not None:
        write_jsonl(r.run_dir / "features" / "features.jsonl",
                    [{"finding_id": k, "features": v} for k, v in sorted(feats.items())])

    # ---- rank --------------------------------------------------------------------------------
    ranked_out = r.stage("rank", lambda: stages.rank(shared, meta, feats), skip=None if have else none_note)
    ranker = ranked_out[0] if ranked_out else None
    rank_rec = r.get("rank")
    rank_rec.update(ranker_requested=getattr(stages, "ranker", "c1"))
    if ranker:
        rank_rec.update(ranker=ranker)
    elif rank_rec["status"] in ("failed", "timeout"):
        # reported as an unknown: no ranking, no switch to another model
        ranker = {"kind": "none", "model_id": None, "requested": rank_rec["ranker_requested"],
                  "note": f"rank stage {rank_rec['status']}: {rank_rec.get('error')}; no ranking was made"}

    # ---- select (top-k) ----------------------------------------------------------------------
    def _select():
        model, scores = ranked_out
        idx = index(ctx["targets"])
        ordered = sorted(shared, key=lambda f: (-scores[f["finding_id"]], f["finding_id"]))
        taken: Dict[str, str] = {}
        entries, candidates = [], []
        for rank, f in enumerate(ordered, start=1):
            t = match(f, idx)
            e = {"finding_id": f["finding_id"], "rank": rank, "score": scores[f["finding_id"]],
                 "case_id": t.case_id if t else None, "recipe_kind": t.kind if t else None,
                 "review_status": t.review_status if t else None}
            if t is None:
                reason = (f"no approved target for category {f['category']} on this source"
                          + ("; " + ctx["generation"]["skips"][f["category"]]["reason"]
                             if f["category"] in ctx.get("generation", {}).get("skips", {}) else ""))
                e.update(decision="unsupported", note=reason)
            elif t.case_id in taken:
                e.update(decision="not_scheduled", note=f"same target and property as {taken[t.case_id]}")
            elif len(taken) >= top_k:
                e.update(decision="not_scheduled", note=f"outside the top-k (k={top_k})")
            else:
                taken[t.case_id] = f["finding_id"]
                e.update(decision="job", job_id=f"job-{rank:03d}-{t.case_id.replace('~', '--')}", recipe=_rel(t.recipe_path))
            sel = e["decision"] == "job"
            cand = records.ranked(
                finding_id=f["finding_id"], model_id=model["model_id"], score=float(scores[f["finding_id"]]),
                score_semantics="RANKING_SCORE", rank=rank,
                budget={"wall_time_ms": float(budget["time_s"] * 1000) if sel else 0.0,
                        "tokens": int(budget["max_tokens"]) if sel else 0,
                        "attempts": int(budget["max_tries"]) if sel else 0})
            validate_proposal("RankedCandidate", cand)
            candidates.append(cand)
            entries.append(e)
        plan = {"run_id": run_id, "pipeline": RUNNER_VERSION, "ranking_model": model["model_id"],
                "ranker": model, "top_k": top_k, "max_jobs": top_k, "budget": budget, "entries": entries}
        write_canonical(r.run_dir / "ranking" / "plan.json", plan)
        write_jsonl(r.run_dir / "ranking" / "candidates.shared.jsonl", candidates)
        return plan
    plan = r.stage("select", _select, skip=None if ranked_out else (none_note if not have else "rank stage did not finish"))

    # ---- warm-up: load the agent's model before the first job ---------------------------------
    has_jobs = bool(plan) and any(e["decision"] == "job" for e in plan["entries"])
    warm = r.stage("warmup", lambda: stages.warmup(provider), skip=None if has_jobs else "no agent job")
    if warm:
        r.get("warmup").update(warm)

    # ---- agent + verifier --------------------------------------------------------------------
    def _agent():
        store = J.JobStore(r.run_dir)
        for e in plan["entries"]:
            if e["decision"] == "job":
                store.create(job_id=e["job_id"], run_id=run_id, finding_id=e["finding_id"], case_id=e["case_id"],
                             recipe=e["recipe"], rank=e["rank"], budget=budget, max_retries=max_retries)
        stages.untested(r.run_dir, run_id, plan, ctx["targets"], r.root)
        per_job = []
        for _ in range(max_retries + 1):
            pending = [j for j in store.all() if j["state"] == J.PENDING]
            if not pending:
                break
            for job in pending:
                t0 = time.perf_counter()
                try:
                    stages.run_job(store, job["job_id"], provider, internal[job["finding_id"]], run_id=run_id,
                                   artifacts_root=r.root)
                except Exception as exc:  # noqa: BLE001 - becomes a null-verdict AttemptResult
                    _job_failed(store, job, exc)
                per_job.append({"job_id": job["job_id"], "ms": int((time.perf_counter() - t0) * 1000)})
        jobs = store.all()
        verifier_ms = sum(int(j["resources"].get("verifier_ms") or 0) for j in jobs)
        wall = sum(p["ms"] for p in per_job)
        return {"jobs": len(jobs), "per_job": per_job, "verifier_ms": verifier_ms,
                "agent_ms_excl_verifier": max(wall - verifier_ms, 0),
                "llm_calls": sum(int(j["resources"].get("llm_calls") or 0) for j in jobs),
                "tokens": sum(int(j["resources"].get("prompt_tokens") or 0)
                              + int(j["resources"].get("completion_tokens") or 0) for j in jobs)}
    agent_out = r.stage("agent", _agent, skip=None if plan else "no ranked plan")
    if agent_out:
        r.get("agent").update(agent_out)

    summary = None
    if plan is not None:
        summary = write_summary(r.run_dir, run_id, provider)
        summary["ranking_note"] = (ranker or {}).get("note") or "trained ranking score (not calibrated)"
        write_canonical(r.run_dir / "pipeline" / "summary.json", summary)

    # ---- evidence + registry -----------------------------------------------------------------
    ev = r.stage("evidence", lambda: stages.evidence(r.run_dir, registry_dir or (r.run_dir / "registry")),
                 skip=None if summary else "no pipeline summary")
    if ev:
        r.get("evidence").update(registry_ok=ev["verification"]["ok"], records=len(ev["commitments"]),
                                 problems=ev["verification"]["problems"])

    # ---- export ------------------------------------------------------------------------------
    ex = r.stage("export", lambda: stages.export(run_id, r.root), skip=None if summary else "no pipeline summary")
    attempt_checks: List[Dict[str, Any]] = []
    if ex:
        r.get("export").update(ex)
        for line in Path(ex["attempts_jsonl"]).read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            # Checked as the verifier wrote it: evidence_manifest_ref is the verifier's
            # {path, sha256, hash_algorithm, valid, errors} object (docs/interfaces.md).
            try:
                validate_proposal("AttemptResult", rec)
                attempt_checks.append({"attempt_id": rec["attempt_id"], "schema_ok": True})
            except ValueError as exc:
                attempt_checks.append({"attempt_id": rec["attempt_id"], "schema_ok": False, "error": str(exc)})

    # ---- report ------------------------------------------------------------------------------
    report = r.stage("report", lambda: write_report(r, contract, src, scan, ranker, summary, attempt_checks,
                                                    provider, top_k, int((time.perf_counter() - t_run) * 1000),
                                                    ctx.get("generation")))
    if report is None:
        return {"run_id": run_id, "stages": r.stages}
    # Add the report stage's own record and rewrite (its timing covers the first write).
    report["stages"] = [{k: v for k, v in s.items() if k != "traceback"} for s in r.stages]
    report["stage_ms"] = {s["stage"]: s["ms"] for s in r.stages}
    write_canonical(r.run_dir / "report.json", report)
    (r.run_dir / "report.md").write_text(render_markdown(report), encoding="utf-8", newline="\n")
    return report


def _outcome(row: Dict[str, Any]) -> Dict[str, Any]:
    o = row.get("outcome") or {}
    verdict, reason = o.get("verdict"), o.get("reason_code")
    if row["decision"] != "job" or o.get("execution_status") is None:
        label = "not tested (no verdict)" if row["decision"] != "job" else "unknown (no result)"
    elif o.get("label"):
        label = o["label"]
    elif verdict is None:
        label = f"unknown ({reason})"
    else:
        label = f"{verdict} / {reason}"
    return {"execution_status": o.get("execution_status"), "verdict": verdict, "reason_code": reason,
            "attempt_id": o.get("attempt_id"), "label": label}


_KIND_PHRASE = {"case": "case recipe", "variant": "variant", "fixture": "fixture", "generated": "generated recipe"}


def _generator_categories() -> set:
    """Categories the recipe generator has a template for (reentrancy, access-control)."""
    try:
        from verification.generate import TEMPLATE
        return set(TEMPLATE)
    except Exception:  # noqa: BLE001 - informational only; fall back to the known pair
        return {"reentrancy", "access-control"}


def test_status(row: Dict[str, Any], generation: Optional[Dict[str, Any]] = None) -> str:
    """One short phrase saying whether and how a finding was tested. Never a safety claim: a finding
    that is not tested or not testable is 'unknown', never 'safe' or a negative.

      tested: case recipe | variant | fixture | generated recipe (<review status>)
      not tested: ranked below top-k (NOT_SCHEDULED)
      not testable: no template for category X | UNSUPPORTED_TARGET (<generator skip reason>)
    """
    decision = row.get("decision")
    if decision == "job":
        kind = row.get("recipe_kind") or "recipe"
        phrase = _KIND_PHRASE.get(kind, kind)
        if kind == "generated":
            return f"tested: generated recipe ({row.get('review_status') or 'UNREVIEWED'})"
        return f"tested: {phrase}"
    if decision == "not_scheduled":
        return "not tested: ranked below top-k (NOT_SCHEDULED)"
    # unsupported (no approved / generated target for this source + category)
    cat = row.get("category")
    skip = ((generation or {}).get("skips") or {}).get(cat)
    if skip and skip.get("reason"):
        return f"not testable: UNSUPPORTED_TARGET ({skip['reason']})"
    if cat not in _generator_categories():
        return f"not testable: no template for category {cat}"
    return "not testable: UNSUPPORTED_TARGET"


def write_report(r: Runner, contract: Path, src, scan, ranker, summary, attempt_checks, provider, top_k: int,
                 total_ms: int, generation: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    rows = []
    for row in (summary or {}).get("rows", []):
        out_row = {"rank": row["rank"], "finding_id": row["finding_id"], "score": row["score"],
                   "category": row["category"], "scanner": row["scanner"], "check": row.get("check"),
                   "decision": row["decision"], "case_id": row.get("case_id"),
                   "recipe_kind": row.get("recipe_kind"), "review_status": row.get("review_status"),
                   "job_id": row.get("job_id"),
                   "job_state": row.get("job_state"), "tries": row.get("tries"), "note": row.get("note"),
                   "outcome": _outcome(row)}
        out_row["test_status"] = test_status(out_row, generation)
        rows.append(out_row)
    ident = None
    if provider is not None:
        try:
            ident = provider.identity()
        except Exception:  # noqa: BLE001 - informational
            ident = None
    stage_ms = {s["stage"]: s["ms"] for s in r.stages}
    report = {
        "schema": REPORT_SCHEMA, "runner": RUNNER_VERSION, "run_id": r.run_id, "written_at": _now(),
        "contract": {"path": _rel(contract), **({"source_id": src["source_id"], "solc": src["solc"],
                                                 "solc_from": src["solc_from"],
                                                 "matching_targets": src["matching_targets"]} if src else {})},
        "ranker": ranker, "top_k": top_k, "provider": ident,
        "stages": [{k: v for k, v in s.items() if k != "traceback"} for s in r.stages],
        "stage_ms": stage_ms, "total_ms_before_report": total_ms,
        "findings": len((scan or {}).get("shared", [])),
        "jobs": (summary or {}).get("jobs"),
        "generation": generation or {"generated": [], "skips": {}},
        "rows": rows,
        "attempt_result_schema": attempt_checks,
        "components": sorted(p.name for p in r.run_dir.iterdir() if p.is_dir()) if r.run_dir.is_dir() else [],
        "disclaimer": ("Scanner findings and ranking scores are predictions, not verdicts. CONFIRMED needs the "
                       "independent oracle plus two fresh replays on an accepted recipe. UNCONFIRMED is not "
                       "evidence of safety. Failed, timed-out, skipped, unsupported and not-scheduled items "
                       "carry no verdict and are not negatives."),
    }
    r.run_dir.mkdir(parents=True, exist_ok=True)
    write_canonical(r.run_dir / "report.json", report)
    (r.run_dir / "report.md").write_text(render_markdown(report), encoding="utf-8", newline="\n")
    return report


def render_markdown(rep: Dict[str, Any]) -> str:
    c = rep["contract"]
    rk = rep.get("ranker") or {}
    L = [f"# End-to-end run: {rep['run_id']}", "", f"_{rep['disclaimer']}_", "",
         f"- Contract: `{c['path']}` ({c.get('source_id')}), solc {c.get('solc')} ({c.get('solc_from')})",
         f"- Approved targets with this source sha256: "
         f"{', '.join(t['case_id'] + ' [' + str(t['review_status']) + ']' for t in c.get('matching_targets', [])) or 'none'}",
         f"- Ranker: **{rk.get('kind', 'none')}** `{rk.get('model_id')}`" + (f" ({rk['note']})" if rk.get("note") else ""),
         *([f"- Ranker manifest: `{rk['manifest']}` (model `{rk.get('model_path')}`, rule: {rk.get('selection_rule')})"]
           if rk.get("manifest") else []),
         *([f"- Model source: {(rk.get('model_source') or {}).get('source')}: {(rk.get('model_source') or {}).get('note')}"
            + (f"; registry `{rk['model_source']['registry']}` entry {rk['model_source']['registry_seq']} "
               f"`{rk['model_source']['registry_model_id']}` (sha256 {rk['model_source']['registry_entry_sha256'][:16]}..., "
               f"decision {rk['model_source']['decision']['rule_id']}: {rk['model_source']['decision']['reason']})"
               if (rk.get("model_source") or {}).get("source") == "registry" else "")]
           if rk.get("model_source") else []),
         *([f"- C2 scoring: {rk['scoring_counts']['gnn_slice']} of {rk['scoring_counts']['findings']} findings "
            f"scored from their slice graph, {rk['scoring_counts']['metadata_fallback']} by the metadata fallback"
            + (" (" + "; ".join(f"{k}: {v}" for k, v in rk['scoring_counts']['fallback_reasons'].items()) + ")"
               if rk['scoring_counts']['fallback_reasons'] else "")]
           if rk.get("scoring_counts") else []),
         f"- Top-k: {rep['top_k']}; model: {json.dumps(rep.get('provider'))}",
         f"- Findings: {rep['findings']}; jobs: {json.dumps((rep.get('jobs') or {}).get('states'))}", "",
         "## Stages", "", "| stage | status | ms | note |", "|---|---|---|---|"]
    for s in rep["stages"]:
        note = s.get("error") or s.get("note") or ""
        if s["stage"] == "agent" and s.get("status") == "ok":
            note = f"verifier {s.get('verifier_ms')} ms, agent excl. verifier {s.get('agent_ms_excl_verifier')} ms, " \
                   f"{s.get('llm_calls')} LLM calls, {s.get('tokens')} tokens"
        if s["stage"] == "scan" and s.get("status") == "ok":
            note = f"scanner {s.get('scanner_status')}; {s.get('findings')} findings" + \
                   (f"; {s.get('scanner_error')}" if s.get("scanner_error") else "")
        if s["stage"] == "warmup" and s.get("status") == "ok":
            note = s.get("note") or (f"{s.get('model')} loaded in {len(s.get('loads') or [])} request(s) "
                                     f"({', '.join(str(x.get('http', 'error')) for x in s.get('loads') or [])}); "
                                     f"unloaded {[u['model'] for u in s.get('unloaded') or []]}; "
                                     f"{(s.get('resident') or {}).get('processor', 'processor unknown')}")
        if s["stage"] == "evidence" and s.get("status") == "ok":
            note = f"registry records {s.get('records')}, verify ok={s.get('registry_ok')}"
        L.append(f"| {s['stage']} | {s['status']} | {s['ms']} | {str(note).replace('|', '/')[:300]} |")
    gen = rep.get("generation") or {}
    if gen.get("generated") or gen.get("skips"):
        L += ["", "## Generated recipes", ""]
        for g in gen.get("generated", []):
            L.append(f"- {g['category']}: `{g['gen_id']}` ({g['review_status']}), {g['changed_lines']} control lines")
        for cat, sk in (gen.get("skips") or {}).items():
            L.append(f"- {cat}: no recipe ({sk.get('reason')}: {str(sk.get('detail'))[:120]})")
    L += ["", "## Findings", "",
          "_Not tested and not testable findings are unknown, not safe. The score is a model ranking score, "
          "not a verdict; only the verdict / reason_code column is a verifier result._", "",
          "| rank | finding | scanner/check | category | model score | test status | verdict / reason_code |",
          "|---|---|---|---|---|---|---|"]
    for row in rep["rows"]:
        ts = row.get("test_status") or test_status(row, rep.get("generation"))
        o = row["outcome"]
        verdict = o["label"] if row["decision"] == "job" else "-"
        L.append(f"| {row['rank']} | `{row['finding_id']}` | {row['scanner']}/{row['check'] or '-'} | {row['category']} | "
                 f"{row['score']} | {ts} | {verdict} |")
    bad = [a for a in rep["attempt_result_schema"] if not a["schema_ok"]]
    L += ["", f"AttemptResult schema check: {len(rep['attempt_result_schema']) - len(bad)} ok, {len(bad)} failed."]
    return "\n".join(L) + "\n"


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m pipeline.run", description=__doc__.splitlines()[0])
    ap.add_argument("--contract", required=True, type=Path)
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--provider", default="ollama", choices=["ollama", "anthropic"])
    ap.add_argument("--model", default=None, help=f"default for ollama: {DEFAULT_OLLAMA_MODEL}")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--max-tries", type=int, default=DEFAULT_BUDGET["max_tries"])
    ap.add_argument("--time-s", type=float, default=DEFAULT_BUDGET["time_s"])
    ap.add_argument("--max-tokens", type=int, default=DEFAULT_BUDGET["max_tokens"])
    ap.add_argument("--solc", default=None)
    ap.add_argument("--xgb-dir", type=Path, default=None)
    ap.add_argument("--ranker", choices=list(RANKERS), default="c1",
                    help="c1: promoted C1 XGBoost (default); c2: promoted C2 slice GNN; severity: scanner severity")
    ap.add_argument("--artifacts-root", type=Path, default=None)
    ap.add_argument("--no-generate", dest="generate", action="store_false", default=True,
                    help="do not try the recipe generator for findings with no case recipe")
    return ap


def parse_args(argv=None) -> argparse.Namespace:
    a = build_parser().parse_args(argv)
    if a.model is None and a.provider == "ollama":
        a.model = DEFAULT_OLLAMA_MODEL
    return a


def main(argv=None) -> int:
    a = parse_args(argv)
    from agent.providers import make_provider
    run_id = a.run_id or "e2e-" + _dt.datetime.now().strftime("%Y%m%dT%H%M%S")
    provider = make_provider(a.provider, a.model, seed=a.seed) if a.provider == "ollama" else make_provider(a.provider, a.model)
    rep = run(a.contract, run_id=run_id, top_k=a.top_k, provider=provider, stages=RealStages(a.xgb_dir, (a.artifacts_root or DEFAULT_ARTIFACTS) / "models",
                                                                                      ranker=a.ranker),
              artifacts_root=a.artifacts_root,
              budget={"max_tries": a.max_tries, "time_s": a.time_s, "max_tokens": a.max_tokens}, solc=a.solc,
              generate=a.generate, ranker=a.ranker)
    root = a.artifacts_root or DEFAULT_ARTIFACTS
    print(render_markdown(rep) if "rows" in rep else json.dumps(rep, indent=2))
    print(f"report: {root / run_id / 'report.md'}")
    return 0 if all(s["status"] in ("ok", "skipped") for s in rep["stages"]) else 1


if __name__ == "__main__":
    sys.exit(main())
