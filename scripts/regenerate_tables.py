"""Rebuild every results table from raw records (P7.2).

    python scripts/regenerate_tables.py [--p62 RUN_ID] [--p53 RUN_ID] [--p63 RUN_ID] [--models RUN]
                                        [--artifacts-root DIR] [--out docs/results]

Inputs are only the raw records under artifacts/<RUN_ID>/records/ (written by `python -m pipeline.arms records`
and `replay`, or by the P5.3 / P6.3 runners). Output: one markdown file per table set under --out. The output is
deterministic (sorted rows, fixed formatting, no timestamps), so a rerun on the same records is byte-identical.
Unknown outcomes are their own column; nothing unknown is counted as a negative.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STRATA = {"clean": "case", "transformed": "variant"}
LOSS_COLS = ["confirmed", "scanner_miss", "scan_unknown", "rank_exclusion", "generation_failure",
             "verifier_failure", "exec_unknown"]
SCAN_OK = ("findings", "zero_findings")


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


def wilson(k: float, n: int, z: float = 1.96) -> str:
    if n == 0:
        return "n/a"
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{p:.2f} [{max(0.0, c - h):.2f}, {min(1.0, c + h):.2f}]"


def fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:.2f}"


def table(head: List[str], rows: List[List[Any]]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


# ------------------------------------------------------------------ P6.2 / P7.2 ------------
def order(pool: List[Dict[str, Any]], key: Optional[str], rng: Optional[random.Random] = None) -> List[Dict[str, Any]]:
    base = sorted(pool, key=lambda r: (r["target"], r["finding_id"]))
    if key is None:
        rng.shuffle(base)
        return base
    return sorted(base, key=lambda r: -(r[key] if r[key] is not None else float("-inf")))


def select(ordered: List[Dict[str, Any]], k: Optional[int]) -> Dict[str, str]:
    taken: Dict[str, str] = {}
    for r in ordered:
        if not r["executable"] or r["target"] in taken:
            continue
        if k is not None and len(taken) >= k:
            break
        taken[r["target"]] = r["finding_id"]
    return taken


def stage_of(t: Dict[str, Any], sel: Dict[str, str], outcome: Dict[Tuple[str, str, int], str], seed: int) -> str:
    if t["scan_status"] not in SCAN_OK:
        return "scan_unknown"
    if t["executable_findings"] == 0:
        return "scanner_miss"
    if t["target"] not in sel:
        return "rank_exclusion"
    return outcome.get((t["target"], sel[t["target"]], seed), "exec_unknown")


def losses(targets: List[Dict[str, Any]], sel: Dict[str, str], outcome, seed: int) -> Counter:
    c = Counter({k: 0 for k in LOSS_COLS})
    for t in targets:
        if t["side"] == "faulty":
            c[stage_of(t, sel, outcome, seed)] += 1
    return c


def p62_tables(rec: Path) -> str:
    meta = json.loads((rec / "meta.json").read_text(encoding="utf-8"))
    targets = read_jsonl(rec / "targets.jsonl")
    pool = read_jsonl(rec / "pool.jsonl")
    attempts = read_jsonl(rec / "attempts.jsonl")
    replays = read_jsonl(rec / "fresh_replay.jsonl")
    seeds = list(meta["seeds"])
    outcome = {(a["target"], a["finding_id"], a["seed"]): a["class"] for a in attempts}
    att = {(a["target"], a["finding_id"], a["seed"]): a for a in attempts}
    rc = meta["random_control"]
    out = ["# P6.2 / P7.2 results (regenerated from raw records)", "",
           f"Freeze record sha256 `{meta['freeze_sha256']}`; matrix: {meta['matrix']}; seeds {seeds}; "
           f"primary budget K {json.dumps(meta['budget_k'], sort_keys=True)}; runner `{meta['runner']}`.",
           "Records: " + ", ".join(f"`{n}` sha256 `{sha(rec / n)[:16]}`" for n in
                                   ("targets.jsonl", "pool.jsonl", "attempts.jsonl", "fresh_replay.jsonl")) + ".",
           "", "Unknown outcomes (scan unknown, execution unknown) are their own columns and are never negatives. "
           "Labels: faulty side POSITIVE, patched side NEGATIVE within the case's property scope.", ""]

    # T1 matrix
    rows = []
    for s, kind in STRATA.items():
        for side in ("faulty", "patched"):
            ts = [t for t in targets if t["kind"] == kind and t["side"] == side]
            rows.append([s, side, len(ts), sum(1 for t in ts if t["scan_status"] in SCAN_OK),
                         sum(1 for t in ts if t["scan_status"] not in SCAN_OK),
                         sum(t["findings"] for t in ts), sum(1 for t in ts if t["executable_findings"] > 0)])
    out += ["## T1. Frozen matrix and scanner coverage", "",
            table(["stratum", "side", "targets", "scanned", "scan unknown", "Slither findings",
                   "targets with a finding of their category"], rows), ""]

    # T2 prediction arms A / B
    rows = []
    for s, kind in STRATA.items():
        ts = [t for t in targets if t["kind"] == kind]
        k = meta["budget_k"][s]
        sel_b = select(order([r for r in pool if r["kind"] == kind], "c1"), k)
        for arm in ("A", "B"):
            c = Counter()
            for t in ts:
                if t["scan_status"] not in SCAN_OK:
                    c["abstain"] += 1
                    continue
                pred = t["executable_findings"] > 0 if arm == "A" else t["target"] in sel_b
                pos = t["side"] == "faulty"
                c[("TP" if pos else "FP") if pred else ("FN" if pos else "TN")] += 1
            rows.append([s, arm, c["TP"], c["FP"], c["FN"], c["TN"], c["abstain"],
                         wilson(c["TP"], c["TP"] + c["FP"]), wilson(c["TP"], c["TP"] + c["FN"])])
    out += ["## T2. Prediction arms (A scan only, B scan + C1 at budget K)", "",
            table(["stratum", "arm", "TP", "FP", "FN", "TN", "abstain (scan unknown)",
                   "precision [95 % Wilson]", "recall [95 % Wilson]"], rows), ""]

    # T3 execution arms with stage losses at K
    rows, recon_fail = [], 0
    for s, kind in STRATA.items():
        ts = [t for t in targets if t["kind"] == kind]
        spool = [r for r in pool if r["kind"] == kind]
        k = meta["budget_k"][s]
        n_in = sum(1 for t in ts if t["side"] == "faulty")
        for seed in seeds:
            for arm, key in (("C severity", "severity"), ("D C1", "c1")):
                sel = select(order(spool, key), k)
                c = losses(ts, sel, outcome, seed)
                ok = sum(c.values()) == n_in
                recon_fail += 0 if ok else 1
                fc = sum(1 for t, f in sel.items() if outcome.get((t, f, seed)) == "confirmed"
                         and next(x for x in ts if x["target"] == t)["side"] == "patched")
                jobs = len(sel)
                tok = sum((att.get((t, f, seed)) or {}).get("tokens") or 0 for t, f in sel.items())
                wall = sum((att.get((t, f, seed)) or {}).get("wall_time_ms") or 0 for t, f in sel.items())
                rows.append([s, seed, arm, jobs, n_in] + [c[x] for x in LOSS_COLS] +
                            ["yes" if ok else "NO", fc, tok, f"{wall / 1000:.0f}"])
            rng = random.Random(f"{rc['seed']}:{s}:{seed}")
            acc, fcs, bad = Counter(), 0, 0
            for _ in range(rc["permutations"]):
                sel = select(order(spool, None, rng), k)
                c = losses(ts, sel, outcome, seed)
                bad += 0 if sum(c.values()) == n_in else 1
                acc.update(c)
                fcs += sum(1 for t, f in sel.items() if outcome.get((t, f, seed)) == "confirmed"
                           and next(x for x in ts if x["target"] == t)["side"] == "patched")
            recon_fail += bad
            n = rc["permutations"]
            rows.append([s, seed, "C random (mean)", fmt(round(min(k, len({r['target'] for r in spool if r['executable']})), 2)),
                         n_in] + [fmt(round(acc[x] / n, 2)) for x in LOSS_COLS] +
                        ["yes" if bad == 0 else f"NO ({bad})", fmt(round(fcs / n, 2)), "-", "-"])
    out += ["## T3. Execution arms at budget K: stage losses over faulty targets", "",
            "in = confirmed + scanner miss + scan unknown + rank exclusion + generation failure + verifier failure "
            "+ execution unknown. Random control: mean over the seeded permutations (each permutation reconciles).",
            "",
            table(["stratum", "seed", "arm", "jobs", "in (faulty)"] + [x.replace("_", " ") for x in LOSS_COLS] +
                  ["reconciles", "patched confirmed", "tokens", "wall s"], rows), "",
            f"Reconciliation: {'all rows reconcile' if recon_fail == 0 else f'{recon_fail} row(s) / permutation(s) do NOT reconcile'}.",
            ""]

    # T4 yield curve
    rows = []
    for s, kind in STRATA.items():
        ts = {t["target"]: t for t in targets if t["kind"] == kind}
        spool = [r for r in pool if r["kind"] == kind]
        kmax = len({r["target"] for r in spool if r["executable"]})
        for k in range(1, kmax + 1):
            row = [s, k]
            for key in ("severity", "c1"):
                sel = select(order(spool, key), k)
                vals = [sum(1 for t, f in sel.items() if ts[t]["side"] == "faulty"
                            and outcome.get((t, f, seed)) == "confirmed") for seed in seeds]
                row.append(fmt(round(sum(vals) / len(vals), 2)))
            rng = random.Random(f"{rc['seed']}:curve:{s}:{k}")
            tot = 0
            for _ in range(rc["permutations"]):
                sel = select(order(spool, None, rng), k)
                tot += sum(sum(1 for t, f in sel.items() if ts[t]["side"] == "faulty"
                               and outcome.get((t, f, seed)) == "confirmed") for seed in seeds) / len(seeds)
            row.append(fmt(round(tot / rc["permutations"], 2)))
            rows.append(row)
    out += ["## T4. Distinct confirmed faulty targets per budget (mean over seeds)", "",
            table(["stratum", "K (jobs)", "C severity", "D C1", "C random (mean)"], rows), ""]

    # T5 clean vs transformed by family (all executable keys; arm-independent execution outcome)
    rows = []
    fams = sorted({t["base_case"] for t in targets})
    for fam in fams:
        row = [fam]
        for kind in ("case", "variant"):
            ts = [t for t in targets if t["base_case"] == fam and t["kind"] == kind and t["side"] == "faulty"]
            conf = 0
            for seed in seeds:
                conf += sum(1 for t in ts if any(outcome.get((t["target"], r["finding_id"], seed)) == "confirmed"
                                                 for r in pool if r["target"] == t["target"] and r["executable"]))
            row += [len(ts), sum(1 for t in ts if t["executable_findings"] > 0), f"{conf}/{len(ts) * len(seeds)}"]
        rows.append(row)
    out += ["## T5. Clean vs transformed by base case (faulty side, any executable finding, per seed)", "",
            table(["base case", "clean targets", "clean scanner hit", "clean confirmed (target-seeds)",
                   "transformed targets", "transformed scanner hit", "transformed confirmed (target-seeds)"], rows), ""]

    # T6 execution outcomes of every key and fresh replay
    cls = Counter((a["seed"], a["class"]) for a in attempts)
    rows = [[seed] + [cls[(seed, x)] for x in ("confirmed", "generation_failure", "verifier_failure", "exec_unknown")]
            + [sum(1 for a in attempts if a["seed"] == seed)] for seed in seeds]
    out += ["## T6. Every execution key (target, finding) per seed", "",
            table(["seed", "confirmed", "generation failure", "verifier failure", "execution unknown", "keys"], rows), ""]
    conf = [a for a in attempts if a["class"] == "confirmed"]
    matched = [r for r in replays if r.get("matched")]
    out += ["## T7. Fresh replay of every CONFIRMED attempt (P7.2: two fresh route B replays each)", "",
            f"CONFIRMED attempts: {len(conf)}; fresh-replayed: {len(replays)}; digests matched (both fresh replays "
            f"equal, equal to the recorded replays, both violated): **{len(matched)} / {len(conf)}**.", ""]
    bad = [r for r in replays if not r.get("matched")]
    missing = sorted({a["attempt_id"] for a in conf} - {r["attempt_id"] for r in replays})
    if bad or missing:
        out += [table(["attempt", "status", "fresh digests equal", "equal to recorded", "error"],
                      [[r["attempt_id"], r["status"], r.get("fresh_match_each_other"), r.get("fresh_match_recorded"),
                        (r.get("error") or "")[:120]] for r in sorted(bad, key=lambda r: r["attempt_id"])]
                      + [[m, "not replayed", "-", "-", "-"] for m in missing]), ""]
    else:
        out += ["No mismatch.", ""]
    return "\n".join(out)


# ------------------------------------------------------------------ main ------------------
def build(args) -> Dict[str, str]:
    root = Path(args.artifacts_root) if args.artifacts_root else ROOT / "artifacts"
    files: Dict[str, str] = {}
    if args.p62:
        files["p6.2-results.md"] = p62_tables(root / args.p62 / "records")
    if args.models:
        from scripts.tables_models import models_tables
        files["models-results.md"] = models_tables(root / "models" / args.models / "manifest.json")
    if args.batches:
        from scripts.tables_batches import batches_tables
        case, gen, lab = args.batches.split(",")
        files["batches-results.md"] = batches_tables(root, case, gen, lab)
    if args.compare:
        from agent.compare import summarize, table as compare_table
        runs = args.compare.split(",")
        files["model-compare-results.md"] = "\n".join([
            "# Generation model comparison, 7B vs 14B (rebuilt from the runs' records by agent.compare)", "",
            "Runs " + ", ".join(f"`{r}`" for r in runs) + ": same 36 targets and budget per run; job outcome = strongest "
            "try; 'pending review' = every fresh replay violated on an unreviewed recipe (UNCONFIRMED, never CONFIRMED).",
            "", compare_table([summarize(root / r) for r in runs]), ""])
    if args.p53:
        from scripts.tables_p53 import p53_tables
        files["p5.3-results.md"] = p53_tables(root / args.p53 / "records")
    if args.p63:
        from scripts.tables_extra import p63_tables
        files["p6.3-results.md"] = p63_tables(root / args.p63 / "records")
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--p62")
    ap.add_argument("--p53")
    ap.add_argument("--compare", help="comma-separated agent run ids for agent.compare (7B vs 14B)")
    ap.add_argument("--batches", help="CASE_BATCH,GENERATED_BATCH,LABEL_VERSION e.g. batch-20261217c,gen-batch-20261217,v5")
    ap.add_argument("--models", help="model run id under artifacts/models/ (e.g. p5-retrain-v3)")
    ap.add_argument("--p63")
    ap.add_argument("--artifacts-root")
    ap.add_argument("--out", default=str(ROOT / "docs" / "results"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in build(a).items():
        (out / name).write_text(text.rstrip("\n") + "\n", encoding="utf-8", newline="\n")
        print(f"{out / name}  sha256 {hashlib.sha256((text.rstrip(chr(10)) + chr(10)).encode()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
