"""One verification attempt: route A simulation + two route B replays + manifest + verdict.

Outputs go to <artifacts_root>/<run_id>/verification/<attempt_id>/ and an
existing attempt directory is never reused or overwritten. The returned
AttemptResult (schema 0.1.0-proposal) is also written as attempt_result.json
next to manifest.json and references the manifest by sha256.
"""

from __future__ import annotations

import datetime as _dt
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
from .forge_route import FORGE_TIMEOUT_S, ROUTE_A, ForgePolicyViolation, ForgeRouteError, run_route_a
from .policy import check_proposal
from .properties import oracle_id
from .proposal import ProposalError, load_proposal
from .recipe import REPO_ROOT, RecipeError, load_recipe
from .replay import ROUTE_B, run_once
from .toolchain import EVM_VERSION, ToolchainMissing, versions
from .trusted_set import set_sha256, trusted_set_entries

SCHEMA_VERSION = "0.1.0-proposal"
DEFAULT_ARTIFACTS = REPO_ROOT / "artifacts"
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


def run_attempt(recipe_path: Path, proposal_path: Path, run_id: str, *,
                artifacts_root: Optional[Path] = None, route_a: bool = True,
                replays: int = REQUIRED_REPLAYS, forge_timeout: int = FORGE_TIMEOUT_S) -> Dict[str, Any]:
    t0 = time.perf_counter()
    if not _SAFE_ID.match(run_id or ""):
        raise ValueError("run_id must match [A-Za-z0-9][A-Za-z0-9._-]{0,99}")
    recipe = load_recipe(recipe_path)          # trusted input: a bad recipe is a programming error
    root = Path(artifacts_root) if artifacts_root else DEFAULT_ARTIFACTS
    attempt_id = _new_attempt_id(recipe["case_id"], Path(proposal_path).stem)
    attempt_dir = root / run_id / "verification" / attempt_id
    attempt_dir.mkdir(parents=True, exist_ok=False)   # never overwrite another attempt

    pid = recipe["property_id"]
    the_oracle_id = oracle_id(pid)
    entries = trusted_set_entries(pid, recipe.path)
    ts_sha = set_sha256(entries)
    model = recipe.actor_model
    result: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "attempt_id": attempt_id,
        "run_id": run_id,
        "finding_id": recipe["finding_id"],
        "case_id": recipe["case_id"],
        "fixture": bool(recipe["fixture"]),
        "property_id": pid,
        "oracle_id": the_oracle_id,
        "trusted_set_sha256": ts_sha,
        "actor_privileges": dict(model),
        "budget": {"max_steps": model["max_steps"], "gas_per_tx": model["gas_per_tx"],
                   "forge_timeout_s": forge_timeout, "replays": replays},
        "seed": None,
        "created_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
    }
    route_a_summary: Optional[Dict[str, Any]] = None
    runs: List[Dict[str, Any]] = []
    manifest_ref: Optional[Dict[str, Any]] = None
    environment_id: Optional[str] = None

    try:
        # ---- inputs: copy trusted set + proposal into the attempt ------------
        try:
            proposal = load_proposal(proposal_path)
        except (ProposalError, ValueError) as exc:
            raise _Null(V.POLICY_REJECTED, f"proposal rejected: {exc}")
        result.update(proposal_id=proposal.data["proposal_id"],
                      generator={"kind": "hand-authored", "author": proposal.data.get("author"),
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
            target = compile_contract(REPO_ROOT / recipe["target"]["source"], recipe["target"]["contract"])
            built, rejection = check_proposal(proposal)
        except CompileError as exc:
            raise _Null(V.COMPILATION_FAILED, str(exc))
        result["generator"]["generated_code_sha256"] = sorted({a.source_sha256 for _, a in built})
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
            except (ForgeRouteError, subprocess.TimeoutExpired) as exc:
                route_a_summary = {"route": ROUTE_A, "completed": False, "violated": None,
                                   "error": str(exc)[:2000], "confirms": False,
                                   "timeout": isinstance(exc, subprocess.TimeoutExpired)}
                write_canonical(attempt_dir / "route_a" / "route_a_result.json", route_a_summary)

        # ---- route B: fresh Anvil replays ----------------------------------------
        for n in range(1, replays + 1):
            runs.append(run_once(recipe, proposal, attempt_dir / "route_b" / f"run-{n}", n))

        environment = {
            "solc": tool_versions["solc"], "evm_version": EVM_VERSION,
            "foundry": {k: tool_versions[k] for k in ("anvil", "forge", "cast")},
            "python": platform.python_version(), "platform": platform.system(),
            "anvil_args": runs[0]["anvil_argv_without_port"] if runs else None,
            "forge_effective_config": (route_a_summary or {}).get("effective_config"),
        }
        environment_id = "env:sha256:" + canonical_sha256(environment)
        comparison = {
            "runs": len(runs), "violated": [r["violated"] for r in runs],
            "observation_digests": [r["observation_digest"] for r in runs],
            "digests_match": len({r["observation_digest"] for r in runs}) == 1,
            "attribution_ok": [r["attribution_ok"] for r in runs],
            "evidence_complete": [r["evidence_complete"] for r in runs],
            "route_a": None if route_a_summary is None else
            {"completed": route_a_summary.get("completed"), "violated": route_a_summary.get("violated")},
        }
        write_canonical(attempt_dir / "replay_comparison.json", comparison)
        provisional = decide(runs, route_a_summary, [])

        # ---- manifest -------------------------------------------------------
        def files_under(d: Path) -> List[Dict[str, Any]]:
            return [ref(attempt_dir, p) for p in sorted(d.rglob("*")) if p.is_file()] if d.exists() else []

        rel_recipe = _display(recipe.path)
        rel_prop = _display(proposal.path)
        body = {
            "run_id": run_id, "attempt_id": attempt_id, "created_at": result["created_at"],
            "case_id": recipe["case_id"], "finding_id": recipe["finding_id"], "fixture": result["fixture"],
            "property_id": pid, "oracle_id": the_oracle_id, "trusted_set_sha256": ts_sha,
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
                          "foundry": environment["foundry"], "python": environment["python"]},
            "environment_id": environment_id, "environment": environment,
            "actor_model": dict(model),
            "proposal_id": proposal.data["proposal_id"],
            "setup_audit": {
                "route_A": (route_a_summary or {}).get("setup_audit"),
                "route_B": [{"run": r["run"], "entries": r["setup_audit"]} for r in runs],
            },
            "routes": {
                "A": None if route_a_summary is None else {
                    "label": ROUTE_A, "confirms": False, "completed": route_a_summary.get("completed"),
                    "violated": route_a_summary.get("violated"), "files": files_under(attempt_dir / "route_a")},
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
            "verifier_result_pre_validation": {k: provisional[k] for k in ("verdict", "reason_code", "explanation")},
            "replay_command": f"python -m verification.run --recipe {rel_recipe} --proposal {rel_prop} "
                              f"--run-id <new-run-id>",
            "validate_command": f"python -m evidence.validate {_display(attempt_dir)}",
        }
        write_manifest(attempt_dir, body)
        manifest_errors = validate(attempt_dir)
        decision = decide(runs, route_a_summary, manifest_errors)
        manifest_ref = {"path": _display(attempt_dir / MANIFEST_NAME),
                        "sha256": sha256_file(attempt_dir / MANIFEST_NAME), "hash_algorithm": "sha256",
                        "valid": not manifest_errors, "errors": manifest_errors}
        status = V.EXECUTED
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
    except subprocess.TimeoutExpired as exc:
        decision = {"verdict": None, "reason_code": V.TIME_BUDGET_EXCEEDED, "explanation": str(exc)[:2000], "checks": {}}
        status = V.EXECUTION_STATUS_FOR_NULL[V.TIME_BUDGET_EXCEEDED]
    except (ToolchainMissing, RpcError, OSError) as exc:
        decision = {"verdict": None, "reason_code": V.ENVIRONMENT_FAILURE, "explanation": str(exc)[:2000], "checks": {}}
        status = V.EXECUTION_STATUS_FOR_NULL[V.ENVIRONMENT_FAILURE]

    V.check_pair(decision["verdict"], decision["reason_code"])
    result.update({
        "execution_status": status,
        "verdict": decision["verdict"],
        "reason_code": decision["reason_code"],
        "explanation": decision["explanation"],
        "decision_checks": decision["checks"],
        "environment_id": environment_id,
        "evidence_manifest_ref": manifest_ref,
        "routes": {
            "A": None if route_a_summary is None else {
                "label": ROUTE_A, "completed": route_a_summary.get("completed"),
                "violated": route_a_summary.get("violated"), "confirms": False},
            "B": [{"label": ROUTE_B, "run": r["run"], "violated": r["violated"],
                   "attribution_ok": r["attribution_ok"], "evidence_complete": r["evidence_complete"],
                   "observation_digest": r["observation_digest"]} for r in runs],
        },
        "resources": {"wall_time_ms": int((time.perf_counter() - t0) * 1000), "tokens": 0, "attempts": 1},
        "attempt_dir": _display(attempt_dir),
    })
    write_canonical(attempt_dir / RESULT_NAME, result)
    return result
