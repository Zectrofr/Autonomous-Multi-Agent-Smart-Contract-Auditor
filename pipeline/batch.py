"""Batch runner: pipeline.run over every approved target, then the next verifier label snapshot.

    python -m pipeline.batch --run-id ID [--provider ollama] [--model qwen2.5-coder:14b] [--seed N]
                             [--limit N] [--dry-run] [--top-k 5] [--max-tries 3] [--time-s 180]
                             [--kinds fixture,case,variant] [--accepted-only (default) | --all-targets]
                             [--artifacts-root DIR] [--labels-root DIR] [--no-labels]

Targets (agent.targets.load_targets(include_variants=True)): the P1 fixture recipes, every base case and every
accepted (pinned or accepted) paired variant, faulty and patched side each. By default (--accepted-only)
only targets whose recipe review is accepted run (verification.recipe.reviewed: REVIEWED or AUTO_VALIDATED via
review_accepted; v1 fixture recipes count as reviewed); the others are skipped and counted by kind and side in
batch-summary.json (skipped_unaccepted). --all-targets runs every approved target. Each target's contract runs
through pipeline.run as its own run, written to artifacts/<ID>/<target>/ (report.json, export/, ...). The
full target list is passed to every run, so a variant's contract joins its own recipe by source sha256.

Resumable at target level: a target whose export (export/attempts.jsonl + index.json) exists is skipped. A
target directory without an export (an interrupted or failed run) is moved aside to <target>.incomplete-<k>
(never deleted) and run again. A target that crashes is recorded with its error in batch-summary.json and
carries no verdict; it is never a negative. --limit N runs at most N of the pending targets.

The batch keeps one provider / model / seed: resuming with different settings is refused.
At the end the next label snapshot is built (evidence.labels) from every target export of this batch,
plus the parent snapshot's sources; --no-labels skips that step.
--dry-run lists the targets (with counts by kind and side) and runs nothing, writes nothing.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
import time
import traceback
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from agent.bounded import DEFAULT_BUDGET
from agent.targets import Target, load_targets
from evidence.canonical import write_canonical
from verification.attempt import DEFAULT_ARTIFACTS

BATCH_SCHEMA = "amasca.batch-summary/v1"
SUMMARY_NAME = "batch-summary.json"
KIND_ORDER = {"fixture": 0, "case": 1, "variant": 2}


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _rel(path: Path) -> str:
    from verification.recipe import REPO_ROOT
    try:
        return Path(path).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return Path(path).as_posix()


def target_name(t: Target) -> str:
    # also the per-target pipeline run id, which the verifier restricts to [A-Za-z0-9._-]; variant ids carry "~"
    return re.sub(r"[^A-Za-z0-9._-]", "-", t.case_id.replace("~", "--"))


def enumerate_targets(targets: Optional[List[Target]] = None, kinds: Optional[List[str]] = None,
                      accepted_only: bool = False) -> List[Target]:
    tg = targets if targets is not None else load_targets(include_variants=True)
    out = [t for t in tg if (kinds is None or t.kind in kinds) and (t.reviewed or not accepted_only)]
    out.sort(key=lambda t: (KIND_ORDER.get(t.kind, 9), t.case_id))
    names = Counter(target_name(t) for t in out)
    dup = [n for n, c in names.items() if c > 1]
    if dup:
        raise ValueError(f"target names collide: {dup}")
    return out


def skipped_unaccepted(targets: List[Target], kinds: Optional[List[str]], accepted_only: bool) -> List[Target]:
    if not accepted_only:
        return []
    return [t for t in enumerate_targets(targets, kinds) if not t.reviewed]


def counts(targets: List[Target]) -> Dict[str, Any]:
    by = Counter(f"{t.kind}/{t.variant or 'unknown'}" for t in targets)
    return {"total": len(targets), "by_kind": dict(sorted(Counter(t.kind for t in targets).items())),
            "by_kind_side": dict(sorted(by.items())),
            "accepted_recipe": sum(1 for t in targets if t.reviewed)}


def has_export(tdir: Path) -> bool:
    return (tdir / "export" / "attempts.jsonl").is_file() and (tdir / "export" / "index.json").is_file()


def _move_aside(tdir: Path) -> Path:
    k = 1
    while (tdir.parent / f"{tdir.name}.incomplete-{k}").exists():
        k += 1
    dest = tdir.parent / f"{tdir.name}.incomplete-{k}"
    tdir.rename(dest)
    return dest


def _export_counts(tdir: Path) -> Dict[str, int]:
    c: Counter = Counter()
    for line in (tdir / "export" / "attempts.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            c[f"{r.get('execution_status')}/{r.get('verdict')}"] += 1
    return dict(sorted(c.items()))


def _entry(t: Target) -> Dict[str, Any]:
    return {"target": target_name(t), "case_id": t.case_id, "kind": t.kind, "side": t.variant,
            "family_id": t.family_id, "review_status": t.review_status, "recipe_accepted": t.reviewed,
            "source_id": t.source_id}


def run_batch(run_id: str, *, settings: Dict[str, Any], provider=None, stages=None,
              run_fn: Optional[Callable[..., Dict[str, Any]]] = None, targets: Optional[List[Target]] = None,
              kinds: Optional[List[str]] = None, limit: Optional[int] = None, accepted_only: bool = True,
              artifacts_root: Optional[Path] = None, labels_root: Optional[Path] = None, build_labels: bool = True,
              top_k: int = 5, budget: Optional[Dict[str, Any]] = None,
              label_kwargs: Optional[Dict[str, Any]] = None, log=print) -> Dict[str, Any]:
    """Run every pending target; returns the batch summary. provider / stages / run_fn are injectable."""
    root = Path(artifacts_root) if artifacts_root else DEFAULT_ARTIFACTS
    batch_dir = root / run_id
    all_targets = targets if targets is not None else load_targets(include_variants=True)
    todo = enumerate_targets(all_targets, kinds, accepted_only)
    skipped = skipped_unaccepted(all_targets, kinds, accepted_only)
    summary_path = batch_dir / SUMMARY_NAME

    prior: Dict[str, Any] = {}
    if summary_path.is_file():
        prior = json.loads(summary_path.read_text(encoding="utf-8"))
        if prior.get("settings") != settings:
            raise ValueError(f"{summary_path} was written with other settings {prior.get('settings')}; "
                             f"use a new --run-id (one batch = one provider / model / seed)")
    entries: Dict[str, Dict[str, Any]] = {e["target"]: e for e in prior.get("entries", [])}
    summary: Dict[str, Any] = {"schema": BATCH_SCHEMA, "run_id": run_id, "settings": settings,
                               "started_at": prior.get("started_at") or _now(), "targets": counts(todo),
                               "accepted_only": accepted_only,
                               "skipped_unaccepted": {**counts(skipped),
                                                      "targets": [target_name(t) for t in skipped]},
                               "entries": [], "labels": prior.get("labels")}

    def save() -> None:
        summary["updated_at"] = _now()
        summary["entries"] = [entries[n] for n in (target_name(t) for t in todo) if n in entries]
        summary["status_counts"] = dict(sorted(Counter(e["status"] for e in summary["entries"]).items()))
        write_canonical(summary_path, summary)

    if run_fn is None:
        from pipeline.run import run as run_fn   # noqa: N806 - the real single-contract runner
    batch_dir.mkdir(parents=True, exist_ok=True)
    ran = 0
    for t in todo:
        name = target_name(t)
        tdir = batch_dir / name
        if has_export(tdir):
            e = entries.get(name) or {**_entry(t), "status": "exported"}
            e.setdefault("export_counts", _export_counts(tdir))
            e["resumed_skip"] = True
            entries[name] = e
            continue
        if limit is not None and ran >= limit:
            entries.setdefault(name, {**_entry(t), "status": "pending"})
            continue
        e = {**_entry(t), "status": "running", "started_at": _now()}
        if tdir.exists():
            try:
                e["moved_aside"] = _move_aside(tdir).name
            except OSError as exc:
                e.update(status="crashed", error=f"could not move the incomplete run aside: {exc}",
                         note="no verdict: unknown, not a negative")
                entries[name] = e
                save()
                continue
        entries[name] = e
        save()
        log(f"[{run_id}] {name} ({t.kind}/{t.variant}) ...")
        t0 = time.perf_counter()
        ran += 1
        try:
            rep = run_fn(t.source_path, run_id=name, top_k=top_k, provider=provider, stages=stages,
                         artifacts_root=batch_dir, budget=budget, targets=all_targets)
            bad = [s["stage"] for s in (rep or {}).get("stages", []) if s.get("status") in ("failed", "timeout")]
            e["failed_stages"] = bad
            if has_export(tdir):
                e["status"] = "exported"
                e["export_counts"] = _export_counts(tdir)
            else:
                e.update(status="no_export", note="the run finished without an export: unknown, not a negative")
        except Exception as exc:  # noqa: BLE001 - recorded, never a verdict
            e.update(status="crashed", error=f"{type(exc).__name__}: {str(exc)[:2000]}",
                     traceback=traceback.format_exc()[-3000:], note="no verdict: unknown, not a negative")
        e["ms"] = int((time.perf_counter() - t0) * 1000)
        e["finished_at"] = _now()
        save()
        log(f"[{run_id}] {name}: {e['status']} ({e['ms']} ms)")

    save()
    pending = [e for e in summary["entries"] if e["status"] not in ("exported",)]
    if build_labels:
        exports = [batch_dir / target_name(t) / "export" for t in todo if has_export(batch_dir / target_name(t))]
        if exports:
            from evidence.labels import DEFAULT_LABELS_ROOT, build_snapshot
            man = build_snapshot(exports, artifacts_root=root, labels_root=labels_root or DEFAULT_LABELS_ROOT,
                                 note=f"pipeline.batch {run_id}: {len(exports)} target exports, "
                                      f"{len(pending)} target(s) without export",
                                 **(label_kwargs or {}))
            summary["labels"] = {"version": man["version"], "path": man["path"], "counts": man["counts"],
                                 "exports": len(exports), "targets_without_export": len(pending)}
        else:
            summary["labels"] = {"version": None, "note": "no target export yet; no snapshot built"}
        save()
    return summary


def build_parser() -> argparse.ArgumentParser:
    from pipeline.run import DEFAULT_OLLAMA_MODEL
    ap = argparse.ArgumentParser(prog="python -m pipeline.batch", description=__doc__.splitlines()[0])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--provider", default="ollama", choices=["ollama", "anthropic"])
    ap.add_argument("--model", default=None, help=f"default for ollama: {DEFAULT_OLLAMA_MODEL}")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--limit", type=int, default=None, help="run at most N pending targets")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--max-tries", type=int, default=DEFAULT_BUDGET["max_tries"])
    ap.add_argument("--time-s", type=float, default=DEFAULT_BUDGET["time_s"])
    ap.add_argument("--max-tokens", type=int, default=DEFAULT_BUDGET["max_tokens"])
    ap.add_argument("--kinds", default="fixture,case,variant")
    sel = ap.add_mutually_exclusive_group()
    sel.add_argument("--accepted-only", dest="all_targets", action="store_false", default=False,
                     help="default: run only targets whose recipe review is accepted")
    sel.add_argument("--all-targets", dest="all_targets", action="store_true",
                     help="also run targets with an unaccepted (UNREVIEWED) recipe")
    ap.add_argument("--artifacts-root", type=Path, default=None)
    ap.add_argument("--labels-root", type=Path, default=None)
    ap.add_argument("--no-labels", action="store_true")
    return ap


def main(argv=None, *, targets: Optional[List[Target]] = None) -> int:
    from pipeline.run import DEFAULT_OLLAMA_MODEL
    a = build_parser().parse_args(argv)
    if a.model is None and a.provider == "ollama":
        a.model = DEFAULT_OLLAMA_MODEL
    kinds = [k.strip() for k in a.kinds.split(",") if k.strip()]
    root = a.artifacts_root or DEFAULT_ARTIFACTS
    all_targets = targets if targets is not None else load_targets(include_variants=True)
    accepted_only = not a.all_targets
    todo = enumerate_targets(all_targets, kinds, accepted_only)
    skipped = skipped_unaccepted(all_targets, kinds, accepted_only)
    if a.dry_run:
        done = [t for t in todo if has_export(root / a.run_id / target_name(t))]
        for t in todo:
            mark = "done" if t in done else "todo"
            print(f"{mark}  {t.kind:8s} {t.variant:8s} {target_name(t):48s} {t.review_status or '-':15s} {_rel(t.source_path)}")
        for t in skipped:
            print(f"skip  {t.kind:8s} {t.variant:8s} {target_name(t):48s} {t.review_status or '-':15s} (recipe review not accepted)")
        c = counts(todo)
        print(json.dumps({**c, "accepted_only": accepted_only, "selected": c,
                          "skipped_unaccepted": counts(skipped), "already_exported": len(done),
                          "would_run": len(todo) - len(done) if a.limit is None
                          else min(a.limit, len(todo) - len(done))}, indent=2))
        return 0
    from agent.providers import make_provider
    from pipeline.stages import RealStages
    provider = (make_provider(a.provider, a.model, seed=a.seed) if a.provider == "ollama"
                else make_provider(a.provider, a.model))
    settings = {"provider": a.provider, "model": a.model, "seed": a.seed, "top_k": a.top_k,
                "max_tries": a.max_tries, "time_s": a.time_s, "max_tokens": a.max_tokens, "kinds": kinds,
                "accepted_only": accepted_only}
    summary = run_batch(a.run_id, settings=settings, provider=provider,
                        stages=RealStages(None, DEFAULT_ARTIFACTS / "models"), targets=all_targets, kinds=kinds,
                        accepted_only=accepted_only, limit=a.limit, artifacts_root=a.artifacts_root, labels_root=a.labels_root,
                        build_labels=not a.no_labels, top_k=a.top_k,
                        budget={"max_tries": a.max_tries, "time_s": a.time_s, "max_tokens": a.max_tokens})
    print(json.dumps({"run_id": a.run_id, "selected": summary["targets"],
                      "skipped_unaccepted": {k: v for k, v in summary["skipped_unaccepted"].items() if k != "targets"},
                      "status_counts": summary.get("status_counts"),
                      "labels": summary.get("labels")}, indent=2))
    return 0 if not any(e["status"] == "crashed" for e in summary["entries"]) else 1


if __name__ == "__main__":
    sys.exit(main())
