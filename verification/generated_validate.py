"""Automated acceptance of generated recipes (policy automated-validation-v2).

A generated recipe (verification.generate, kind "generated") is accepted only if ALL of the following hold.
The reviewer is recorded as "automated-validation-v2", the status AUTO_VALIDATED (never REVIEWED, never a
person's name). Policy automated-validation-v1 (case recipes) is unchanged; this validator only ever touches
generated recipes.

  (a) legitimate: the template's legitimate-behaviour check passes on BOTH the original and the control source;
  (b) original violated: the agent's violating check sequence gives every fresh route B replay violated on the
      original (valid evidence manifest);
  (c) control clean: the SAME sequence replayed on the control gives no violation
      (UNCONFIRMED / NO_VIOLATION_ESTABLISHED, valid manifest);
  (d) small patch: the control patch changes 1..MAX_PATCH_CHANGED_LINES lines (> 0);
  (e) reproducible: (b) and (c) hold in each of >= 2 independent agent seed runs.

Joins: by the recipe / source sha256 recorded in each attempt manifest's trusted set, compared with the files
on disk (never by filename or contract name). Anything that cannot be read (missing run, missing manifest,
changed file) fails the criterion: unknown is never a pass.

After acceptance the original recipe is marked AUTO_VALIDATED and lock-pinned (python -m verification.lock
--write). The confirm step then replays one accepted violating sequence on the PINNED original recipe through
the normal verifier path (run_attempt), so the CONFIRMED attempt comes from the oracle plus two fresh replays on
a pinned recipe. That attempt feeds evidence.labels.

    python -m verification.generated_validate accept --gen-dir artifacts/generated/gen-... \
        --seed-runs RUN1 RUN2 [--run-id CONFIRM_RUN] [--artifacts-root DIR]
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence.canonical import sha256_file, write_canonical

from .recipe import AUTO_VALIDATOR_V2, REPO_ROOT, load_recipe, review_accepted

POLICY = AUTO_VALIDATOR_V2
UNKNOWN_SOURCE = "unknown"
MAX_PATCH_CHANGED_LINES = 10
MIN_SEED_RUNS = 2
CRITERIA = ("legitimate_both", "original_violated", "control_clean", "small_patch", "reproducible_seeds")
DEFAULT_ARTIFACTS = REPO_ROOT / "artifacts"


def _read(p: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _rel(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return Path(path).resolve().as_posix()


def _join(manifest: Optional[Dict[str, Any]], files: Dict[str, set]) -> Optional[str]:
    """None if the manifest's trusted set records each repo-relative file at one of the accepted sha256 values
    (the join by sha256, never by name); otherwise the reason. A missing manifest fails."""
    if not manifest:
        return "evidence manifest missing"
    recorded = {e.get("path"): e.get("sha256") for e in (manifest.get("trusted_set") or {}).get("entries", [])}
    for path, shas in files.items():
        if recorded.get(path) not in shas:
            return f"{path}: run used sha256 {str(recorded.get(path))[:12]}, expected {sorted(s[:12] for s in shas)}"
    return None


def _recipe_shas(recipe_path: Path) -> set:
    """The recipe's current sha256 plus the pre-acceptance one recorded by mark_accepted (seed runs ran on the
    UNREVIEWED recipe; acceptance only rewrites its review block)."""
    out = {sha256_file(recipe_path)}
    pre = ((_read(recipe_path) or {}).get("review") or {}).get("pre_acceptance_sha256")
    if pre:
        out.add(pre)
    return out


def _manifest_replays_violated(manifest: Dict[str, Any]) -> Optional[List[bool]]:
    b = (manifest.get("routes") or {}).get("B") or []
    return [r.get("violated") for r in b] or None


def find_violating_sequence(run_dir: Path, original_recipe_rel: str) -> Dict[str, Any]:
    """In one agent seed run, the strongest try of the job for the original recipe whose fresh replays all
    showed the violation. Returns {found, violated, proposal, attempt_id, replays, detail}."""
    from agent import jobs as J
    from agent.outcome import PENDING_REVIEW, pick_outcome, strength, try_label
    out: Dict[str, Any] = {"found": False, "violated": False, "proposal": None, "attempt_id": None,
                           "replays": None, "detail": "no job for the original recipe"}
    jobs_dir = run_dir / "jobs"
    if not jobs_dir.is_dir():
        out["detail"] = f"run {run_dir.name} has no jobs directory"
        return out
    jobs = [j for j in (_read(p) for p in sorted(jobs_dir.glob("*.json"))) if j]
    want = Path(original_recipe_rel).as_posix()
    jobs = [j for j in jobs if Path(j.get("recipe", "")).as_posix() == want]
    if not jobs:
        return out
    out["found"] = True
    for job in jobs:
        tries = job.get("tries") or []
        mans = [_read(run_dir / "verification" / t["attempt_id"] / "manifest.json") or {} for t in tries]
        labels = [try_label(_read(run_dir / "verification" / t["attempt_id"] / "attempt_result.json") or t, m)
                  for t, m in zip(tries, mans)]
        best = pick_outcome(tries, labels)
        if best is None:
            out["detail"] = "no try recorded"
            continue
        i = tries.index(best)
        man = mans[i]
        replays = _manifest_replays_violated(man)
        out.update(attempt_id=best["attempt_id"], replays=replays)
        if (labels[i] == PENDING_REVIEW or strength(labels[i]) == 3) and replays and all(replays):
            prop = run_dir / "agent" / job["job_id"] / f"t{best['n']}" / "proposal" / "proposal.json"
            if prop.is_file():
                out.update(violated=True, proposal=_rel(prop),
                           detail=f"{best['attempt_id']}: {labels[i]}, replays {replays}")
                return out
            out["detail"] = f"{best['attempt_id']} violated but proposal.json missing"
        else:
            out["detail"] = f"{best['attempt_id']}: {labels[i]}, replays {replays}"
    return out


def _control_replay(control_recipe: Path, proposal_rel: str, run_id: str, artifacts_root: Path,
                    category: str, gen_id: str) -> Dict[str, Any]:
    from .attempt import run_attempt
    r = run_attempt(control_recipe, REPO_ROOT / proposal_rel, run_id, artifacts_root=artifacts_root,
                    finding_id=f"gen:{category}:{gen_id}:control")
    ref = r["evidence_manifest_ref"] or {}
    clean = (r["verdict"], r["reason_code"]) == ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED") and bool(ref.get("valid"))
    mp = ref.get("path")
    man = _read(Path(mp) if mp and Path(mp).is_absolute() else REPO_ROOT / str(mp)) if mp else None
    control_src = Path(control_recipe).parent / "control.sol"
    join = _join(man, {_rel(control_src): {sha256_file(control_src)},
                       _rel(control_recipe): {sha256_file(control_recipe)}})
    return {"verdict": r["verdict"], "reason_code": r["reason_code"], "manifest_valid": bool(ref.get("valid")),
            "attempt_id": r["attempt_id"], "join": join or "ok", "clean": clean and join is None}


def check(gen_dir: Path, seed_runs: List[Path], *, artifacts_root: Path = DEFAULT_ARTIFACTS,
          control_run_id: Optional[str] = None) -> Dict[str, Any]:
    """Evaluate the five criteria for one generated recipe. Writes nothing to the recipe."""
    from .legitimate import run_legitimate
    gen_dir = Path(gen_dir)
    recipe_path = gen_dir / "recipe.json"
    control_path = gen_dir / "recipe.control.json"
    recipe = load_recipe(recipe_path)
    gen = recipe.data["generation"]
    gen_id = gen_dir.name
    category = gen["corpus"]["category"]
    crit: Dict[str, Any] = {}

    # (a) legitimate on both
    legit = {}
    ok_legit = True
    for label, rp in (("original", recipe_path), ("control", control_path)):
        try:
            res = run_legitimate(rp)
            legit[label] = {"passed": res["passed"], "failed": [c["check"] for c in res["checks"] if not c["passed"]]}
        except Exception as exc:  # noqa: BLE001
            legit[label] = {"passed": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        ok_legit = ok_legit and legit[label]["passed"]
    crit["legitimate_both"] = {"pass": ok_legit, "detail": legit}

    # (d) small patch
    changed = int(gen["control"]["changed_lines"])
    crit["small_patch"] = {"pass": 0 < changed <= MAX_PATCH_CHANGED_LINES,
                           "detail": f"{changed} changed lines (limit {MAX_PATCH_CHANGED_LINES})"}

    # (b)/(c)/(e) per seed run
    control_run_id = control_run_id or f"genval-{gen_id}-control"
    per_seed = {}
    recipe_rel = _rel(recipe_path)
    original_src = gen_dir / "original.sol"
    orig_files = {_rel(original_src): {sha256_file(original_src)}, recipe_rel: _recipe_shas(recipe_path)}
    for k, run_dir in enumerate(seed_runs):
        run_dir = Path(run_dir)
        sv = find_violating_sequence(run_dir, recipe_rel)
        if sv["violated"]:
            join = _join(_read(run_dir / "verification" / str(sv["attempt_id"]) / "manifest.json"), orig_files)
            if join:
                sv.update(violated=False, detail=f"sha256 join failed: {join}")
        row: Dict[str, Any] = {"run": run_dir.name, "original_violated": sv["violated"],
                               "original_detail": sv["detail"], "proposal": sv["proposal"]}
        if sv["violated"]:
            cr = _control_replay(control_path, sv["proposal"], f"{control_run_id}-s{k}", artifacts_root,
                                 category, gen_id)
            row["control"] = cr
            row["control_clean"] = cr["clean"]
        else:
            row["control"] = None
            row["control_clean"] = False
        row["pass"] = bool(row["original_violated"] and row["control_clean"])
        per_seed[run_dir.name] = row

    enough = len(seed_runs) >= MIN_SEED_RUNS
    all_pass = enough and all(r["pass"] for r in per_seed.values())
    crit["original_violated"] = {"pass": all(r["original_violated"] for r in per_seed.values()) and enough,
                                 "detail": {k: v["original_detail"] for k, v in per_seed.items()}}
    crit["control_clean"] = {"pass": all(r["control_clean"] for r in per_seed.values()) and enough,
                             "detail": {k: v["control"] for k, v in per_seed.items()}}
    crit["reproducible_seeds"] = {"pass": all_pass,
                                  "detail": {"seed_runs": len(seed_runs), "min": MIN_SEED_RUNS,
                                             "per_seed": {k: v["pass"] for k, v in per_seed.items()}}}
    qualifies = all(crit[c]["pass"] for c in CRITERIA)
    return {"schema": "amasca.generated-validation/v1", "policy": POLICY, "gen_id": gen_id, "category": category,
            "checked_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
            "qualifies": qualifies, "failed": [c for c in CRITERIA if not crit[c]["pass"]],
            "criteria": crit, "per_seed": per_seed, "accepted_proposal": next(
                (r["proposal"] for r in per_seed.values() if r["pass"]), None)}


def mark_accepted(gen_dir: Path, report: Dict[str, Any]) -> None:
    """Write status AUTO_VALIDATED (reviewer automated-validation-v2) on the original recipe."""
    recipe_path = Path(gen_dir) / "recipe.json"
    data = _read(recipe_path)
    if data is None:
        raise ValueError(f"cannot read {recipe_path}")
    pre = ((data.get("review") or {}).get("pre_acceptance_sha256")) or sha256_file(recipe_path)
    data["review"] = {"status": "AUTO_VALIDATED", "reviewer": AUTO_VALIDATOR_V2, "pre_acceptance_sha256": pre,
                      "date": _dt.date.today().isoformat(),
                      "checked": [f"automated: {c}" for c in CRITERIA],
                      "note": f"automated validation (policy {POLICY}), not a manual review; "
                              f"seed runs {sorted(report['per_seed'])}"}
    write_canonical(recipe_path, data)
    load_recipe(recipe_path)   # must still validate, and now review_accepted() is True


def confirm(gen_dir: Path, proposal_rel: str, run_id: str, artifacts_root: Path) -> Dict[str, Any]:
    """Replay the accepted violating sequence on the PINNED original recipe. Expects CONFIRMED. The attempt
    is also written as an evidence.export directory (export/attempts.jsonl + index.json) so evidence.labels
    turns the CONFIRMED result into a POSITIVE label in the generated recipe's corpus split."""
    from .attempt import run_attempt
    recipe_path = Path(gen_dir) / "recipe.json"
    recipe = load_recipe(recipe_path)
    gen = recipe.data["generation"]
    r = run_attempt(recipe_path, REPO_ROOT / proposal_rel, run_id, artifacts_root=artifacts_root,
                    finding_id=recipe.data["finding_id"])
    ref = r["evidence_manifest_ref"] or {}
    _export_attempt(Path(artifacts_root) / run_id, r, recipe.data)
    return {"verdict": r["verdict"], "reason_code": r["reason_code"], "attempt_id": r["attempt_id"],
            "manifest_valid": bool(ref.get("valid")), "manifest": ref.get("path"),
            "confirmed": r["verdict"] == "CONFIRMED", "gen_id": Path(gen_dir).name,
            "category": gen["corpus"]["category"], "export": str(Path(artifacts_root) / run_id / "export")}


