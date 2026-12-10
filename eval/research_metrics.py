"""Offline evaluation of a frozen, independently labelled candidate pool."""
from collections import Counter, defaultdict
from dataclasses import asdict
from itertools import groupby
import math
import random

from eval.harness import prediction_metrics, top_k_summary


def number(x):
    if type(x) not in (int, float) or not math.isfinite(x) or x < 0:
        raise ValueError("expected a finite non-negative measurement")
    return x


def unique(rows, key):
    result = {}
    for r in rows:
        k = r[key]
        if not isinstance(k, (str, int)) or isinstance(k, bool) or not str(k).strip() or k in result:
            raise ValueError(f"invalid or duplicate {key}")
        result[k] = r
    return result


def ratio(a, b):
    return a / b if b else None


def average_precision(ranked):
    """Step area under PR curve. Process equal scores together."""
    known = [(score, y) for score, y in ranked if y is not None and score is not None]
    positives = sum(y for _, y in known)
    if not 0 < positives < len(known):
        return None
    seen = hits = area = 0
    for _, group in groupby(known, key=lambda item: item[0]):
        labels = [y for _, y in group]
        hits += sum(labels)
        seen += len(labels)
        area += sum(labels) * hits / seen
    return area / positives


def evaluate(pool, ids):
    """Validation thresholds and independent review must be supplied by the caller."""
    rows = unique(pool["rows"], "finding_id")
    if not rows or set(rows) != set(ids) or pool["frozen"] is not True:
        raise ValueError("frozen pool must cover the complete input cohort")
    methods = pool["thresholds"]
    if not methods or pool["threshold_split"] != "validation":
        raise ValueError("validation thresholds required")
    for threshold in methods.values():
        number(threshold)
    families = defaultdict(list)
    excluded = set(pool["train_families"]) | set(pool["validation_families"])
    if set(pool["train_families"]) & set(pool["validation_families"]):
        raise ValueError("training/validation leakage")
    for fid, row in sorted(rows.items()):
        family = row["family_id"]
        if not family or family in excluded or row["split"] != "test" or row.get("fixture"):
            raise ValueError("family leakage or ineligible row")
        if set(row["scores"]) != set(methods):
            raise ValueError("inconsistent methods; use null for abstention")
        for value in row["scores"].values():
            if value is not None:
                number(value)
        y = row.get("label") if (row.get("review_status") == "APPROVED" and
                                 row.get("independent") is True and row.get("scope_id") and
                                 row.get("review_ref")) else None
        families[family].append((fid, y, row))
    results = {}
    for method, threshold in methods.items():
        order = sorted((item for group in families.values() for item in group),
                       key=lambda t: (t[2]["scores"][method] is None, -(t[2]["scores"][method] or 0), t[0]))
        scores = [r["scores"][method] for _, _, r in order]
        labels = [y for _, y, _ in order]
        pred = [s >= threshold if s is not None else None for s in scores]
        m = prediction_metrics(labels, pred)
        n = sum(s is not None for s in scores)
        top = {}
        for k in (10, 25, 50, 100):
            part = top_k_summary(labels[:n], k)
            part["recall_known_candidate_pool"] = ratio(sum(y == 1 for y in labels[:min(k, n)]),
                                                       labels.count(1))
            top[str(k)] = part
        results[method] = dict(asdict(m), threshold=threshold, precision=m.precision, recall=m.recall,
                               f1=ratio(2*m.tp, 2*m.tp+m.fp+m.fn), coverage=m.label_coverage,
                               fpr=m.false_positive_rate(negative_universe_reviewed=pool.get("reviewed_negatives") is True),
                               pr_auc=average_precision(zip(scores, labels)), top_k=top,
                               scored_known=sum(y is not None for y in labels[:n]))
    # Resample whole families, using the same draw for every method.
    draws = defaultdict(list)
    if len(families) >= 2:
        rng = random.Random(42)
        counts = {}
        for name, threshold in methods.items():
            counts[name] = []
            for items in families.values():
                positives = [row["scores"][name] for _, y, row in items if y == 1]
                hits = sum(s is not None and s >= threshold for s in positives)
                counts[name].append((hits, len(positives)))
        for _ in range(1000):
            indices = rng.choices(range(len(families)), k=len(families))
            for name, pairs in counts.items():
                hit, pos = map(sum, zip(*(pairs[i] for i in indices)))
                if pos:
                    draws[name].append(hit / pos)
    for name, metrics in results.items():
        d = sorted(draws[name])
        metrics["recall_ci95"] = [d[int(p*(len(d)-1))] for p in (.025, .975)] if d else None
        metrics["valid_draws"] = len(d)
    return results


