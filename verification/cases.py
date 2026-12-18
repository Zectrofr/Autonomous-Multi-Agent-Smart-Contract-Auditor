"""Benchmark case set: render recipes from templates, run the funnel, write the manifest.

Layout
  verification/templates/<template>.json      the two supported classes
  verification/cases/picked.json               every picked candidate with provenance;
                                               ones excluded before a recipe exists carry
                                               their stage and reason here
  verification/cases/<case_id>/case.json       template + small case JSON (provenance,
                                               target, setup, params, legitimate, review)
  verification/cases/<case_id>/faulty.sol      the dataset file, unmodified
  verification/cases/<case_id>/patched.sol     minimal patch of the defect
  verification/cases/<case_id>/recipe.<variant>.json   rendered (never hand-edited)
  verification/reference/cases/<case_id>.json  EVALUATOR-ONLY reference trigger
  verification/cases/manifest.json             case manifest + funnel (written by `run`)

Commands
  python -m verification.cases render             re-render every recipe from its case.json
  python -m verification.cases review <case_id> --reviewer NAME [--note TEXT]
                                                  mark a case's recipes REVIEWED (then render
                                                  and `python -m verification.lock --write`)
  python -m verification.cases run --run-id ID [--only ID ... [--manifest PATH]]
                                                  compile -> legitimate checks -> faulty+reference
                                                  -> patched+reference, then write the manifest
  python -m verification.cases sheet              write docs/member1/case-review-sheet.md from the
                                                  case files and the manifest (blank reviewer lines)

Funnel stages: picked -> compiled -> recipe_built -> faulty_confirmed -> patched_clean -> accepted.
A case that does not behave is excluded at the first stage it fails, with the reason. A case whose
recipe is UNREVIEWED and otherwise behaves (every replay shows the violation, patched stays clean)
stops before faulty_confirmed as pending_review: an UNREVIEWED recipe can never confirm.
Nothing is forced: a faulty run that is not CONFIRMED, or a patched run that is not
UNCONFIRMED / NO_VIOLATION_ESTABLISHED, excludes the case.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence.canonical import write_canonical

from .compiler import CompileError, compile_contract
from .recipe import AUTO_VALIDATOR, REPO_ROOT, load_recipe, review_accepted, reviewed, validate_recipe

CASES = REPO_ROOT / "verification" / "cases"
TEMPLATES = REPO_ROOT / "verification" / "templates"
REFERENCES = REPO_ROOT / "verification" / "reference" / "cases"
VARIANTS = ("faulty", "patched")
CASE_KEYS = {"schema", "case_id", "family_id", "class", "template", "description", "provenance", "target",
             "aux", "setup", "params", "legitimate", "actor_model", "patch", "variants", "review", "time",
             "challenge"}   # challenge: P6.3 cell metadata (stratum, depth, tx_count); not rendered into the recipe
STAGES = ("picked", "compiled", "recipe_built", "faulty_confirmed", "patched_clean", "accepted")


def templates() -> Dict[str, Dict[str, Any]]:
    out = {}
    for path in sorted(TEMPLATES.glob("*.json")):
        t = json.loads(path.read_text(encoding="utf-8"))
        out[t["template_id"]] = t
    return out


def case_dirs() -> List[Path]:
    return sorted(p.parent for p in CASES.glob("*/case.json"))


def load_case(case_dir: Path) -> Dict[str, Any]:
    case = json.loads((Path(case_dir) / "case.json").read_text(encoding="utf-8"))
    unknown = set(case) - CASE_KEYS
    if unknown:
        raise ValueError(f"{case_dir}: unknown case keys {sorted(unknown)}")
    return case


def render(case: Dict[str, Any], variant: str) -> Dict[str, Any]:
    """Template + case JSON -> a complete amasca.recipe/v2 document."""
    t = templates()[case["template"]]
    missing = [p for p in t["required_params"] if p not in case["params"]]
    if missing:
        raise ValueError(f"{case['case_id']}: template {t['template_id']} needs params {missing}")
    over = (case.get("variants") or {}).get(variant, {})
    target = {"source": f"verification/cases/{case['case_id']}/{variant}.sol", **case["target"]}
    recipe = {
        "schema": "amasca.recipe/v2",
        "template": t["template_id"],
        "case_id": f"{case['case_id']}.{variant}",
        "variant": variant,
        "fixture": False,
        "finding_id": f"case:{t['class']}:{case['case_id']}:{variant}",
        "family_id": case["family_id"],
        "property_id": t["property_id"],
        "description": f"{case['description']} ({variant} version)",
        "target": target,
        "aux": case.get("aux", []),
        "accounts": t["accounts"],
        "setup": over.get("setup", case["setup"]),
        "actor_model": {**t["actor_model"], **case.get("actor_model", {})},
        "property_params": case["params"],
        "legitimate": {"kind": "steps", **over.get("legitimate", case["legitimate"])},
        "review": case["review"],
    }
    if "time" in case:
        recipe["time"] = case["time"]
    validate_recipe(recipe)
    return recipe


def render_all() -> List[Path]:
    written = []
    for d in case_dirs():
        case = load_case(d)
        for v in VARIANTS:
            path = d / f"recipe.{v}.json"
            write_canonical(path, render(case, v))
            written.append(path)
    return written


def review(case_id: str, reviewer: str, note: str = "", cases_dir: Path = CASES) -> Dict[str, Any]:
    """Mark a base case REVIEWED, then pin its accepted, unchanged variants (B6-3)."""
    from .variants import pin_variants
    if str(reviewer).strip() == AUTO_VALIDATOR:
        raise ValueError(f"{AUTO_VALIDATOR} is not a person; use python -m verification.auto_validate")
    path = Path(cases_dir) / case_id / "case.json"
    case = load_case(path.parent)
    case["review"] = {
        "status": "REVIEWED", "reviewer": reviewer,
        "date": _dt.date.today().isoformat(),
        "checked": ["actor model is the unprivileged template default", "property and its params read the right state",
                    "setup is honest use only and ends before the window", "legitimate check exercises intended use",
                    "patched.sol changes only the defect"],
        "note": note,
    }
    write_canonical(path, case)
    return pin_variants(case_id, cases_dir)


# ------------------------------------------------------------------ funnel
def _excluded(entry: Dict[str, Any], stage: str, reason: str) -> Dict[str, Any]:
    entry.update(status="excluded", excluded_at=stage, exclusion_reason=reason)
    return entry


def _run_case(case_dir: Path, run_id: str, artifacts_root: Optional[Path]) -> Dict[str, Any]:
    from .attempt import run_attempt
    from .legitimate import run_legitimate

    case = load_case(case_dir)
    cid = case["case_id"]
    ref = REFERENCES / f"{cid}.json"
    entry: Dict[str, Any] = {
        "case_id": cid, "family_id": case["family_id"], "class": case["class"], "template": case["template"],
        "solc": case["target"]["solc"], "provenance": case["provenance"], "patch": case.get("patch"),
        "recipe_status": case["review"]["status"] if review_accepted(case["review"]) else "UNREVIEWED",
        "reviewer": case["review"].get("reviewer"),
        "reference": ref.relative_to(REPO_ROOT).as_posix() if ref.is_file() else None,
        "stages": ["picked"], "reference_outcome": {}, "legitimate": {},
    }
    # compiled: faulty, patched and aux contracts with the case's pinned solc
    try:
        for v in VARIANTS:
            src = case_dir / f"{v}.sol"
            compile_contract(src, case["target"]["contract"], case["target"]["solc"], case["target"].get("evm_version"))
            for aux in case.get("aux", []):
                compile_contract(src, aux["contract"], case["target"]["solc"], case["target"].get("evm_version"))
    except (CompileError, OSError) as exc:
        return _excluded(entry, "compiled", f"compile failed: {str(exc)[:500]}")
    entry["stages"].append("compiled")
    # recipe_built: renders, validates, deploys, and honest use works on both versions
    try:
        for v in VARIANTS:
            rendered = render(case, v)
            on_disk = json.loads((case_dir / f"recipe.{v}.json").read_text(encoding="utf-8"))
            if on_disk != rendered:
                return _excluded(entry, "recipe_built", f"recipe.{v}.json is stale; run `render`")
            legit = run_legitimate(case_dir / f"recipe.{v}.json")
            entry["legitimate"][v] = {"passed": legit["passed"],
                                      "failed": [c for c in legit["checks"] if not c["passed"]]}
            if not legit["passed"]:
                return _excluded(entry, "recipe_built", f"legitimate-behaviour check failed on {v}: "
                                 + json.dumps(entry["legitimate"][v]["failed"])[:500])
    except Exception as exc:   # deployment / setup failure of a trusted recipe
        return _excluded(entry, "recipe_built", f"{type(exc).__name__}: {str(exc)[:500]}")
    if not ref.is_file():
        return _excluded(entry, "recipe_built", "no reference trigger written")
    entry["stages"].append("recipe_built")
    # faulty + reference, patched + reference
    for v in VARIANTS:
        r = run_attempt(case_dir / f"recipe.{v}.json", ref, run_id, artifacts_root=artifacts_root,
                        finding_id=f"case:{case['class']}:{cid}:{v}")
        entry["reference_outcome"][v] = {
            "verdict": r["verdict"], "reason_code": r["reason_code"], "execution_status": r["execution_status"],
            "attempt_id": r["attempt_id"], "environment_id": r["environment_id"],
            "manifest": r["evidence_manifest_ref"]["path"] if r["evidence_manifest_ref"] else None,
            "manifest_valid": bool(r["evidence_manifest_ref"] and r["evidence_manifest_ref"]["valid"]),
            "replays_violated": _replays_violated(r),
        }
    fo, po = entry["reference_outcome"]["faulty"], entry["reference_outcome"]["patched"]
    patched_clean = (po["verdict"], po["reason_code"]) == ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED")
    if fo["verdict"] != "CONFIRMED":
        why = f"faulty + reference gave {fo['verdict']} / {fo['reason_code']}"
        if (entry["recipe_status"] == "UNREVIEWED" and fo["reason_code"] == "EVIDENCE_INCOMPLETE"
                and fo["manifest_valid"] and fo["replays_violated"] and all(fo["replays_violated"])
                and patched_clean):
            # Not a failure of the case: an UNREVIEWED recipe can never confirm. It stops before
            # faulty_confirmed and waits for a reviewer; it is neither accepted nor excluded.
            entry.update(status="pending_review", stopped_at="faulty_confirmed",
                         note=why + "; recipe UNREVIEWED, so it cannot confirm. Every replay showed the "
                              "violation and patched + reference gave UNCONFIRMED / NO_VIOLATION_ESTABLISHED")
            return entry
        if entry["recipe_status"] == "UNREVIEWED":
            why += " (recipe UNREVIEWED"
            why += "; replays showed the violation" if fo["replays_violated"] and all(fo["replays_violated"]) else ""
            why += "" if patched_clean else f"; patched gave {po['verdict']} / {po['reason_code']}"
            why += ")"
        return _excluded(entry, "faulty_confirmed", why)
    entry["stages"].append("faulty_confirmed")
    if not patched_clean:
        return _excluded(entry, "patched_clean", f"patched + reference gave {po['verdict']} / {po['reason_code']}")
    entry["stages"].append("patched_clean")
    entry["stages"].append("accepted")
    entry["status"] = "accepted"
    return entry


def _replays_violated(result: Dict[str, Any]) -> Optional[List[bool]]:
    from .attempt import load_manifest
    try:
        m = load_manifest(result)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return [r.get("violated") for r in (m.get("routes") or {}).get("B", [])] or None


def run(run_id: str, artifacts_root: Optional[Path] = None, only: Optional[List[str]] = None,
        manifest_out: Optional[Path] = None) -> Dict[str, Any]:
    """Run the funnel. The full run writes verification/cases/manifest.json; a run restricted with `only`
    writes nothing unless manifest_out names a file (e.g. the P6.3 challenge-stratum record)."""
    from . import sandbox
    picked = json.loads((CASES / "picked.json").read_text(encoding="utf-8"))
    entries = []
    for p in picked["candidates"]:
        if only and p["case_id"] not in only:
            continue
        d = CASES / p["case_id"]
        if (d / "case.json").is_file():
            e = _run_case(d, run_id, artifacts_root)
        else:
            e = _excluded({"case_id": p["case_id"], "family_id": p["family_id"], "class": p["class"],
                           "solc": p.get("solc"), "provenance": p["provenance"], "recipe_status": None,
                           "stages": list(p.get("stages_passed", ["picked"])), "reference_outcome": {}},
                          p["excluded_at"], p["exclusion_reason"])
        print(f"{e['case_id']:34s} {e.get('status', '?'):14s} {e.get('excluded_at', e.get('stopped_at', ''))} "
              f"{(e.get('exclusion_reason') or e.get('note') or '')[:140]}", flush=True)
        entries.append(e)
    counts = {s: sum(1 for e in entries if s in e["stages"]) for s in STAGES}
    reasons: Dict[str, List[str]] = {}
    for e in entries:
        if e.get("status") == "excluded":
            reasons.setdefault(e["excluded_at"], []).append(f"{e['case_id']}: {e['exclusion_reason']}")
    per_class = {c: {s: sum(1 for e in entries if e["class"] == c and s in e["stages"]) for s in STAGES}
                 for c in sorted({e["class"] for e in entries})}
    accepted = [e for e in entries if e.get("status") == "accepted"]
    manifest = {
        "schema": "amasca.case-manifest/v1",
        "run_id": run_id,
        "written_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "isolation": sandbox.isolation_record(),
        "funnel": {"stages": list(STAGES), "counts": counts, "per_class": per_class,
                   "exclusions_by_stage": reasons,
                   "accepted_families": sorted({e["family_id"] for e in accepted}),
                   "pending_review": [e["case_id"] for e in entries if e.get("status") == "pending_review"],
                   "status_counts": {k: sum(1 for e in entries if e.get("status") == k)
                                     for k in ("accepted", "pending_review", "excluded")}},
        "cases": entries,
    }
    if not only:
        write_canonical(CASES / "manifest.json", manifest)
    elif manifest_out is not None:
        write_canonical(Path(manifest_out), manifest)
    return manifest


SHEET = REPO_ROOT / "docs" / "member1" / "case-review-sheet.md"


def _expect_text(legit: Dict[str, Any]) -> List[str]:
    out = []
    for st in legit["steps"]:
        args = ", ".join(str(a) for a in st.get("args", []))
        value = f" with {int(st['value_wei']) / 10 ** 18:g} ether" if st.get("value_wei") else ""
        out.append(f"`{st['from']}` calls `{st['function'].split('(')[0]}({args})`{value}")
    exp = legit["expect"]
    checks = []
    if exp.get("all_tx_ok"):
        checks.append("every call succeeds")
    for key, label in (("sender_received", "the caller receives exactly"), ("target_paid", "the target pays exactly"),
                       ("recorded_after", "the caller's recorded balance is then"), ("owner_after", "the owner is then")):
        if key in exp:
            checks.append(f"{label} `{exp[key]}`")
    if exp.get("oracle_not_violated"):
        checks.append("the property oracle is not violated by this honest use")
    return out, checks


def write_sheet(manifest_path: Path = CASES / "manifest.json", out: Path = SHEET) -> Path:
    import difflib
    m = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    by_id = {c["case_id"]: c for c in m["cases"]}
    lines = [
        "# Case recipe review sheet (P4)",
        "",
        "A case recipe is UNREVIEWED until a person reviews it (REVIEWED) or it passes the automated validation",
        "(AUTO_VALIDATED, reviewer `automated-validation-v1`: automated, not a manual review; see",
        "`verification/cases/auto_validation.json`). An UNREVIEWED recipe runs, but can never yield CONFIRMED.",
        "To accept a case, a reviewer checks the section, fills the Reviewer / Decision line, then runs",
        "`python -m verification.cases review <case_id> --reviewer NAME` and `python -m verification.lock --write`,",
        "and re-runs `python -m verification.cases run --run-id <id>`.",
        "",
        "What to check per case: the actor is the unprivileged template default; the property parameters read the",
        "right state; setup is honest use only and ends before the window; the legitimate check exercises intended",
        "use; the patch changes only the defect.",
        "",
        f"Written by `python -m verification.cases sheet` from `verification/cases/manifest.json` "
        f"(run `{m['run_id']}`, isolation: {m['isolation']['mode']}).",
        "",
    ]
    for d in case_dirs():
        case = load_case(d)
        cid = case["case_id"]
        entry = by_id.get(cid, {})
        faulty = (d / "faulty.sol").read_text(encoding="utf-8").splitlines(keepends=True)
        patched = (d / "patched.sol").read_text(encoding="utf-8").splitlines(keepends=True)
        diff = "".join(difflib.unified_diff(faulty, patched, "faulty.sol", "patched.sol", n=2))
        steps, checks = _expect_text(case["legitimate"])
        prov = case["provenance"]
        lines += [
            f"## {cid}",
            "",
            f"{case['description']}. Class `{case['class']}`, template `{case['template']}`, family `{case['family_id']}`, "
            f"solc {case['target']['solc']}. Source: {prov['dataset']} `{prov['path']}` @ `{prov['revision'][:12]}` "
            f"(sha256 `{prov['sha256'][:16]}…`, {prov['license'].split(' (')[0]}).",
            "",
            "Patch (faulty vs patched):",
            "",
            "```diff",
            diff.rstrip("\n"),
            "```",
            "",
            f"Why it fixes the defect: {case['patch']['why']}",
            "",
            "Legitimate-behaviour check (run on both versions): " + "; ".join(steps) + ". Expected: "
            + "; ".join(checks) + ".",
            "",
        ]
        legit = entry.get("legitimate") or {}
        ro = entry.get("reference_outcome") or {}
        lt = ", ".join(f"{v} {'passed' if r['passed'] else 'FAILED'}" for v, r in legit.items()) or "not run"
        if ro:
            fo, po = ro["faulty"], ro["patched"]
            outcome = (f"legitimate checks: {lt}. Faulty + reference: {fo['verdict']} / {fo['reason_code']} "
                       f"(route B replays violated: {fo['replays_violated']}). Patched + reference: "
                       f"{po['verdict']} / {po['reason_code']}. Status: {entry.get('status')}"
                       + (f" ({entry['exclusion_reason']})" if entry.get("status") == "excluded" else "") + ".")
        else:
            outcome = f"legitimate checks: {lt}. {entry.get('exclusion_reason', 'not run')}."
        rv = case["review"]
        status_line = (f"Status: **{rv['status']}** by `{rv['reviewer']}` on {rv.get('date')}"
                       + (" (automated validation, not a manual review)." if rv["status"] == "AUTO_VALIDATED" else ".")
                       if review_accepted(rv) else "Reviewer: ____  Decision: ____")
        lines += [f"Pre-review verifier outcome (run `{m['run_id']}`): {outcome}", "", status_line, ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes("\n".join(lines).encode("utf-8"))
    return out


def main(argv: List[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m verification.cases")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("render")
    rv = sub.add_parser("review")
    rv.add_argument("case_id")
    rv.add_argument("--reviewer", required=True)
    rv.add_argument("--note", default="")
    rn = sub.add_parser("run")
    rn.add_argument("--run-id", required=True)
    rn.add_argument("--only", nargs="*")
    rn.add_argument("--manifest", type=Path, default=None,
                    help="with --only: write the manifest of the selected cases to this file")
    sub.add_parser("sheet")
    a = ap.parse_args(argv)
    if a.cmd == "sheet":
        print(write_sheet().relative_to(REPO_ROOT).as_posix())
        return 0
    if a.cmd == "render":
        for p in render_all():
            print(p.relative_to(REPO_ROOT).as_posix())
    elif a.cmd == "review":
        pins = review(a.case_id, a.reviewer, a.note)
        render_all()
        print(json.dumps(pins, indent=1))
    else:
        m = run(a.run_id, only=a.only, manifest_out=a.manifest)
        print(json.dumps(m["funnel"]["counts"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
