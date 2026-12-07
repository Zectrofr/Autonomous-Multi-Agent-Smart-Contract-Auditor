"""P3.3 report, local registry commitment and verification.

    python -m agent.report build  --run-id <id>    report/report.json + report.md
    python -m agent.report commit --run-id <id>    commit tested entries to the local AuditRegistry
    python -m agent.report verify --run-id <id>    re-check files, report and registry (exit 1 on mismatch)

The report keeps the two kinds of statement apart:
  prediction  the heuristic ordering score and the scanner's claim (never a verdict)
  verdict     what the independent verifier established for one scoped attempt
Registry receipts go in report/commitments.json, a separate publication
envelope, so the report hash does not depend on its own commitment.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence.canonical import canonical_sha256, sha256_file, write_canonical
from evidence.validate import validate
from verification.attempt import DEFAULT_ARTIFACTS
from verification.recipe import REPO_ROOT

REPORT_SCHEMA = "amasca.report/v1"
DISCLAIMER = ("Predictions are heuristic ordering scores and scanner claims; they are not verdicts. "
              "A verdict covers one property, one fixture environment and one actor model. CONFIRMED means "
              "the trusted oracle saw the property violated and two fresh replays agreed. UNCONFIRMED means "
              "no violation was established by the attempts made; it is not evidence of safety. Findings "
              "that were not tested carry no verdict.")


def _read(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _abs(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else REPO_ROOT / p


def target_scope(finding: Dict[str, Any], manifest: Dict[str, Any], attempt_dir: Path) -> Dict[str, Any]:
    scope = (manifest.get("decision") or {}).get("scope") or {}
    build = attempt_dir / "build" / "target.json"
    runtime = _read(build)["runtime_bytecode_sha256"] if build.is_file() else None
    return {"source_id": finding["source_id"], "runtime_code_sha256": runtime,
            "property_id": scope.get("property_id"), "environment_id": scope.get("environment_id"),
            "actor_model_sha256": scope.get("actor_model_sha256")}


PENDING_REVIEW = "replays violated, pending review"


def outcome_label(v: Dict[str, Any]) -> str:
    """What the report shows. An UNREVIEWED recipe cannot confirm: when its replays all showed the
    violation the outcome is "replays violated, pending review", never CONFIRMED."""
    if v.get("verdict") == "UNCONFIRMED" and v.get("reason_code") == "EVIDENCE_INCOMPLETE"             and v.get("recipe_reviewed") is False and v.get("replays_violated") and all(v["replays_violated"]):
        return PENDING_REVIEW
    if v.get("verdict"):
        return f"{v['verdict']} / {v['reason_code']}"
    return f"no verdict ({v.get('execution_status')} / {v.get('reason_code')})"


def entry_hash(entry: Dict[str, Any]) -> str:
    return canonical_sha256(entry)


def build_report(run_dir: Path) -> Dict[str, Any]:
    summary = _read(run_dir / "pipeline" / "summary.json")
    findings = {f["finding_id"]: f for f in _read(run_dir / "scan" / "findings.json")}
    jobs_dir = run_dir / "jobs"
    entries: List[Dict[str, Any]] = []
    for row in summary["rows"]:
        f = findings[row["finding_id"]]
        entry: Dict[str, Any] = {
            "finding_id": row["finding_id"],
            "finding": {"location": f["location"], "category": f["category"], "scanner": f["scanner"],
                        "source_id": f["source_id"]},
            "prediction": {"kind": "heuristic ordering (not a verdict)", "model_id": summary["ranking_model"],
                           "score": row["score"], "rank": row["rank"]},
            "testing": {"decision": row["decision"], "note": row.get("note"), "case_id": row.get("case_id")},
            "verdict": None, "evidence": None, "target": None,
        }
        out = row.get("outcome") or {}
        entry["verdict"] = {"execution_status": out.get("execution_status"), "verdict": out.get("verdict"),
                            "reason_code": out.get("reason_code"), "attempt_id": out.get("attempt_id")}
        if row["decision"] == "job" and out.get("result_path"):
            job = _read(jobs_dir / f"{row['job_id']}.json")
            mpath = _abs(out["result_path"])
            manifest = _read(mpath)
            adir = mpath.parent
            gen = manifest.get("generator") or {}
            entry["testing"].update(
                job_id=row["job_id"], job_state=job["state"], tries=len(job["tries"]),
                attempt_ids=[t["attempt_id"] for t in job["tries"]],
                try_outcomes=[f"{t['execution_status']}/{t['verdict']}/{t['reason_code']}" for t in job["tries"]],
                model={k: gen.get(k) for k in ("provider", "model_id", "model_version", "prompt_template",
                                               "token_count_method")},
                resources=job["resources"])
            result = _read(adir / "attempt_result.json")
            entry["verdict"].update(oracle_id=result["oracle_id"], environment_id=result["environment_id"])
            entry["evidence"] = {
                "manifest": mpath.resolve().relative_to(run_dir.resolve()).as_posix(),
                "manifest_sha256": "sha256:" + sha256_file(mpath),
                "manifest_valid_at_build": not validate(adir),
                "replay_command": manifest.get("replay_command"),
                "validate_command": manifest.get("validate_command"),
                "explanation": (manifest.get("decision") or {}).get("explanation"),
            }
            scope = target_scope(f, manifest, adir)
            entry["target"] = {"scope": scope, "target_id": "sha256:" + canonical_sha256(scope)}
            dscope = (manifest.get("decision") or {}).get("scope") or {}
            replays = [b.get("violated") for b in (manifest.get("routes") or {}).get("B") or []]
            entry["verdict"]["recipe_reviewed"] = dscope.get("recipe_reviewed", True)
            entry["verdict"]["replays_violated"] = replays
        entry["verdict"]["outcome"] = outcome_label(entry["verdict"])
        entries.append(entry)
    counts: Dict[str, int] = {}
    for e in entries:
        v = e["verdict"]
        key = v["outcome"]
        counts[key] = counts.get(key, 0) + 1
    report = {"schema": REPORT_SCHEMA, "run_id": summary["run_id"], "pipeline": summary["pipeline"],
              "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
              "disclaimer": DISCLAIMER,
              "ranking": {"model_id": summary["ranking_model"], "semantics": summary["ranking_note"]},
              "provider": summary.get("provider"), "counts": counts, "jobs": summary["jobs"],
              "entries": entries}
    write_canonical(run_dir / "report" / "report.json", report)
    (run_dir / "report" / "report.md").write_text(render_markdown(report), encoding="utf-8", newline="\n")
    return report


def render_markdown(report: Dict[str, Any]) -> str:
    L = [f"# AMASCA run report: {report['run_id']}", "", f"_{report['disclaimer']}_", "",
         f"- Ranking: `{report['ranking']['model_id']}` ({report['ranking']['semantics']})",
         f"- Model: {json.dumps(report.get('provider'))}",
         f"- Counts: {json.dumps(report['counts'])}",
         f"- Jobs: {json.dumps(report['jobs']['states'])}; resources {json.dumps(report['jobs']['resources'])}", "",
         "| rank | finding | scanner (prediction) | score | tested | verdict | reason | tries | outcome |",
         "|---|---|---|---|---|---|---|---|---|"]
    for e in report["entries"]:
        loc = e["finding"]["location"]
        sc = e["finding"]["scanner"]
        v = e["verdict"]
        t = e["testing"]
        L.append(f"| {e['prediction']['rank']} | {loc.get('contract')}.{loc.get('function')} "
                 f"({e['finding']['category']}) | {sc.get('name')}/{sc.get('check') or '-'} | "
                 f"{e['prediction']['score']} | {t['decision']} | {v['verdict'] or '-'} | "
                 f"{v['reason_code'] or '-'} | {t.get('tries', 0)} | {v['outcome']} |")
    L += ["", "## Evidence for tested findings", ""]
    for e in report["entries"]:
        if not e["evidence"]:
            continue
        ev = e["evidence"]
        L += [f"### {e['finding_id']} → {e['verdict']['outcome']}",
              f"- attempt `{e['verdict']['attempt_id']}`, oracle `{e['verdict'].get('oracle_id')}`",
              f"- manifest `{ev['manifest']}` {ev['manifest_sha256']} (valid at build: {ev['manifest_valid_at_build']})",
              f"- target id `{e['target']['target_id']}`",
              f"- model {json.dumps(e['testing'].get('model'))}, tries {e['testing'].get('try_outcomes')}",
              f"- replay: `{ev['replay_command']}`", f"- explanation: {ev['explanation']}", ""]
    return "\n".join(L) + "\n"


def commit_report(run_dir: Path, registry_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    from contracts.registry import LocalRegistry
    report = _read(run_dir / "report" / "report.json")
    out_path = run_dir / "report" / "commitments.json"
    done = {c["finding_id"]: c for c in _read(out_path)} if out_path.is_file() else {}
    commitments = list(done.values())
    with LocalRegistry(registry_dir) as reg:
        for e in report["entries"]:
            if not e["evidence"] or e["finding_id"] in done:
                continue
            rh = "sha256:" + entry_hash(e)
            rid, tx = reg.commit(target_id=e["target"]["target_id"],
                                 runtime_code_hash="sha256:" + (e["target"]["scope"]["runtime_code_sha256"] or "0" * 64),
                                 manifest_hash=e["evidence"]["manifest_sha256"], report_hash=rh,
                                 verdict=e["verdict"]["verdict"])
            commitments.append({"finding_id": e["finding_id"], "record_id": rid, "report_hash": rh,
                                "manifest_sha256": e["evidence"]["manifest_sha256"],
                                "target_id": e["target"]["target_id"], "registry": reg.info["address"],
                                "issuer": reg.issuer, **tx})
            write_canonical(out_path, commitments)       # after every commit: a crash loses nothing
    write_canonical(out_path, commitments)
    return commitments


def verify_run(run_dir: Path, registry_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Re-derive every hash from the files and compare with the report and the registry."""
    from contracts.registry import LocalRegistry
    problems: List[str] = []
    checked: List[Dict[str, Any]] = []
    report = _read(run_dir / "report" / "report.json")
    by_id = {e["finding_id"]: e for e in report["entries"]}
    cpath = run_dir / "report" / "commitments.json"
    commitments = _read(cpath) if cpath.is_file() else []
    if not commitments:
        problems.append("no registry commitments for this run")
    with LocalRegistry(registry_dir) as reg:
        for c in commitments:
            fid = c["finding_id"]
            e = by_id.get(fid)
            status = {"finding_id": fid, "record_id": c["record_id"]}
            if e is None:
                problems.append(f"{fid}: committed but missing from report.json")
                continue
            rh = "sha256:" + entry_hash(e)
            mpath = run_dir / e["evidence"]["manifest"]
            mh = "sha256:" + sha256_file(mpath) if mpath.is_file() else None
            rec = reg.get(c["record_id"])
            if rh != rec["report_hash"]:
                problems.append(f"{fid}: report entry hash {rh} != registry {rec['report_hash']}")
            if mh is None:
                problems.append(f"{fid}: manifest file missing ({mpath})")
            elif mh != rec["manifest_hash"] or mh != e["evidence"]["manifest_sha256"]:
                problems.append(f"{fid}: manifest hash {mh} != registry {rec['manifest_hash']}")
            if rec["target_id"] != e["target"]["target_id"]:
                problems.append(f"{fid}: target id differs from registry")
            if rec["verdict"] != e["verdict"]["verdict"]:
                problems.append(f"{fid}: verdict differs from registry")
            if rec["issuer"].lower() != reg.issuer:
                problems.append(f"{fid}: record issued by an unexpected account")
            errs = validate(mpath.parent) if mpath.is_file() else ["manifest missing"]
            if e["evidence"]["manifest_valid_at_build"] and errs:
                problems.append(f"{fid}: evidence bundle no longer validates: {errs[:3]}")
            status.update(superseded_by=rec["superseded_by"], revoked=rec["revoked"],
                          bundle_valid=not errs)
            checked.append(status)
    result = {"run_id": report["run_id"], "ok": not problems, "problems": problems, "records": checked}
    write_canonical(run_dir / "report" / "verification.json", result)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m agent.report")
    ap.add_argument("cmd", choices=["build", "commit", "verify"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--artifacts-root", type=Path, default=None)
    ap.add_argument("--registry-dir", type=Path, default=None)
    a = ap.parse_args(argv)
    run_dir = (a.artifacts_root or DEFAULT_ARTIFACTS) / a.run_id
    if a.cmd == "build":
        r = build_report(run_dir)
        print(f"report: {run_dir / 'report' / 'report.md'}  counts={json.dumps(r['counts'])}")
        return 0
    if a.cmd == "commit":
        for c in commit_report(run_dir, a.registry_dir):
            print(f"record {c['record_id']}: {c['finding_id']} supersedes={c['supersedes']} tx={c['tx']}")
        return 0
    res = verify_run(run_dir, a.registry_dir)
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
