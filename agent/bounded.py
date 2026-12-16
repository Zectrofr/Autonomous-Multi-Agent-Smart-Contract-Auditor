"""Bounded test agent (P3.2).

For one job (one finding on one approved fixture) the agent asks a model for
a data-only check proposal, hands it to the P1 verifier and, if no violation
was established, feeds the verifier's reason back for the next try. Limits:
max_tries, max_tokens (prompt + completion over the job) and time_s (wall
time over the job). Setup and oracle are the trusted recipe's; the model can
only submit deploy / call steps sent from the actor account.

The model's own claims are never read as results. The only verdict is the
AttemptResult that verification.attempt.run_attempt returns, and CONFIRMED
requires the independent oracle plus two fresh replays there.

Generation context: the target source, the property, the finding, the actor
model and the proposal format. Reference proposals, reference check code and
test data are never put in the prompt.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from evidence.canonical import sha256_bytes, write_canonical
from verification import verdicts as V
from verification.attempt import load_manifest, run_attempt
from verification.properties import oracle_module
from verification.recipe import REPO_ROOT, load_recipe
from verification.toolchain import SOLC_VERSION

from . import jobs as J
from .outcome import ends_job, pick_outcome, try_label
from .providers import (CHARS_PER_TOKEN_ESTIMATE, PromptTooLarge, Provider, ProviderTimeout,
                        ProviderUnavailable)

PROMPT_TEMPLATE = "p5-proposal-v2"  # v2: stricter format section + worked example (B5-2)
DEFAULT_BUDGET = {"max_tries": 3, "max_tokens": 24000, "time_s": 900, "max_tokens_per_call": 2048}

SYSTEM = """You write check proposals for a smart-contract verifier.
A check proposal is a JSON object that a verifier executes on a local test chain against ONE target contract.
Your goal: find a sequence of transactions, sent by an unprivileged actor account, that violates the stated property.
You do not decide the result. The verifier runs your steps, a trusted oracle checks the property, and two fresh replays must agree.

Proposal format (JSON, no comments):
{
  "schema": "amasca.proposal/v1",
  "property_id": "<the property id you are given>",
  "description": "<one sentence>",
  "steps": [ <step>, ... ]
}
A step is either
  {"op": "deploy", "source": "<File>.sol", "contract": "<ContractName>", "args": [...], "value_wei": "<decimal>"}
or
  {"op": "call", "to": "$victim" | "$deployed:N", "function": "<name>(<types>)", "args": [...], "value_wei": "<decimal>"}