def execution(attempts, index, audit=None):
    unique(attempts, "finding_id")  # Member 1 exports one final outcome per finding.
    records = unique(attempts, "attempt_id")
    sides = unique(index["attempts"], "attempt_id")
    if set(records) != set(sides) or index["count"] != len(records):
        raise ValueError("attempt index mismatch")
    jobs = []
    for key, row in records.items():
        side = sides[key]
        if side["finding_id"] != row["finding_id"]:
            raise ValueError("attempt finding mismatch")
        if side["decision"] not in {"job", "unsupported", "not_scheduled"}:
            raise ValueError("invalid dispatch decision")
        if side["decision"] == "job":
            jobs.append(row)
    def total(field):
        values = [(r.get("resources") or {}).get(field) for r in jobs]
        return sum(map(number, values)) if values and None not in values else None
    result = dict(run_id=index["run_id"], exported=len(records), jobs=len(jobs),
                  decisions=Counter(s["decision"] for s in sides.values()),
                  timeouts=sum(r["execution_status"] == "TIMEOUT" or r["reason_code"] == "TIME_BUDGET_EXCEEDED" for r in jobs), reasons=Counter(r["reason_code"] for r in attempts),
                  statuses=Counter(r["execution_status"] for r in attempts),
                  verdicts=Counter(r.get("verdict") or "NO_VERDICT" for r in jobs),
                  resources={k: total(k) for k in ("attempts", "tokens", "wall_time_ms", "cost_usd")},
                  rows=[dict(attempt_id=k, finding_id=r["finding_id"], verdict=r.get("verdict"),
                             reason=r["reason_code"], evidence=sides[k].get("manifest_path"),
                             valid=sides[k].get("manifest_valid")) for k, r in records.items()])
    if audit is None:
        result["limitation"] = "Need independent root-cause audit, replay outcomes, known bugs and frozen budget."
        return result
    reviews = unique(audit["jobs"], "attempt_id")
    if (audit["run_id"] != index["run_id"] or set(reviews) != {r["attempt_id"] for r in jobs}
            or not audit["budget"] or audit["independent"] is not True):
        raise ValueError("audit scope mismatch")
    roots = set()
    claimed = correct = replayed = passed = reviewed = 0
    for job in jobs:
        k = job["attempt_id"]
        review = reviews[k]
        if type(review["fixture"]) is not bool or review.get("replay_passed") not in (True, False, None):
            raise ValueError("invalid audit flags")
        if review["fixture"] or sides[k].get("recipe_review_status") == "n/a (fixture)":
            continue
        if review.get("replay_passed") is not None:
            replayed += 1
            passed += review["replay_passed"] is True
        if job["verdict"] == "CONFIRMED":
            claimed += 1
            if type(review.get("confirmed")) is not bool or not review.get("review_ref"):
                continue
            reviewed += 1
            if (sides[k].get("manifest_valid") is True and sides[k].get("manifest_path")
                    and sides[k].get("recipe_review_status") == "REVIEWED" and review.get("replay_passed") is True
                    and review.get("confirmed") is True and review.get("root_id") and review.get("review_ref")):
                roots.add(review["root_id"])
                correct += 1
    known = set(audit["known_exploitable"])
    benchmark = set(audit["benchmark_ids"])
    result["audit"] = dict(budget=audit["budget"], distinct_confirmed=len(roots),
                           confirmed_claims=correct, claims=claimed, replayed=replayed, replay_passed=passed,
                           reviewed_claims=reviewed, confirmation_precision=ratio(correct, reviewed) if reviewed == claimed else None, replay_rate=ratio(passed, replayed),
                           known_exploitable=len(known), known_recall=ratio(len(roots & known), len(known)),
                           benchmark_total=len(benchmark), end_to_end_recall=ratio(len(roots & benchmark), len(benchmark)))
    return result
