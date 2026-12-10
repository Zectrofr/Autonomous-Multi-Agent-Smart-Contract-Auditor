"""Automated case validation (policy automated-validation-v1).

Replaces a person's sign-off on a case recipe. The reviewer is recorded as "automated-validation-v1", the
status as AUTO_VALIDATED (never REVIEWED, never a person's name). A base case qualifies only if ALL hold:

  1. legitimate:  the legitimate-behaviour check passed on both faulty and patched (case manifest);
  2. faulty:      faulty + reference trigger has a valid manifest and every route B replay violated;
  3. patched:     patched + reference trigger gave UNCONFIRMED / NO_VIOLATION_ESTABLISHED;
  4. small patch: faulty.sol -> patched.sol changes at most MAX_PATCH_CHANGED_LINES lines;
  5. seeds:       in each of the SEED_RUNS agent runs, the faulty job's strongest try showed every fresh
                  replay violated, and no patched job of the case had a replay violation.

Joins are by finding_id plus the sha256 of the source and recipe recorded in each attempt manifest's trusted
set, compared with the files on disk; never by filename or contract name. A check that cannot be read
(missing run, missing manifest, changed source) fails the case: unknown is never a pass.

    python -m verification.auto_validate check            # report only, writes nothing
    python -m verification.auto_validate apply            # mark qualifying cases AUTO_VALIDATED, pin variants
    python -m verification.auto_validate rerun --run-id ID   # reference trigger on validated cases + variants

After `apply` (it re-renders the recipes of the cases it marks), run `python -m verification.lock --write`.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import difflib
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence.canonical import write_canonical

from .cases import CASES, REFERENCES, VARIANTS, case_dirs, load_case, render
from .recipe import AUTO_VALIDATOR, REPO_ROOT, review_accepted

POLICY = AUTO_VALIDATOR
MAX_PATCH_CHANGED_LINES = 10
SEED_RUNS = ("demo-p5-fix-14b", "demo-p5-seed2-14b", "demo-p5-seed3-14b")
CASE_MANIFEST = CASES / "manifest.json"
ARTIFACTS = REPO_ROOT / "artifacts"
RESULT = CASES / "auto_validation.json"
CRITERIA = ("legitimate_both", "faulty_replays_violated", "patched_no_violation", "small_patch", "all_seeds")


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _read(p: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def patch_changed_lines(case_dir: Path) -> int:
    a = (case_dir / "faulty.sol").read_text(encoding="utf-8").splitlines()
    b = (case_dir / "patched.sol").read_text(encoding="utf-8").splitlines()
    return sum(1 for ln in difflib.unified_diff(a, b, lineterm="", n=0)
               if ln[:1] in "+-" and not ln.startswith(("+++", "---")))


def _covers(manifest: Dict[str, Any], files: Dict[str, str]) -> Optional[str]:
    """None if the manifest's trusted set records exactly these repo-relative files with these sha256."""
    recorded = {e.get("path"): e.get("sha256") for e in (manifest.get("trusted_set") or {}).get("entries", [])}
    for path, sha in files.items():
        if recorded.get(path) != sha:
            return f"{path}: run used sha256 {str(recorded.get(path))[:12]}, file on disk is {sha[:12]}"
    return None


def _case_files(case_dir: Path, side: str) -> Dict[str, str]:
    rel = case_dir.relative_to(REPO_ROOT).as_posix()
    return {f"{rel}/{side}.sol": _sha(case_dir / f"{side}.sol"),
            f"{rel}/recipe.{side}.json": _sha(case_dir / f"recipe.{side}.json")}


def _attempt_manifest(path: Optional[str]) -> Optional[Dict[str, Any]]:
    if not path:
        return None
    p = Path(path)
    return _read(p if p.is_absolute() else REPO_ROOT / p)


