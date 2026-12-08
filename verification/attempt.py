"""One verification attempt: route A simulation + two route B replays + manifest + verdict.

Outputs go to <artifacts_root>/<run_id>/verification/<attempt_id>/ and an
existing attempt directory is never reused or overwritten. The returned
AttemptResult (schema 0.1.0-proposal) carries exactly the ten shared fields in
ATTEMPT_RESULT_FIELDS. Everything else (run_id, case_id, fixture, property_id,
trusted_set_sha256, actor privileges, budget, seed, generator, routes, decision
explanation and checks) lives in the evidence manifest. The result is also
written as attempt_result.json next to manifest.json and references the
manifest by sha256. Every attempt, including a null-verdict one, gets a
manifest; load_manifest(result) reads it back.
"""

from __future__ import annotations

import datetime as _dt
import json
import platform
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from evidence.canonical import canonical_sha256, sha256_file, write_canonical
from evidence.manifest import MANIFEST_NAME, RESULT_NAME, ref, write_manifest
from evidence.validate import validate

from . import abi
from . import verdicts as V
from .chain import PolicyViolation, RpcError
from .compiler import CompileError, compile_contract
from .decide import REQUIRED_REPLAYS, decide
from .lock import check_entries
from .forge_route import FORGE_TIMEOUT_S, ROUTE_A, ForgePolicyViolation, ForgeRouteError, run_route_a
from .policy import check_proposal
from .properties import oracle_id
from .proposal import ProposalError, WindowTimeout, load_proposal
from .recipe import REPO_ROOT, RecipeError, load_recipe, reviewed
from .replay import ROUTE_B, run_once
from . import sandbox
from .sandbox import SandboxError
from .toolchain import EVM_VERSION, SOLC_VERSION, ToolchainMissing, host_reported_version, versions
from .trusted_set import set_sha256, trusted_set_entries

SCHEMA_VERSION = "0.1.0-proposal"
ATTEMPT_RESULT_FIELDS = ("schema_version", "attempt_id", "finding_id", "execution_status", "verdict",
                         "reason_code", "oracle_id", "environment_id", "evidence_manifest_ref", "resources")
DEFAULT_ARTIFACTS = REPO_ROOT / "artifacts"
WINDOW_TIMEOUT_S = 120.0
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


