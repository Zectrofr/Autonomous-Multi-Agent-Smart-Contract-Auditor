"""Durable job state machine (P3.1).

One JSON file per job under artifacts/<run_id>/jobs/, replaced atomically on
every change, so a crash leaves either the old or the new state, never half.

States and the only legal transitions:

    PENDING  -> RUNNING | CANCELLED
    RUNNING  -> DONE | PENDING (retry / recovered) | FAILED | CANCELLED
    DONE, FAILED, CANCELLED are terminal.

A job holds at most one outcome. Each try records its deterministic
attempt_id; a try whose attempt_result.json is already on disk is adopted on
resume instead of being run (or verified) a second time.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

PENDING, RUNNING, DONE, FAILED, CANCELLED = "PENDING", "RUNNING", "DONE", "FAILED", "CANCELLED"
TERMINAL = (DONE, FAILED, CANCELLED)
_ALLOWED = {
    PENDING: {RUNNING, CANCELLED},
    RUNNING: {DONE, PENDING, FAILED, CANCELLED},
    DONE: set(), FAILED: set(), CANCELLED: set(),
}
JOB_SCHEMA = "amasca.job/v1"


class JobStateError(RuntimeError):
    pass


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _atomic_write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=2, sort_keys=True)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


class JobStore:
    def __init__(self, run_dir: Path):
        self.run_dir = Path(run_dir)
        self.dir = self.run_dir / "jobs"

    def path(self, job_id: str) -> Path:
        return self.dir / f"{job_id}.json"

    # ---- create / read ---------------------------------------------------
    def create(self, *, job_id: str, run_id: str, finding_id: str, case_id: str, recipe: str,
               rank: int, budget: Dict[str, Any], max_retries: int = 2) -> Dict[str, Any]:
        p = self.path(job_id)
        if p.exists():                       # idempotent: planning twice never duplicates a job
            return self.get(job_id)
        job = {
            "schema": JOB_SCHEMA, "job_id": job_id, "run_id": run_id, "finding_id": finding_id,
            "case_id": case_id, "recipe": recipe, "rank": rank, "state": PENDING,
            "created_at": _now(), "updated_at": _now(), "retries": 0, "max_retries": max_retries,
            "cancel_requested": False, "budget": dict(budget), "tries": [], "outcome": None,
            "resources": {"wall_time_ms": 0, "prompt_tokens": 0, "completion_tokens": 0,
                          "llm_calls": 0, "tries": 0, "verifier_ms": 0},
            "history": [{"at": _now(), "from": None, "to": PENDING, "note": "created"}],
        }
        _atomic_write(p, job)
        return job

    def get(self, job_id: str) -> Dict[str, Any]:
        return json.loads(self.path(job_id).read_text(encoding="utf-8"))

    def all(self) -> List[Dict[str, Any]]:
        if not self.dir.exists():
            return []
        jobs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(self.dir.glob("*.json"))]
        return sorted(jobs, key=lambda j: (j["rank"], j["job_id"]))

    def save(self, job: Dict[str, Any]) -> None:
        job["updated_at"] = _now()
        _atomic_write(self.path(job["job_id"]), job)

    # ---- transitions -------------------------------------------------------
    def transition(self, job: Dict[str, Any], to: str, note: str = "") -> Dict[str, Any]:
        frm = job["state"]
        if to not in _ALLOWED[frm]:
            raise JobStateError(f"{job['job_id']}: {frm} -> {to} is not allowed")
        job["state"] = to
        job["history"].append({"at": _now(), "from": frm, "to": to, "note": note})
        self.save(job)
        return job

    def recover(self) -> List[str]:
        """After a crash: RUNNING jobs go back to PENDING (their finished tries are kept)."""
        moved = []
        for job in self.all():
            if job["state"] == RUNNING:
                self.transition(job, PENDING, "recovered after interrupted run")
                moved.append(job["job_id"])
        return moved

    def request_cancel(self, job_id: str) -> Dict[str, Any]:
        job = self.get(job_id)
        if job["state"] in TERMINAL:
            return job
        if job["state"] == PENDING:
            return self.transition(job, CANCELLED, "cancelled before start")
        job["cancel_requested"] = True       # RUNNING: the runner stops before its next try
        job["history"].append({"at": _now(), "from": RUNNING, "to": RUNNING, "note": "cancel requested"})
        self.save(job)
        return job

    def cancel_requested(self, job_id: str) -> bool:
        return bool(self.get(job_id).get("cancel_requested"))

    # ---- tries and outcome ---------------------------------------------------
    def _fresh(self, job: Dict[str, Any]) -> Dict[str, Any]:
        """Re-read the job so a concurrent change (e.g. a cancel request) is never overwritten."""
        fresh = self.get(job["job_id"])
        job.clear()
        job.update(fresh)
        return job

    def record_try(self, job: Dict[str, Any], entry: Dict[str, Any]) -> None:
        job = self._fresh(job)
        if any(t["attempt_id"] == entry["attempt_id"] for t in job["tries"]):
            return                           # already recorded: never duplicate
        job["tries"].append(entry)
        r = job["resources"]
        r["tries"] = len(job["tries"])
        for k in ("prompt_tokens", "completion_tokens", "llm_calls", "verifier_ms"):
            r[k] += int(entry.get(k) or 0)
        self.save(job)

    def set_outcome(self, job: Dict[str, Any], outcome: Dict[str, Any]) -> None:
        job = self._fresh(job)
        if job["outcome"] is not None and job["outcome"]["attempt_id"] != outcome["attempt_id"]:
            raise JobStateError(f"{job['job_id']} already has an outcome")
        job["outcome"] = outcome
        self.save(job)


def summary(jobs: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    jobs = list(jobs)
    states: Dict[str, int] = {}
    verdicts: Dict[str, int] = {}
    totals = {"wall_time_ms": 0, "prompt_tokens": 0, "completion_tokens": 0, "llm_calls": 0,
              "tries": 0, "verifier_ms": 0}
    for j in jobs:
        states[j["state"]] = states.get(j["state"], 0) + 1
        key = (j["outcome"] or {}).get("verdict") or (j["outcome"] or {}).get("reason_code") or "no outcome"
        verdicts[key] = verdicts.get(key, 0) + 1
        for k in totals:
            totals[k] += int(j["resources"].get(k) or 0)
    return {"jobs": len(jobs), "states": states, "outcomes": verdicts, "resources": totals}


def find_existing_result(attempt_dir: Path) -> Optional[Dict[str, Any]]:
    p = Path(attempt_dir) / "attempt_result.json"
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return None