def _export_attempt(run_dir: Path, result: Dict[str, Any], recipe: Dict[str, Any]) -> None:
    """Write a one-attempt evidence.export directory for the confirm run (same shape as evidence.export),
    plus a minimal scan/findings.shared.jsonl so evidence.labels can read the finding's source_id / build_id
    (the confirm run has no scanner stage of its own)."""
    from agent.records import ATTEMPT_RESULT_FIELDS
    from agent.scan import build_id as _build_id
    run_dir = Path(run_dir)
    gen = recipe.get("generation") or {}
    sha = (gen.get("inferences") or {}).get("source_sha256") or ""
    source_id = "sha256:" + sha if sha else UNKNOWN_SOURCE
    solc = recipe.get("target", {}).get("solc") or "0.8.28"
    scan = run_dir / "scan"
    scan.mkdir(parents=True, exist_ok=True)
    (scan / "findings.shared.jsonl").write_text(
        json.dumps({"finding_id": result["finding_id"], "source_id": source_id,
                    "build_id": _build_id(source_id, solc)}) + "\n", encoding="utf-8")
    out = run_dir / "export"
    out.mkdir(parents=True, exist_ok=True)
    ar = {k: result.get(k) for k in ATTEMPT_RESULT_FIELDS}
    with (out / "attempts.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(ar) + "\n")
    ref = result.get("evidence_manifest_ref") or {}
    sidecar = {"attempt_id": result["attempt_id"], "finding_id": result["finding_id"],
               "case_id": recipe.get("case_id"), "family_id": recipe.get("family_id"),
               "recipe_review_status": (recipe.get("review") or {}).get("status"), "decision": "job",
               "manifest_path": ref.get("path"), "manifest_valid": ref.get("valid")}
    index = {"run_id": run_dir.name, "count": 1,
             "note": "confirm step of a generated recipe; CONFIRMED comes from the pinned original recipe.",
             "attempts": [sidecar]}
    (out / "index.json").write_text(json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def accept(gen_dir: Path, seed_runs: List[Path], *, artifacts_root: Path = DEFAULT_ARTIFACTS,
           run_id: Optional[str] = None, write_lock: bool = True) -> Dict[str, Any]:
    """check -> (if qualifying) mark AUTO_VALIDATED -> lock --write -> confirm on the pinned original."""
    gen_dir = Path(gen_dir)
    report = check(gen_dir, seed_runs, artifacts_root=artifacts_root)
    report["marked"] = False
    report["confirm"] = None
    if not report["qualifies"]:
        return report
    mark_accepted(gen_dir, report)
    report["marked"] = True
    if write_lock:
        from . import lock as lockmod
        write_canonical(lockmod.LOCK_PATH, lockmod.build_lock())
        report["lock_entries_generated"] = len(lockmod.load_generated_lock())
    run_id = run_id or f"genval-{gen_dir.name}-confirm"
    report["confirm"] = confirm(gen_dir, report["accepted_proposal"], run_id, artifacts_root)
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m verification.generated_validate",
                                 description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "accept"):
        sp = sub.add_parser(name)
        sp.add_argument("--gen-dir", required=True, type=Path)
        sp.add_argument("--seed-runs", required=True, nargs="+", type=Path)
        sp.add_argument("--artifacts-root", type=Path, default=DEFAULT_ARTIFACTS)
        sp.add_argument("--run-id", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "check":
        rep = check(a.gen_dir, a.seed_runs, artifacts_root=a.artifacts_root)
    else:
        rep = accept(a.gen_dir, a.seed_runs, artifacts_root=a.artifacts_root, run_id=a.run_id)
    print(json.dumps({k: rep[k] for k in ("gen_id", "qualifies", "failed", "marked", "confirm")
                      if k in rep}, indent=2))
    return 0 if rep.get("qualifies") else 1


if __name__ == "__main__":
    sys.exit(main())