def _reference_checks(case: Dict[str, Any], case_dir: Path, entry: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    out = {k: {"pass": False, "detail": "no entry in the case manifest"} for k in CRITERIA[:3]}
    if not entry:
        return out
    legit = entry.get("legitimate") or {}
    ok = all((legit.get(v) or {}).get("passed") is True for v in VARIANTS)
    out["legitimate_both"] = {"pass": ok, "detail": {v: (legit.get(v) or {}).get("passed") for v in VARIANTS}}
    ro = entry.get("reference_outcome") or {}
    for side, key in (("faulty", "faulty_replays_violated"), ("patched", "patched_no_violation")):
        o = ro.get(side) or {}
        m = _attempt_manifest(o.get("manifest"))
        stale = _covers(m, _case_files(case_dir, side)) if m else "attempt manifest not readable"
        if side == "faulty":
            rv = o.get("replays_violated")
            ok = bool(o.get("manifest_valid") and rv and all(rv))
            detail = {"verdict": o.get("verdict"), "reason_code": o.get("reason_code"),
                      "manifest_valid": o.get("manifest_valid"), "replays_violated": rv}
        else:
            ok = (o.get("verdict"), o.get("reason_code")) == ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED")
            detail = {"verdict": o.get("verdict"), "reason_code": o.get("reason_code")}
        detail["attempt_id"] = o.get("attempt_id")
        if stale:
            ok, detail["stale"] = False, stale
        out[key] = {"pass": ok, "detail": detail}
    return out


def _job_covers(job: Dict[str, Any], run_dir: Path, files: Dict[str, str]) -> bool:
    """A job belongs to a case side when one of its attempt manifests covers that side's source and recipe
    sha256. A scanner finding can outrank the case's seed finding on the same source and category and take the
    job under its own finding_id; this joins such jobs by content, never by name."""
    for t in job.get("tries") or []:
        m = _read(run_dir / "verification" / t["attempt_id"] / "manifest.json")
        if m and _covers(m, files) is None:
            return True
    return False


def _seed_check(case: Dict[str, Any], case_dir: Path, runs: List[str], root: Path) -> Dict[str, Any]:
    from agent.outcome import PENDING_REVIEW, pick_outcome, strength, try_label
    per_run: Dict[str, Any] = {}
    for run_id in runs:
        run_dir = root / run_id
        if not (run_dir / "jobs").is_dir():
            per_run[run_id] = {"pass": False, "detail": "run not found"}
            continue
        res: Dict[str, Any] = {}
        all_jobs = [j for j in (_read(p) for p in sorted((run_dir / "jobs").glob("*.json"))) if j]
        for side in VARIANTS:
            fid = f"case:{case['class']}:{case['case_id']}:{side}"
            files = _case_files(case_dir, side)
            jobs = [j for j in all_jobs if j.get("finding_id") == fid or _job_covers(j, run_dir, files)]
            violated, why = False, "no job"
            for j in jobs:
                tries = j.get("tries") or []
                mans = [_read(run_dir / "verification" / t["attempt_id"] / "manifest.json") or {} for t in tries]
                labels = [try_label(_read(run_dir / "verification" / t["attempt_id"] / "attempt_result.json") or t, m)
                          for t, m in zip(tries, mans)]
                best = pick_outcome(tries, labels)
                if best is None:
                    why = "no try recorded"
                    continue
                i = tries.index(best)
                lab = labels[i]
                stale = _covers(mans[i], files)
                if (lab == PENDING_REVIEW or strength(lab) == 3) and not stale:
                    violated, why = True, f"{best['attempt_id']}: {lab}"
                else:
                    why = f"{best['attempt_id']}: {lab}" + (f" (stale: {stale})" if stale else "")
            res[side] = {"replays_violated": violated, "detail": why}
        ok = res["faulty"]["replays_violated"] and not res["patched"]["replays_violated"]
        per_run[run_id] = {"pass": ok, **res}
    return {"pass": bool(runs) and all(r["pass"] for r in per_run.values()), "detail": per_run}


def check(runs: List[str] = list(SEED_RUNS), artifacts_root: Path = ARTIFACTS,
          case_manifest: Path = CASE_MANIFEST) -> Dict[str, Any]:
    m = _read(case_manifest) or {}
    by_id = {c["case_id"]: c for c in m.get("cases", [])}
    cases = []
    for d in case_dirs():
        case = load_case(d)
        crit = _reference_checks(case, d, by_id.get(case["case_id"]))
        n = patch_changed_lines(d)
        crit["small_patch"] = {"pass": 0 < n <= MAX_PATCH_CHANGED_LINES,
                               "detail": f"{n} changed lines (limit {MAX_PATCH_CHANGED_LINES})"}
        crit["all_seeds"] = _seed_check(case, d, list(runs), Path(artifacts_root))
        cases.append({"case_id": case["case_id"], "class": case["class"],
                      "current_status": case["review"].get("status"),
                      "qualifies": all(crit[k]["pass"] for k in CRITERIA),
                      "failed": [k for k in CRITERIA if not crit[k]["pass"]], "criteria": crit})
    return {"schema": "amasca.auto-validation/v1", "policy": POLICY,
            "note": "automated validation, not a manual review",
            "checked_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
            "case_manifest_run": m.get("run_id"), "seed_runs": list(runs),
            "max_patch_changed_lines": MAX_PATCH_CHANGED_LINES,
            "qualifying": [c["case_id"] for c in cases if c["qualifies"]], "cases": cases}


def apply(report: Dict[str, Any], cases_dir: Path = CASES) -> Dict[str, Any]:
    """Mark every qualifying, not yet accepted case AUTO_VALIDATED and pin its variants."""
    from .variants import pin_variants
    pins = {}
    for c in report["cases"]:
        if not c["qualifies"]:
            continue
        path = Path(cases_dir) / c["case_id"] / "case.json"
        case = load_case(path.parent)
        if review_accepted(case["review"]):
            continue    # never overwrite a person's review or an earlier validation
        case["review"] = {
            "status": "AUTO_VALIDATED", "reviewer": AUTO_VALIDATOR,
            "date": _dt.date.today().isoformat(),
            "checked": [f"automated: {k}" for k in CRITERIA],
            "note": (f"automated validation, not a manual review; case manifest run {report['case_manifest_run']}, "
                     f"seed runs {', '.join(report['seed_runs'])}"),
        }
        write_canonical(path, case)
        for v in VARIANTS:
            write_canonical(path.parent / f"recipe.{v}.json", render(case, v))
        pins[c["case_id"]] = None
    for cid in pins:
        pins[cid] = pin_variants(cid, cases_dir)
    return pins


def rerun(run_id: str, artifacts_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Reference trigger on every AUTO_VALIDATED base recipe and its pinned variant recipes."""
    from .attempt import run_attempt
    rows = []
    for d in case_dirs():
        case = load_case(d)
        if case["review"].get("status") != "AUTO_VALIDATED":
            continue
        ref = REFERENCES / f"{case['case_id']}.json"
        targets = [("base", d)] + [(vj.parent.name, vj.parent) for vj in sorted((d / "variants").glob("*/variant.json"))
                                   if (_read(vj) or {}).get("pinned_via")]
        for name, tdir in targets:
            for side in VARIANTS:
                tag = "" if name == "base" else f"~{name}"
                r = run_attempt(tdir / f"recipe.{side}.json", ref, run_id, artifacts_root=artifacts_root,
                                finding_id=f"case:{case['class']}:{case['case_id']}{tag}:{side}")
                rows.append({"case_id": case["case_id"], "target": name, "side": side, "verdict": r["verdict"],
                             "reason_code": r["reason_code"], "execution_status": r["execution_status"],
                             "attempt_id": r["attempt_id"]})
                print(f"{case['case_id']:30s} {name:5s} {side:8s} {r['verdict']} / {r['reason_code']}", flush=True)
    return rows


def main(argv: List[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m verification.auto_validate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "apply"):
        sp = sub.add_parser(name)
        sp.add_argument("--seed-runs", default=",".join(SEED_RUNS),
                        help="comma-separated agent run ids used for the all_seeds criterion")
    rr = sub.add_parser("rerun")
    rr.add_argument("--run-id", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "rerun":
        rows = rerun(a.run_id)
        out = ARTIFACTS / a.run_id / "auto_validation" / "rerun.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        write_canonical(out, {"run_id": a.run_id, "policy": POLICY, "attempts": rows})
        print(out.relative_to(REPO_ROOT).as_posix())
        return 0
    report = check(runs=[r for r in a.seed_runs.split(",") if r])
    for c in report["cases"]:
        print(f"{c['case_id']:32s} {'QUALIFIES' if c['qualifies'] else 'no':9s} failed: {','.join(c['failed']) or '-'}")
    if a.cmd == "apply":
        prior = _read(RESULT) or {}
        report["applied"] = apply(report)
        # cumulative: cases validated by earlier applies (other seed runs) stay AUTO_VALIDATED
        report["validated"] = sorted(load_case(d)["case_id"] for d in case_dirs()
                                     if load_case(d)["review"].get("status") == "AUTO_VALIDATED")
        report["validated_earlier"] = {c: {"seed_runs": prior.get("seed_runs"),
                                           "case_manifest_run": prior.get("case_manifest_run")}
                                       for c in report["validated"] if c not in report["qualifying"]}
        if not report["applied"] and prior:
            print("nothing new qualifies; the existing record is kept:", RESULT.name)
            return 0
        write_canonical(RESULT, report)
        print(json.dumps(report["applied"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