class _Null(Exception):
    """Internal: stop the attempt with a null verdict."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _display(path: Path) -> str:
    path = Path(path).resolve()
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")[:40]


def _new_attempt_id(case_id: str, proposal_id: str) -> str:
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{case_id}.{_slug(proposal_id)}.{stamp}.{secrets.token_hex(3)}"


def _harness_solc_version() -> str:
    from . import sandbox
    if sandbox.mode() == "container":
        return sandbox.solc_reported_version(SOLC_VERSION)
    return host_reported_version(SOLC_VERSION)


def run_attempt(recipe_path: Path, proposal_path: Optional[Path], run_id: str, *,
                artifacts_root: Optional[Path] = None, route_a: bool = True,
                replays: int = REQUIRED_REPLAYS, forge_timeout: float = FORGE_TIMEOUT_S,
                window_timeout_s: float = WINDOW_TIMEOUT_S,
                scheduled: bool = True, not_scheduled_reason: str = "",
                null_code: str = V.NOT_SCHEDULED,
                finding_id: Optional[str] = None, attempt_id: Optional[str] = None,
                generator: Optional[Dict[str, Any]] = None, tokens: int = 0) -> Dict[str, Any]:
    """Run one attempt.

    finding_id: the scanner finding this attempt tests (default: the recipe's).
    attempt_id: caller-chosen id (jobs use a deterministic one so a resumed job
        finds its own finished attempt instead of running it twice).
    generator: who wrote the proposal (model id, prompt sha256, ...); recorded
        in the manifest only. Default: hand-authored.
    tokens: model tokens spent producing this proposal (AttemptResult.resources).
    null_code: the null reason used when scheduled=False.
    """
    t0 = time.perf_counter()
    if not _SAFE_ID.match(run_id or ""):
        raise ValueError("run_id must match [A-Za-z0-9][A-Za-z0-9._-]{0,99}")
    if attempt_id is not None and not _SAFE_ID.match(attempt_id):
        raise ValueError("attempt_id must match [A-Za-z0-9][A-Za-z0-9._-]{0,99}")
    if null_code not in V.NULL_VERDICT_REASONS:
        raise ValueError(f"null_code must be a null-verdict reason, got {null_code!r}")
    recipe = load_recipe(recipe_path)          # trusted input: a bad recipe is a programming error
    root = Path(artifacts_root) if artifacts_root else DEFAULT_ARTIFACTS
    if attempt_id is None:
        attempt_id = _new_attempt_id(recipe["case_id"],
                                     Path(proposal_path).stem if proposal_path else "not-scheduled")
    attempt_dir = root / run_id / "verification" / attempt_id
    attempt_dir.mkdir(parents=True, exist_ok=False)   # never overwrite another attempt

    pid = recipe["property_id"]
    the_oracle_id = oracle_id(pid)
    entries = trusted_set_entries(pid, recipe.path)
    ts_sha = set_sha256(entries)
    lock_problems, recipe_pinned = check_entries(entries)   # live files vs trusted_set.lock.json
    recipe_reviewed = reviewed(recipe)
    recipe_pinned = recipe_pinned and recipe_reviewed       # an UNREVIEWED recipe never confirms
    model = recipe.actor_model
    # Attempt metadata: recorded in the evidence manifest, never in the AttemptResult.
    meta: Dict[str, Any] = {
        "run_id": run_id,
        "attempt_id": attempt_id,
        "finding_id": finding_id or recipe["finding_id"],
        "case_id": recipe["case_id"],
        "fixture": bool(recipe["fixture"]),
        "property_id": pid,
        "oracle_id": the_oracle_id,
        "trusted_set_sha256": ts_sha,
        "actor_privileges": dict(model),
        "budget": {"max_steps": model["max_steps"], "gas_per_tx": model["gas_per_tx"],
                   "forge_timeout_s": forge_timeout, "window_timeout_s": window_timeout_s,
                   "replays": replays},
        "seed": None,
        "proposal_id": None,
        "generator": dict(generator) if generator else None,   # kept even if the proposal is rejected
        "created_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
    }
    route_a_summary: Optional[Dict[str, Any]] = None
    runs: List[Dict[str, Any]] = []
    manifest_ref: Optional[Dict[str, Any]] = None
    environment_id: Optional[str] = None

    try:
        # ---- gates that stop the attempt before anything runs ----------------
        if not scheduled:
            raise _Null(null_code, not_scheduled_reason or "not scheduled")
        if lock_problems:
            raise _Null(V.ENVIRONMENT_FAILURE, "trusted set does not match trusted_set.lock.json: "
                        + "; ".join(lock_problems))
        if recipe.data.get("unsupported"):
            raise _Null(V.UNSUPPORTED_TARGET, f"recipe flagged unsupported: {recipe['unsupported']}")

        # ---- inputs: copy trusted set + proposal into the attempt ------------
        try:
            proposal = load_proposal(proposal_path)
        except (ProposalError, ValueError) as exc:
            raise _Null(V.POLICY_REJECTED, f"proposal rejected: {exc}")
        meta.update(proposal_id=proposal.data["proposal_id"],
                    generator=dict(generator) if generator else
                    {"kind": "hand-authored", "author": proposal.data.get("author"),
                     "model_id": None, "prompt_id": None})
        if proposal.data.get("property_id") != pid:
            raise _Null(V.POLICY_REJECTED, "proposal targets a different property than the recipe")
        for e in entries:
            dst = attempt_dir / "inputs" / "trusted" / e["path"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO_ROOT / e["path"], dst)
            e["artifact"] = (Path("inputs/trusted") / e["path"]).as_posix()
        pdir = attempt_dir / "inputs" / "proposal"
        pdir.mkdir(parents=True)
        shutil.copyfile(proposal.path, pdir / proposal.path.name)
        for step in proposal.steps:
            if step["op"] == "deploy" and not (pdir / step["source"]).exists():
                src = proposal.path.parent / step["source"]
                if not src.is_file():
                    raise _Null(V.COMPILATION_FAILED, f"proposal source {step['source']} not found")
                shutil.copyfile(src, pdir / step["source"])

        # ---- build + static policy ------------------------------------------
        try:
            target = compile_contract(REPO_ROOT / recipe["target"]["source"], recipe["target"]["contract"],
                                      recipe["target"].get("solc"), recipe["target"].get("evm_version"))
            built, rejection = check_proposal(proposal)
        except CompileError as exc:
            raise _Null(V.COMPILATION_FAILED, str(exc))
        meta["generator"]["generated_code_sha256"] = sorted({a.source_sha256 for _, a in built})
        if rejection:
            raise _Null(V.POLICY_REJECTED, rejection)
        deploy_idx = [i for i, s in enumerate(proposal.steps) if s["op"] == "deploy"]
        builds = {i: art for i, (_, art) in zip(deploy_idx, built)}
        write_canonical(attempt_dir / "build" / "target.json", target.build_record())
        for i, art in builds.items():
            write_canonical(attempt_dir / "build" / f"proposal-step-{i}-{art.contract}.json", art.build_record())

        tool_versions = versions()

        # ---- route A: controlled Forge simulation (never confirms) ------------
        if route_a:
            try:
                route_a_summary = run_route_a(recipe, proposal, target, builds, attempt_dir / "route_a",
                                              timeout=forge_timeout)
            except ForgePolicyViolation as exc:
                raise _Null(V.POLICY_REJECTED, f"route A: {exc}")
            except subprocess.TimeoutExpired as exc:
                raise _Null(V.TIME_BUDGET_EXCEEDED, f"route A forge run exceeded {forge_timeout}s: {exc}")
            except ForgeRouteError as exc:
                route_a_summary = {"route": ROUTE_A, "completed": False, "violated": None,
                                   "error": str(exc)[:2000], "confirms": False,
                                   "timeout": isinstance(exc, subprocess.TimeoutExpired)}
                write_canonical(attempt_dir / "route_a" / "route_a_result.json", route_a_summary)

        # ---- route B: fresh Anvil replays ----------------------------------------
        for n in range(1, replays + 1):
            runs.append(run_once(recipe, proposal, attempt_dir / "route_b" / f"run-{n}", n,
                                 window_timeout_s=window_timeout_s))

        solc_versions = {"target": target.solc_long_version,
                         "target_evm_version": target.settings.get("evmVersion", "compiler-default"),
                         "proposal_and_harness": _harness_solc_version()}
        environment = {
            "solc": tool_versions["solc"], "evm_version": EVM_VERSION,
            "solc_versions": solc_versions,
            "foundry": {k: tool_versions[k] for k in ("anvil", "forge", "cast")},
            "python": platform.python_version(), "platform": platform.system(),
            "anvil_args": runs[0]["anvil_argv_without_port"] if runs else None,
            "forge_effective_config": (route_a_summary or {}).get("effective_config"),
            "isolation": sandbox.isolation_record(),
        }
        environment_id = "env:sha256:" + canonical_sha256(environment)
        comparison = {
            "runs": len(runs), "violated": [r["violated"] for r in runs],
            "observation_digests": [r["observation_digest"] for r in runs],
            "digests_match": len({r["observation_digest"] for r in runs}) == 1,
            "attribution_ok": [r["attribution_ok"] for r in runs],
            "attribution_checks": [r["attribution_checks"] for r in runs],
            "evidence_complete": [r["evidence_complete"] for r in runs],
            "route_a": None if route_a_summary is None else
            {"completed": route_a_summary.get("completed"), "violated": route_a_summary.get("violated")},
        }
        write_canonical(attempt_dir / "replay_comparison.json", comparison)
        provisional = decide(runs, route_a_summary, [], recipe_pinned=recipe_pinned)

        # ---- manifest -------------------------------------------------------
        def files_under(d: Path) -> List[Dict[str, Any]]:
            return [ref(attempt_dir, p) for p in sorted(d.rglob("*")) if p.is_file()] if d.exists() else []

        rel_recipe = _display(recipe.path)
        rel_prop = _display(proposal.path)
        body = {
            **meta,
            "trusted_set": {"sha256": ts_sha, "entries": entries},
            "hashes": {
                "recipe": ref(attempt_dir, attempt_dir / "inputs/trusted" / rel_recipe),
                "proposal": ref(attempt_dir, pdir / proposal.path.name),
                "sources": [ref(attempt_dir, attempt_dir / "inputs/trusted" / recipe["target"]["source"],
                                role="target")] +
                           [ref(attempt_dir, pdir / proposal.steps[i]["source"], role="proposal", step=i)
                            for i in builds],
                "build": [ref(attempt_dir, p) for p in sorted((attempt_dir / "build").glob("*.json"))],
            },
            "toolchain": {"solc": tool_versions["solc"], "evm_version": EVM_VERSION,
                          "solc_versions": solc_versions,
                          "foundry": environment["foundry"], "python": environment["python"],
                          "isolation": environment["isolation"]},
            "environment_id": environment_id, "environment": environment,
            "setup_audit": {
                "route_A": (route_a_summary or {}).get("setup_audit"),
                "route_B": [{"run": r["run"], "entries": r["setup_audit"], "actor_funding": r["actor_funding"]}
                            for r in runs],
            },
            "routes": {
                "A": None if route_a_summary is None else {
                    "label": ROUTE_A, "confirms": False, "completed": route_a_summary.get("completed"),
                    "violated": route_a_summary.get("violated"), "time_policy": route_a_summary.get("time_policy"),
                    "files": files_under(attempt_dir / "route_a")},
                "B": [{
                    "label": ROUTE_B, "run": r["run"], "dir": f"route_b/run-{r['run']}",
                    "fresh_anvil_process": True, "window_tx_count": r["window_tx_count"],
                    "violated": r["violated"], "oracle_reason": r["oracle_reason"],
                    "attribution_ok": r["attribution_ok"], "evidence_complete": r["evidence_complete"],
                    "observation_digest": r["observation_digest"],
                    "anvil_argv_without_port": r["anvil_argv_without_port"],
                    "files": files_under(attempt_dir / "route_b" / f"run-{r['run']}"),
                } for r in runs],
            },
            "replay_comparison": ref(attempt_dir, attempt_dir / "replay_comparison.json"),
            "decision": {"verdict": provisional["verdict"], "reason_code": provisional["reason_code"],
                         "explanation": provisional["explanation"], "checks": provisional["checks"],
                         "scope": _scope(meta, environment_id, model, recipe_pinned, recipe_reviewed),
                         "stage": "pre_manifest_validation"},
            "replay_command": f"python -m verification.run --recipe {rel_recipe} --proposal {rel_prop} "
                              f"--run-id <new-run-id>",
            "validate_command": f"python -m evidence.validate {_display(attempt_dir)}",
        }
        write_manifest(attempt_dir, body)
        manifest_errors = validate(attempt_dir)
        decision = decide(runs, route_a_summary, manifest_errors, recipe_pinned=recipe_pinned)
        manifest_ref = {"path": _display(attempt_dir / MANIFEST_NAME),
                        "sha256": sha256_file(attempt_dir / MANIFEST_NAME), "hash_algorithm": "sha256",
                        "valid": not manifest_errors, "errors": manifest_errors}
        status = V.COMPLETED
    except _Null as exc:
        decision = {"verdict": None, "reason_code": exc.code, "explanation": str(exc)[:2000], "checks": {}}
        status = V.EXECUTION_STATUS_FOR_NULL[exc.code]
    except CompileError as exc:
        decision = {"verdict": None, "reason_code": V.COMPILATION_FAILED, "explanation": str(exc)[:2000], "checks": {}}
        status = V.EXECUTION_STATUS_FOR_NULL[V.COMPILATION_FAILED]
    except (ProposalError, PolicyViolation) as exc:
        decision = {"verdict": None, "reason_code": V.POLICY_REJECTED, "explanation": str(exc)[:2000], "checks": {}}
        status = V.EXECUTION_STATUS_FOR_NULL[V.POLICY_REJECTED]
    except (abi.AbiError, RecipeError) as exc:
        decision = {"verdict": None, "reason_code": V.UNSUPPORTED_TARGET, "explanation": str(exc)[:2000], "checks": {}}
        status = V.EXECUTION_STATUS_FOR_NULL[V.UNSUPPORTED_TARGET]
    except (subprocess.TimeoutExpired, WindowTimeout) as exc:
        decision = {"verdict": None, "reason_code": V.TIME_BUDGET_EXCEEDED, "explanation": str(exc)[:2000], "checks": {}}
        status = V.EXECUTION_STATUS_FOR_NULL[V.TIME_BUDGET_EXCEEDED]
    except (ToolchainMissing, RpcError, SandboxError, OSError) as exc:
        decision = {"verdict": None, "reason_code": V.ENVIRONMENT_FAILURE, "explanation": str(exc)[:2000], "checks": {}}
        status = V.EXECUTION_STATUS_FOR_NULL[V.ENVIRONMENT_FAILURE]

    V.check_pair(decision["verdict"], decision["reason_code"])
    if manifest_ref is None:
        manifest_ref = _null_manifest(attempt_dir, meta, entries, route_a_summary, decision,
                                      _scope(meta, environment_id, model, recipe_pinned, recipe_reviewed))
    result: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "attempt_id": attempt_id,
        "finding_id": meta["finding_id"],
        "execution_status": status,
        "verdict": decision["verdict"],
        "reason_code": decision["reason_code"],
        "oracle_id": the_oracle_id,
        "environment_id": environment_id,
        "evidence_manifest_ref": manifest_ref,
        "resources": {"wall_time_ms": int((time.perf_counter() - t0) * 1000), "tokens": int(tokens), "attempts": 1},
    }
    assert tuple(result) == ATTEMPT_RESULT_FIELDS
    write_canonical(attempt_dir / RESULT_NAME, result)
    return result


def _scope(meta: Dict[str, Any], environment_id: Optional[str], model: Dict[str, Any],
           recipe_pinned: bool, recipe_reviewed: bool = True) -> Dict[str, Any]:
    """What a verdict is about: one property, one environment, one case, one sequence, one actor model."""
    return {"property_id": meta["property_id"], "environment_id": environment_id, "case_id": meta["case_id"],
            "proposal_id": meta["proposal_id"], "actor_model_sha256": canonical_sha256(dict(model)),
            "recipe_pinned": recipe_pinned, "recipe_reviewed": recipe_reviewed,
            "isolation": sandbox.isolation_record()["mode"]}


def not_scheduled(recipe_path: Path, run_id: str, reason: str, *,
                  artifacts_root: Optional[Path] = None, finding_id: Optional[str] = None) -> Dict[str, Any]:
    """Record a finding that was not scheduled: NOT_TESTED / NOT_SCHEDULED, verdict null."""
    return run_attempt(recipe_path, None, run_id, artifacts_root=artifacts_root,
                       scheduled=False, not_scheduled_reason=reason, finding_id=finding_id)


def _null_manifest(attempt_dir: Path, meta: Dict[str, Any], entries: List[Dict[str, Any]],
                   route_a_summary: Optional[Dict[str, Any]], decision: Dict[str, Any],
                   scope: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Manifest for an attempt that stopped with a null verdict (no replays ran).

    It records the attempt metadata and the reason; the validator will list it
    as invalid (no route B runs), which is correct: nothing was established.
    """
    try:
        body = {
            **meta,
            "trusted_set": {"sha256": meta["trusted_set_sha256"], "entries": entries},
            "routes": {
                "A": None if route_a_summary is None else {
                    "label": ROUTE_A, "confirms": False, "completed": route_a_summary.get("completed"),
                    "violated": route_a_summary.get("violated"), "time_policy": route_a_summary.get("time_policy")},
                "B": [],
            },
            "decision": {"verdict": decision["verdict"], "reason_code": decision["reason_code"],
                         "explanation": decision["explanation"], "checks": decision["checks"],
                         "scope": scope, "stage": "null_verdict"},
        }
        write_manifest(attempt_dir, body)
        errors = validate(attempt_dir)
        return {"path": _display(attempt_dir / MANIFEST_NAME), "sha256": sha256_file(attempt_dir / MANIFEST_NAME),
                "hash_algorithm": "sha256", "valid": not errors, "errors": errors}
    except OSError:
        return None


def load_manifest(result: Dict[str, Any]) -> Dict[str, Any]:
    """Read the evidence manifest an AttemptResult points to (path is repo-relative or absolute)."""
    path = Path(result["evidence_manifest_ref"]["path"])
    if not path.is_absolute():
        path = REPO_ROOT / path
    return json.loads(path.read_text(encoding="utf-8"))
