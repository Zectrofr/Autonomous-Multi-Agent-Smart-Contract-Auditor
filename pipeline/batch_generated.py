"""Batch runner for generated targets (the learning-loop step for P5.1+).

For each generated recipe (verification.generate) the runner:
  1. runs AGENT_SEEDS independent agent seeds on the ORIGINAL contract through pipeline.run (one job at a
     time, model warm-up before the first job), writing one export per seed;
  2. accepts the recipe with verification.generated_validate (policy automated-validation-v2): it replays each
     seed's strongest violating sequence on the CONTROL, checks the five criteria, marks AUTO_VALIDATED,
     writes the trusted lock, and runs the confirm step (CONFIRMED on the pinned original) which exports its
     attempt;
  3. after all targets, builds the next evidence.labels snapshot (train-split POSITIVE labels now reach
     training).

Resumable: a seed whose export exists is skipped; an accepted recipe is not re-accepted. One batch keeps one
provider / model and one seed list. The real run uses the 14B provider; tests use a scripted provider.

    python -m pipeline.batch_generated --run-id ID --gen-dirs artifacts/generated/gen-... [...] \
        [--provider ollama] [--model qwen2.5-coder:14b] [--seeds 7 2] [--artifacts-root DIR] [--no-labels]
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
import time
import traceback
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from evidence.canonical import write_canonical
from verification.attempt import DEFAULT_ARTIFACTS

BATCH_SCHEMA = "amasca.generated-batch/v1"
SUMMARY_NAME = "generated-batch-summary.json"
AGENT_SEEDS = (7, 2)


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _has_export(d: Path) -> bool:
    return (d / "export" / "attempts.jsonl").is_file() and (d / "export" / "index.json").is_file()


def run_generated_batch(run_id: str, gen_dirs: List[Path], *, seeds=AGENT_SEEDS,
                        provider_factory: Optional[Callable[[int], Any]] = None, stages=None,
                        run_fn: Optional[Callable[..., Dict[str, Any]]] = None,
                        accept_fn: Optional[Callable[..., Dict[str, Any]]] = None,
                        artifacts_root: Optional[Path] = None, labels_root: Optional[Path] = None,
                        build_labels: bool = True, top_k: int = 5, budget: Optional[Dict[str, Any]] = None,
                        log=print) -> Dict[str, Any]:
    """Run seeds + acceptance for each generated recipe, then build the next label snapshot."""
    from agent.targets import generated_target
    if run_fn is None:
        from pipeline.run import run as run_fn            # noqa: N806
    if accept_fn is None:
        from verification.generated_validate import accept as accept_fn   # noqa: N806
    root = Path(artifacts_root) if artifacts_root else DEFAULT_ARTIFACTS
    batch_dir = root / run_id
    batch_dir.mkdir(parents=True, exist_ok=True)
    summary_path = batch_dir / SUMMARY_NAME
    prior = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    entries: Dict[str, Dict[str, Any]] = {e["gen_id"]: e for e in prior.get("entries", [])}

    for gen_dir in gen_dirs:
        gen_dir = Path(gen_dir)
        gid = gen_dir.name
        tgt = generated_target(gen_dir / "recipe.json")
        e = entries.get(gid) or {"gen_id": gid, "category": tgt.category if tgt else None, "seeds": {}}
        entries[gid] = e
        seed_dirs = []
        for s in seeds:
            seed_id = f"{gid}-s{s}"
            seed_dir = batch_dir / seed_id
            seed_dirs.append(seed_dir)
            if _has_export(seed_dir):
                e["seeds"][str(s)] = "exported (resumed)"
                continue
            log(f"[{run_id}] {gid} seed {s} ...")
            prov = provider_factory(s) if provider_factory else None
            try:
                run_fn(tgt.source_path, run_id=seed_id, top_k=top_k, provider=prov, stages=stages,
                       artifacts_root=batch_dir, budget=budget, targets=[tgt], generate=False)
                e["seeds"][str(s)] = "exported" if _has_export(seed_dir) else "no_export"
            except Exception as exc:  # noqa: BLE001 - recorded, never a verdict
                e["seeds"][str(s)] = f"crashed: {type(exc).__name__}: {str(exc)[:200]}"
                e["traceback"] = traceback.format_exc()[-2000:]
        # acceptance (idempotent: an accepted recipe stays accepted; accept re-checks and confirms)
        try:
            rep = accept_fn(gen_dir, seed_dirs, artifacts_root=batch_dir, run_id=f"{gid}-confirm")
            e["accept"] = {"qualifies": rep["qualifies"], "failed": rep["failed"], "marked": rep["marked"],
                           "confirm": (rep.get("confirm") or {}).get("confirmed") if rep.get("confirm") else None}
        except Exception as exc:  # noqa: BLE001
            e["accept"] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
            e["traceback"] = traceback.format_exc()[-2000:]
        _save(summary_path, entries, run_id, seeds, build_labels=None)

    labels = None
    if build_labels:
        from evidence.labels import DEFAULT_LABELS_ROOT, build_snapshot
        exports = [p.parent for p in batch_dir.glob("*/export/attempts.jsonl") if (p.parent / "index.json").is_file()]
        if exports:
            man = build_snapshot(sorted(exports), artifacts_root=root,
                                 labels_root=labels_root or DEFAULT_LABELS_ROOT,
                                 note=f"pipeline.batch_generated {run_id}: {len(exports)} exports "
                                      f"({len(gen_dirs)} generated recipes, seeds {list(seeds)})")
            labels = {"version": man["version"], "path": man["path"], "counts": man["counts"],
                      "exports": len(exports)}
    _save(summary_path, entries, run_id, seeds, build_labels=labels)
    return json.loads(summary_path.read_text(encoding="utf-8"))


def _save(path: Path, entries: Dict[str, Any], run_id: str, seeds, build_labels) -> None:
    out = {"schema": BATCH_SCHEMA, "run_id": run_id, "seeds": list(seeds), "updated_at": _now(),
           "entries": list(entries.values()),
           "status_counts": dict(sorted(Counter(
               ("accepted" if (e.get("accept") or {}).get("qualifies") else "not_accepted")
               for e in entries.values()).items()))}
    if build_labels is not None:
        out["labels"] = build_labels
    write_canonical(path, out)


def _gen_dirs_from_selection(selection_dir: Path, corpus: Path, out_root: Path, limit: Optional[int],
                             minutes: float, log=print) -> List[Path]:
    """Generate recipes for the selected candidates of a selection snapshot (reads the corpus). Returns the
    gen dirs that were built; skips (with reasons) are counted by pipeline.select_generated.dry_run_generate."""
    from pipeline.select_generated import dry_run_generate
    rows = [json.loads(ln) for ln in (Path(selection_dir) / "selection.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    selected = [r for r in rows if r.get("selected")]
    from pipeline import select_generated as S
    report = dry_run_generate(selected, S.SCAN_RESULTS, limit=limit or len(selected), minutes=minutes,
                              out_root=out_root, log=log)
    log(f"generation over selection: {json.dumps(report['skip_reasons'])}")
    return sorted(p.parent for p in Path(out_root).glob("*/recipe.json"))


def main(argv=None) -> int:
    from pipeline.run import DEFAULT_OLLAMA_MODEL
    ap = argparse.ArgumentParser(prog="python -m pipeline.batch_generated", description=__doc__.splitlines()[0])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--gen-dirs", nargs="*", type=Path, default=None)
    ap.add_argument("--selection", type=Path, default=None, help="a selection snapshot dir (generate from it)")
    ap.add_argument("--corpus", type=Path, default=Path("C:/MajorProject/corpus"))
    ap.add_argument("--gen-out", type=Path, default=None, help="where generated recipes are written")
    ap.add_argument("--gen-minutes", type=float, default=30.0)
    ap.add_argument("--provider", default="ollama", choices=["ollama", "anthropic"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--seeds", nargs="+", type=int, default=list(AGENT_SEEDS))
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--artifacts-root", type=Path, default=None)
    ap.add_argument("--labels-root", type=Path, default=None)
    ap.add_argument("--no-labels", action="store_true")
    a = ap.parse_args(argv)
    if a.model is None and a.provider == "ollama":
        a.model = DEFAULT_OLLAMA_MODEL
    from verification.generate import GENERATED_DIR
    gen_dirs = a.gen_dirs
    if gen_dirs is None and a.selection is not None:
        gen_dirs = _gen_dirs_from_selection(a.selection, a.corpus, a.gen_out or GENERATED_DIR, None, a.gen_minutes)
    if not gen_dirs:
        print("no generated recipes to run (pass --gen-dirs or --selection)", file=sys.stderr)
        return 2
    from agent.providers import make_provider

    def provider_factory(seed):
        return make_provider(a.provider, a.model, seed=seed) if a.provider == "ollama" else make_provider(a.provider, a.model)
    summary = run_generated_batch(a.run_id, gen_dirs, seeds=tuple(a.seeds), provider_factory=provider_factory,
                                  artifacts_root=a.artifacts_root, labels_root=a.labels_root,
                                  build_labels=not a.no_labels, top_k=a.top_k)
    print(json.dumps({"run_id": a.run_id, "status_counts": summary.get("status_counts"),
                      "labels": summary.get("labels")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