Rules:
- Every transaction is sent from the actor account. Never add from/sender fields.
- args are JSON strings: decimal integers ("1000"), 0x addresses, or placeholders "$victim" (target address), "$actor" (actor address), "$deployed:N" (address of the N-th contract you deployed, from 0). Booleans may be true/false.
- Supported ABI types: address, uint256, bool. Never write uint, int or other aliases.
- "function" is the exact signature: name, then the parameter types only, comma separated, no spaces, no parameter names, e.g. "transfer(address,uint256)" or "withdraw()".
- value_wei is optional. When present it is a JSON STRING of decimal digits in wei: "1000000000000000000" for one ether, "0" for none. Never a JSON number (1000000000000000000), never a unit word ("1 ether", "1e18", "1 gwei"), never hex.
- Step count must not exceed the actor's max_steps.
- Never put contract bytecode in args; deploy helper contracts with a deploy step.
- If you deploy a helper contract, give its full Solidity source in a ```solidity block whose first line is
  // file: <File>.sol
  Use pragma solidity 0.8.28; and no imports. Cheatcodes, vm.*, and test libraries are rejected.
Worked example of the format only (a made-up target, not a hint about yours):
```json
{
  "schema": "amasca.proposal/v1",
  "property_id": "EXAMPLE-01",
  "description": "Deploy a helper, send one ether through it, then call the target directly.",
  "steps": [
    {"op": "deploy", "source": "Helper.sol", "contract": "Helper", "args": ["$victim"], "value_wei": "0"},
    {"op": "call", "to": "$deployed:0", "function": "run(uint256)", "args": ["2"], "value_wei": "1000000000000000000"},
    {"op": "call", "to": "$victim", "function": "setLimit(address,uint256)", "args": ["$actor", "500"]}
  ]
}
```
Answer with exactly one ```json block holding the proposal, plus one ```solidity block per deployed file. No other code blocks."""


def _property_text(property_id: str) -> str:
    mod = oracle_module(property_id)
    doc = (mod.__doc__ or "").strip().split("\n\n")
    body = doc[1] if len(doc) > 1 else ""
    return f"{property_id}: {mod.TITLE}\n{' '.join(body.split())}"


# The model sees code, not commentary. Benchmark sources carry labels in comments (SmartBugs
# "// <yes> <report> CLASS", "@vulnerable_at_lines", inline notes such as "an underflow can be
# caused here"), so every comment is removed. Newlines are kept, so line numbers still match the
# scanner's locations; string literals are left untouched.
def prompt_source(text: str) -> str:
    """The target source as the model sees it: all comments blanked, line numbers preserved."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("\n" * text.count("\n", i, j))
            i = j
        else:
            out.append(c)
            i += 1
    return "\n".join(line.rstrip() for line in "".join(out).split("\n"))


_DECL = re.compile(r"^[ \t]*(?:abstract[ \t]+)?(contract|library|interface)[ \t]+([A-Za-z_][A-Za-z0-9_]*)"
                   r"([^{;]*)\{", re.M)
_USING = re.compile(r"\busing\s+([A-Za-z_][A-Za-z0-9_]*)\s+for\b")


def _declarations(src: str) -> Dict[str, Tuple[int, int, str, List[str]]]:
    """name -> (start, end, kind, bases) for each top-level contract / library / interface of a
    comment-free source; braces inside string literals are skipped."""
    out: Dict[str, Tuple[int, int, str, List[str]]] = {}
    for m in _DECL.finditer(src):
        if any(m.start() < e and m.start() > s for s, e, _, _ in out.values()):
            continue                                  # nested match inside an earlier declaration
        depth, i, n = 0, m.end() - 1, len(src)
        while i < n:
            c = src[i]
            if c in "\"'":
                j = i + 1
                while j < n and src[j] != c and src[j] != "\n":
                    j += 2 if src[j] == "\\" else 1
                i = j
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        head = m.group(3)
        bases = [re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)", b).group(1) for b in head.split(" is ", 1)[1].split(",")
                 if re.match(r"\s*[A-Za-z_]", b)] if " is " in f" {head}" else []
        out[m.group(2)] = (m.start(), i + 1, m.group(1), bases)
    return out


def excerpt_source(src: str, contract: str) -> Optional[Tuple[str, List[str]]]:
    """The target contract, every contract it inherits from (transitively) and every library a kept
    declaration uses (`using L for`), in source order. None if the target is not found. Returns the
    excerpt and the names of the omitted declarations."""
    decls = _declarations(src)
    if contract not in decls:
        return None
    keep, todo = set(), [contract]
    while todo:
        name = todo.pop()
        if name in keep or name not in decls:
            continue
        keep.add(name)
        s, e, _, bases = decls[name]
        todo += bases + _USING.findall(src[s:e])
    pragma = "\n".join(ln for ln in src.splitlines() if ln.strip().startswith("pragma "))
    parts = [src[decls[nm][0]:decls[nm][1]] for nm in sorted(keep, key=lambda k: decls[k][0])]
    body = "\n\n".join(re.sub(r"\n\s*\n+", "\n", p) for p in parts)
    return (pragma + "\n\n" + body).strip(), sorted(set(decls) - keep)


def build_prompt(recipe, finding: Dict[str, Any], feedback: List[str],
                 max_chars: Optional[int] = None) -> Tuple[str, str]:
    """System and user prompt. With max_chars, a prompt longer than that shows an excerpt of the target
    source (target contract, its base contracts and the libraries it uses) instead of the whole file."""
    system, user = _build_prompt(recipe, finding, feedback, None)
    if max_chars is None or len(system) + len(user) <= max_chars:
        return system, user
    full = prompt_source((REPO_ROOT / recipe["target"]["source"]).read_text(encoding="utf-8"))
    ex = excerpt_source(full, recipe["target"]["contract"])
    if ex is None:
        return system, user
    return _build_prompt(recipe, finding, feedback, ex)


def _build_prompt(recipe, finding: Dict[str, Any], feedback: List[str],
                  excerpt: Optional[Tuple[str, List[str]]]) -> Tuple[str, str]:
    target_src = prompt_source((REPO_ROOT / recipe["target"]["source"]).read_text(encoding="utf-8"))
    src_note = "Comments are removed; line numbers are kept"
    if excerpt is not None:
        target_src, omitted = excerpt
        src_note = ("Excerpt: the target contract, the contracts it inherits from and the libraries it uses; "
                    "comments removed; line numbers are NOT kept"
                    + (f"; omitted declarations: {', '.join(omitted)}" if omitted else ""))
    actor = recipe.actor_model
    loc = finding.get("location") or {}
    user = [
        f"Property to violate:\n{_property_text(recipe['property_id'])}",
        f"Scanner finding: category={finding['category']}, contract={loc.get('contract')}, "
        f"function={loc.get('function')}, lines={loc.get('lines')}, scanner={finding['scanner'].get('name')}"
        f"{'/' + finding['scanner']['check'] if finding['scanner'].get('check') else ''}",
        f"Target contract `{recipe['target']['contract']}` (address $victim), compiled with solc "
        f"{recipe['target'].get('solc') or SOLC_VERSION}, already deployed and funded by honest users "
        f"before your steps run. {src_note}:\n```solidity\n{target_src}\n```",
        f"Your own contracts are compiled with solc {SOLC_VERSION} (`pragma solidity {SOLC_VERSION};`); "
        f"call the target through an interface or a low-level call.",
        f"Actor: unprivileged account, balance {int(actor['funding_wei']) // 10**18} ether, "
        f"max_steps={actor['max_steps']}, gas per transaction {actor['gas_per_tx']}. "
        f"No impersonation, no storage or balance edits, no node management.",
    ]
    if feedback:
        user.append("Earlier tries and what the verifier reported (fix the cause, do not repeat it):\n"
                    + "\n".join(feedback))
    user.append(f"Write the proposal now. property_id must be \"{recipe['property_id']}\".")
    return SYSTEM, "\n\n".join(user)


_BLOCK = re.compile(r"```([A-Za-z]*)\s*\n(.*?)```", re.S)
_FILE = re.compile(r"^\s*//\s*file:\s*([A-Za-z0-9_]+\.sol)\s*$", re.M)
_CONTRACT = re.compile(r"\bcontract\s+([A-Za-z_][A-Za-z0-9_]*)")


def normalize_proposal(proposal: Dict[str, Any]) -> List[str]:
    """The only lossless normalisation (B5-2): a non-negative JSON integer value_wei becomes its
    decimal string. Nothing else is changed: floats, unit words, hex and negative numbers stay as
    written, so the verifier rejects them. Never guesses units. Returns one note per change."""
    notes: List[str] = []
    steps = proposal.get("steps")
    if not isinstance(steps, list):
        return notes
    for i, step in enumerate(steps):
        if not isinstance(step, dict) or "value_wei" not in step:
            continue
        v = step["value_wei"]
        if type(v) is int and v >= 0:       # bool is excluded by the exact type check
            step["value_wei"] = str(v)
            notes.append(f"step {i}: value_wei JSON integer {v} -> decimal string")
    return notes


def parse_response(text: str) -> Tuple[Optional[Dict[str, Any]], Dict[str, str], Optional[str]]:
    """Returns (proposal dict or None, {file name: solidity source}, parse problem).
    Use parse_response_ex for the normalisation notes."""
    proposal, files, problem, _ = parse_response_ex(text)
    return proposal, files, problem


def parse_response_ex(text: str) -> Tuple[Optional[Dict[str, Any]], Dict[str, str], Optional[str], List[str]]:
    """parse_response plus the list of lossless normalisations applied (normalize_proposal)."""
    proposal = None
    files: Dict[str, str] = {}
    blocks = _BLOCK.findall(text)
    for lang, body in blocks:
        if lang.lower() == "json" or (proposal is None and body.lstrip().startswith("{")):
            try:
                obj = json.loads(body)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict) and proposal is None:
                proposal = obj
    sol = [body for lang, body in blocks if lang.lower() in ("solidity", "sol")]
    deploy_sources = [s.get("source") for s in (proposal or {}).get("steps", []) or []
                      if isinstance(s, dict) and s.get("op") == "deploy"]
    for body in sol:
        m = _FILE.search(body)
        name = m.group(1) if m else None
        if name is None:
            c = _CONTRACT.search(body)
            cand = f"{c.group(1)}.sol" if c else None
            name = cand if cand in deploy_sources else (deploy_sources[0] if len(deploy_sources) == 1 else cand)
        if name:
            files[name] = body
    if proposal is None:
        stripped = text.strip()
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                proposal = obj
        except json.JSONDecodeError:
            pass
    problem = None if proposal is not None else "no JSON proposal object found in the model output"
    notes = normalize_proposal(proposal) if proposal is not None else []
    return proposal, files, problem, notes


def _feedback_line(n: int, result: Dict[str, Any], note: str = "") -> str:
    expl = note
    if not expl:
        try:
            m = load_manifest(result)
            expl = m.get("decision", {}).get("explanation", "")
            for b in (m.get("routes") or {}).get("B") or []:
                if b.get("oracle_reason"):
                    expl += f" | oracle: {b['oracle_reason']}"
                    break
        except (OSError, KeyError, TypeError, ValueError):
            expl = ""
    return f"- try {n}: {result['execution_status']} / {result['verdict']} / {result['reason_code']}: {expl[:600]}"


def _attempt_dir(artifacts_root: Path, run_id: str, attempt_id: str) -> Path:
    return Path(artifacts_root) / run_id / "verification" / attempt_id


def _clear_partial(adir: Path) -> None:
    """An attempt dir without attempt_result.json was interrupted: move it aside, keep it."""
    if adir.exists():
        stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        adir.rename(adir.with_name(f"{adir.name}.interrupted-{stamp}"))


def run_job(store: J.JobStore, job_id: str, provider: Provider, finding: Dict[str, Any], *,
            run_id: str, artifacts_root: Path) -> Dict[str, Any]:
    """Run (or resume) one job until DONE / FAILED / CANCELLED / back to PENDING for retry."""
    job = store.get(job_id)
    if job["state"] in J.TERMINAL:
        return job
    if job["state"] == J.PENDING:
        job = store.transition(job, J.RUNNING, f"start (retry {job['retries']})")
    budget = {**DEFAULT_BUDGET, **job["budget"]}
    recipe = load_recipe(REPO_ROOT / job["recipe"])
    agent_dir = Path(artifacts_root) / run_id / "agent" / job_id
    t_start = time.perf_counter()
    base_wall = job["resources"]["wall_time_ms"]

    def elapsed_s() -> float:
        return base_wall / 1000 + (time.perf_counter() - t_start)

    def save_wall() -> None:
        j = store.get(job_id)
        j["resources"]["wall_time_ms"] = int(elapsed_s() * 1000)
        store.save(j)

    feedback = [f["feedback"] for f in job["tries"] if f.get("feedback")]
    stop_note = ""
    infra_failure = False
    while True:
        job = store.get(job_id)
        if job.get("cancel_requested"):
            stop_note = "cancelled"
            break
        counted = [t for t in job["tries"] if t["execution_status"] != "INFRA_ERROR"]
        if counted and ends_job(counted[-1].get("label") or try_label(counted[-1])):
            stop_note = stop_note or ("confirmed" if counted[-1]["verdict"] == V.CONFIRMED
                                      else "replays violated, pending review")
            break
        if len(counted) >= budget["max_tries"]:
            stop_note = "max_tries reached"
            break
        used = job["resources"]["prompt_tokens"] + job["resources"]["completion_tokens"]
        if used >= budget["max_tokens"]:
            stop_note = "token budget exhausted"
            break
        remaining = budget["time_s"] - elapsed_s()
        n = len(job["tries"]) + 1
        attempt_id = f"{job_id}.t{n}"
        tdir = agent_dir / f"t{n}"
        adir = _attempt_dir(artifacts_root, run_id, attempt_id)
        ident = None
        entry: Dict[str, Any] = {"n": n, "attempt_id": attempt_id, "prompt_tokens": 0,
                                 "completion_tokens": 0, "llm_calls": 0, "verifier_ms": 0}

        # A finished attempt on disk (crash after verification) is adopted, never re-run.
        existing = J.find_existing_result(adir)
        if existing is None:
            _clear_partial(adir)
        if existing is None and remaining <= 0:
            if counted:
                stop_note = "time budget exhausted"
                break
            existing = run_attempt(REPO_ROOT / job["recipe"], None, run_id, artifacts_root=artifacts_root,
                                   attempt_id=attempt_id, finding_id=job["finding_id"], scheduled=False,
                                   null_code=V.TIME_BUDGET_EXCEEDED,
                                   not_scheduled_reason=f"job time budget {budget['time_s']}s spent before a try")
            stop_note = "time budget exhausted"
        if existing is None:
            per_call = int(min(budget["max_tokens_per_call"], budget["max_tokens"] - used))
            ctx = getattr(provider, "context_tokens", None)
            max_chars = (ctx - per_call) * CHARS_PER_TOKEN_ESTIMATE if ctx else None
            system, user = build_prompt(recipe, finding, feedback, max_chars=max_chars)
            prompt_sha = sha256_bytes((system + "\n\n" + user).encode("utf-8"))
            comp_path = tdir / "completion.json"
            generator: Dict[str, Any] = {"kind": "model", "prompt_template": PROMPT_TEMPLATE,
                                         "prompt_sha256": prompt_sha, "job_id": job_id, "try": n}
            if comp_path.is_file():                       # model answered before a crash: reuse it
                comp = json.loads(comp_path.read_text(encoding="utf-8"))
            else:
                write_canonical(tdir / "prompt.json", {"template": PROMPT_TEMPLATE, "system": system,
                                                       "user": user, "sha256": prompt_sha})
                try:
                    ident = provider.identity()
                    c = provider.complete(system, user, max_tokens=per_call, timeout_s=remaining)
                except PromptTooLarge as exc:
                    # Not sent: the backend would truncate it. Unsupported here, never a negative; the
                    # same source gives the same size on every try, so the job stops.
                    generator.update(ident or {"provider": provider.name})
                    generator["error"] = str(exc)[:500]
                    res = run_attempt(REPO_ROOT / job["recipe"], None, run_id, artifacts_root=artifacts_root,
                                      attempt_id=attempt_id, finding_id=job["finding_id"], scheduled=False,
                                      null_code=V.UNSUPPORTED_TARGET,
                                      not_scheduled_reason=f"prompt does not fit the model context: {exc}",
                                      generator=generator)
                    entry.update(execution_status=res["execution_status"], verdict=res["verdict"],
                                 reason_code=res["reason_code"], llm_calls=0,
                                 result_path=res["evidence_manifest_ref"]["path"] if res["evidence_manifest_ref"] else None)
                    store.record_try(job, entry)
                    save_wall()
                    stop_note = f"prompt does not fit the model context: {exc}"
                    break
                except (ProviderTimeout, ProviderUnavailable) as exc:
                    timed_out = isinstance(exc, ProviderTimeout)
                    generator.update(ident or {"provider": provider.name})
                    generator["error"] = str(exc)[:500]
                    res = run_attempt(REPO_ROOT / job["recipe"], None, run_id, artifacts_root=artifacts_root,
                                      attempt_id=attempt_id, finding_id=job["finding_id"], scheduled=False,
                                      null_code=V.TIME_BUDGET_EXCEEDED if timed_out else V.ENVIRONMENT_FAILURE,
                                      not_scheduled_reason=f"model call failed: {exc}", generator=generator)
                    entry.update(execution_status=res["execution_status"], verdict=res["verdict"],
                                 reason_code=res["reason_code"], llm_calls=1,
                                 result_path=res["evidence_manifest_ref"]["path"] if res["evidence_manifest_ref"] else None)
                    store.record_try(job, entry)
                    save_wall()
                    if timed_out:
                        stop_note = "model call exceeded the time budget"
                    else:
                        infra_failure = True
                        stop_note = f"provider unavailable: {exc}"
                    break
                comp = {"text": c.text, "provider": c.provider, "model_id": c.model_id,
                        "model_version": c.model_version, "prompt_tokens": c.prompt_tokens,
                        "completion_tokens": c.completion_tokens, "token_count_method": c.token_count_method,
                        "wall_time_ms": c.wall_time_ms, "params": c.params, "prompt_sha256": prompt_sha,
                        "response_sha256": sha256_bytes(c.text.encode("utf-8"))}
                write_canonical(comp_path, comp)
                (tdir / "response.txt").write_text(c.text, encoding="utf-8", newline="\n")
            generator.update({k: comp[k] for k in ("provider", "model_id", "model_version", "token_count_method",
                                                   "params", "response_sha256")})
            proposal, files, problem, normalizations = parse_response_ex(comp["text"])
            if normalizations:
                generator["normalizations"] = normalizations     # recorded in the attempt manifest
            pdir = tdir / "proposal"
            pdir.mkdir(parents=True, exist_ok=True)
            ppath = pdir / "proposal.json"
            if proposal is not None:
                proposal.setdefault("schema", "amasca.proposal/v1")
                proposal.setdefault("property_id", recipe["property_id"])
                proposal["proposal_id"] = attempt_id
                proposal["author"] = f"model:{comp['provider']}:{comp['model_id']}"
                ppath.write_text(json.dumps(proposal, indent=2), encoding="utf-8", newline="\n")
            else:
                ppath.write_text(comp["text"], encoding="utf-8", newline="\n")   # verifier rejects it
            for name, body in files.items():
                (pdir / name).write_text(body, encoding="utf-8", newline="\n")
            tokens = int(comp["prompt_tokens"]) + int(comp["completion_tokens"])
            existing = run_attempt(REPO_ROOT / job["recipe"], ppath, run_id, artifacts_root=artifacts_root,
                                   attempt_id=attempt_id, finding_id=job["finding_id"],
                                   generator=generator, tokens=tokens)
            entry.update(prompt_tokens=comp["prompt_tokens"], completion_tokens=comp["completion_tokens"],
                         llm_calls=1, parse_problem=problem, normalizations=normalizations)
        entry.update(execution_status=existing["execution_status"], verdict=existing["verdict"],
                     reason_code=existing["reason_code"],
                     verifier_ms=existing["resources"]["wall_time_ms"],
                     result_path=(existing["evidence_manifest_ref"] or {}).get("path"))
        entry["label"] = try_label(entry)
        entry["feedback"] = _feedback_line(n, existing, entry.get("parse_problem") or "")
        feedback.append(entry["feedback"])
        store.record_try(job, entry)
        save_wall()
        if existing["execution_status"] == "INFRA_ERROR":   # verifier-side infrastructure: retry the job
            infra_failure = True
            stop_note = f"verifier environment failure on try {n}"
            break
        if stop_note:
            break

    return _finish(store, job_id, stop_note, infra_failure)


def _pick_outcome(tries: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    return pick_outcome(tries)


def _finish(store: J.JobStore, job_id: str, note: str, infra_failure: bool) -> Dict[str, Any]:
    job = store.get(job_id)
    if infra_failure and job["retries"] < job["max_retries"]:
        job["retries"] += 1
        return store.transition(job, J.PENDING, f"retry scheduled: {note}")
    best = _pick_outcome(job["tries"])
    if best is not None:
        store.set_outcome(job, {k: best.get(k) for k in ("attempt_id", "execution_status", "verdict",
                                                         "reason_code", "result_path", "label")}
                          | {"attempt_ids": [t["attempt_id"] for t in job["tries"]]})
        job = store.get(job_id)
    if note == "cancelled":
        return store.transition(job, J.CANCELLED, "cancel honoured between tries")
    if infra_failure:
        return store.transition(job, J.FAILED, f"retries exhausted: {note}")
    return store.transition(job, J.DONE, note or "confirmed")
