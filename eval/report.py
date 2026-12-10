"""Build an offline research report from scoped exports. See docs/member2/report.md."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
from collections import Counter
from itertools import combinations
from pathlib import Path

from eval.research_metrics import evaluate, execution, number, ratio, unique

ROOT = Path(__file__).resolve().parents[1]


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


class Inputs:
    def __init__(self):
        self.hashes = {}

    def read(self, path, name):
        data = path.read_bytes()
        if name in self.hashes:
            raise ValueError("duplicate input name: " + name)
        self.hashes[name] = hashlib.sha256(data).hexdigest()
        return data.decode("utf-8-sig").replace("\r\n", "\n")

    def lines(self, path, name):
        return [json.loads(s) for s in self.read(path, name).splitlines() if s.strip()]


def published(inputs):
    # Isolated historical results, never used as ground truth for the loaded cohort.
    name = "docs/member1/p43-first-training-handoff.md"
    text = inputs.read(ROOT / name, name)
    section = text.split("### Setting unmatched_as_0", 1)[1].split("**test_curated**: pool ", 1)[1]
    size, families, pos, neg, unk, draws = map(int, re.findall(r"\d+", section.splitlines()[0]))
    methods = {}
    table = [s.strip("|").split("|") for s in section.split("\n\n")[1].splitlines()]
    for row in table[2:]:
        metrics = {}
        for key, cell in zip(table[0][1:], row[1:], strict=True):
            values = list(map(float, re.findall(r"\d+\.\d+", cell)))
            metrics[key.strip()] = dict(mean=values[0], ci95=values[-2:])
        methods[row[0].strip()] = metrics
    if len(methods) != 4 or pos + neg + unk != size:
        raise ValueError("unexpected P4 handoff")
    return dict(pool=size, families=families, positive=pos, negative=neg, unknown=unk,
                n_boot=draws, methods=methods, origin=name)


def historical_jobs(inputs):
    name = "docs/member1/p3-real-cases-handoff.md"
    text = inputs.read(ROOT / name, name)
    jobs, done, failed = map(int, re.search(r"(\d+) agent jobs: (\d+) DONE, (\d+) FAILED", text).groups())
    findings, fixture = map(int, re.search(r"Outcomes over (\d+) findings: \*\*(\d+) CONFIRMED", text).groups())
    return dict(run="demo-p3b", findings=findings, jobs=jobs, done=done, failed=failed,
                fixture_confirmations=fixture, registry_records=int(re.search(r"Registry: (\d+) records", text)[1]))


def normalize(r):
    loc = r["location"]
    return dict(id=r["finding_id"], source=r["source_id"], path=loc["path"],
                line=loc.get("start_line"), function=loc.get("function"), category=r["category"],
                detector=", ".join(s["rule_id"] for s in r["scanner"]), severity="Unknown", ranks={})


def scan(inputs, args):
    if args.pilot and not args.findings:
        raise ValueError("--pilot requires --findings")
    rows, times = [], []
    statuses = Counter()
    if args.scan:
        units = unique(inputs.lines(args.scan, "results.jsonl"), "source_id")
        for sid, unit in units.items():
            statuses[unit["status"]] += 1
            duration = unit.get("timings", {}).get("total_s")
            if duration is not None:
                times.append(number(duration))
            if unit["status"] == "scanned":
                if unit["findings_count"] != len(unit["findings"]) or any(
                        f["source_id"] != sid for f in unit["findings"]):
                    raise ValueError("scan identity or count mismatch")
                rows.extend(normalize(f) for f in unit["findings"])
        cohort = "Static scan export"
    elif args.findings:
        if args.pilot and len(args.pilot) != len(args.findings):
            raise ValueError("one pilot manifest per package required")
        seen = set()
        for i, file in enumerate(args.findings):
            findings = inputs.lines(file, f"findings-{i}.jsonl")
            rows.extend(normalize(f) for f in findings)
            if args.pilot:
                records = json.loads(inputs.read(args.pilot[i], f"pilot-{i}.json"))["records"]
                observed = Counter(Path(f["scanner"][0]["raw_record_ref"].split("#")[0]).stem for f in findings)
                for record in records:
                    source = record["source_sha256"]
                    if source in seen:
                        raise ValueError("duplicate pilot source")
                    seen.add(source)
                    digest = record["artifact_hashes"].get("slither.json")
                    if observed.pop(digest, 0) != record["finding_rows"]:
                        raise ValueError("scanner evidence mismatch")
                    status = record["status"]
                    statuses["scanned" if status.startswith("success_") else status] += 1
                    if record.get("duration_seconds") is not None:
                        times.append(number(record["duration_seconds"]))
                if observed:
                    raise ValueError("unmatched scanner evidence")
        cohort = "Finding exports"
    else:
        name = "data/findings.csv"
        for i, r in enumerate(csv.DictReader(io.StringIO(inputs.read(ROOT / name, name))), 1):
            rows.append(dict(id=f"legacy-{i}", source=r["contract"], path=r["contract"],
                             line=int(r["line"]), function=r["function"], detector=r["detector_id"],
                             severity=r["severity"], category=r["swc_id"], ranks={}))
        cohort = "SolidiFI legacy observations"
    by_id = unique(rows, "id")
    for i, path in enumerate(args.rank):
        ranks = unique(inputs.lines(path, f"ranking-{i}-"+path.parent.name+"/"+path.name), "finding_id")
        if set(ranks) != set(by_id) or not ranks:
            raise ValueError("ranking must cover the same cohort")
        method = next(iter(ranks.values()))["model_id"]
        if sorted(r["rank"] for r in ranks.values()) != list(range(1, len(rows)+1)):
            raise ValueError("invalid ranks")
        for fid, r in ranks.items():
            if method != r["model_id"] or method in by_id[fid]["ranks"]:
                raise ValueError("mixed or duplicate ranking")
            by_id[fid]["ranks"][method] = r["rank"]
            if method.startswith("baseline:scanner-severity:"):
                by_id[fid]["severity"] = {4:"High", 3:"Medium", 2:"Low", 1:"Informational", 0:"Optimization"}.get(r["score"], "Other")
    times.sort()
    funnel = dict(cohort=cohort, findings=len(rows), represented_sources=len({r["source"] for r in rows}),
                  severity=Counter(r["severity"] for r in rows), statuses=statuses,
                  scanned_fraction=ratio(statuses["scanned"], sum(statuses.values())),
                  findings_per_scan=ratio(len(rows), statuses["scanned"]), timed=len(times),
                  **{f"p{p}_seconds": times[math.ceil(p*len(times)/100)-1] if times else None for p in (50, 95)})
    return rows, funnel


def build(args):
    inputs = Inputs()
    rows, funnel = scan(inputs, args)
    report = dict(version=1, scan=funnel, findings=rows, provenance=inputs.hashes,
                  historical_jobs=historical_jobs(inputs), benchmark=published(inputs),
                  limitations=[
                      "Scanner observations carry no implicit security label. Legacy IDs only identify CSV rows.",
                      "Curated benchmark agreement uses unmatched_as_0 (unmatched annotations encoded as zero). "
                      "These published scores measure annotation agreement only. Approximate slices use metadata fallback.",
                      "Historical demo-p3b includes a reviewed fixture. Keep it outside autonomous yield.",
                      "Undefined ratios have no eligible denominator. PR-AUC needs both scored classes. "
                      "FPR requires reviewed negatives and no known abstentions. Intervals require valid family draws."])
    if args.rank:
        methods = sorted(rows[0]["ranks"])
        report["ranking_overlap"] = {}
        for left, right in combinations(methods, 2):
            report["ranking_overlap"][left+" vs "+right] = {
                f"shared_top_{k}": sum(max(r["ranks"][left], r["ranks"][right]) <= k for r in rows)
                for k in (10, 25, 50, 100) if k <= len(rows)}
    if args.models:
        model = json.loads(inputs.read(args.models, "model-manifest.json"))
        pool = model["settings"]["unmatched_as_0"]["metrics"]["test_curated"]
        if pool["pool"] != sum(pool[key] for key in ("positive", "negative", "unknown")):
            raise ValueError("benchmark pool mismatch")
        report["benchmark"] = dict(pool, origin="model-manifest.json", seeds=model["seeds"])
    else:
        report["benchmark"]["max_mean_unknown_at_k"] = json.loads(
            (ROOT / "docs/member1/p43-first-training-handoff.md").read_text(encoding="utf-8")
            .split("**test_curated**: pool ", 1)[1].split("k<=100): ", 1)[1].splitlines()[0])
    if args.pilot:
        report["limitations"].append("Pilot funnel counts source units. Peak memory was not recorded.")
    if not funnel["statuses"]:
        report["limitations"].append("Source-level scan outcomes and timings require results.jsonl.")
    if args.pool:
        if not (args.findings or args.scan):
            raise ValueError("legacy rows cannot join reviewed labels")
        pool = json.loads(inputs.read(args.pool, "pool.json"))
        report["prediction"] = evaluate(pool, [r["id"] for r in rows])
    else:
        report["limitations"].append("Precision, recall, F1, FPR and reviewed ranking need a frozen scored pool and independent labels.")
    if args.export:
        attempts = inputs.lines(args.export / "attempts.jsonl", "attempts.jsonl")
        index = json.loads(inputs.read(args.export / "index.json", "index.json"))
        audit = json.loads(inputs.read(args.audit, "audit.json")) if args.audit else None
        report["execution"] = execution(attempts, index, audit)
        report["limitations"].append("Resources cover exported job outcomes only. Missing measurements suppress totals. "
                                     "Known and benchmark recall need nonempty independent inventories.")
        if not audit:
            report["limitations"].append(report["execution"]["limitation"])
    elif args.audit:
        raise ValueError("audit requires export")
    else:
        report["limitations"].append("Execution yield, replay, failures and costs require the attempt export and independent audit.")
    for name, key in (("registry", "id"), ("robustness", "pair_id"), ("replay", "incident_id")):
        path = getattr(args, name)
        if path:
            records = inputs.lines(path, name+".jsonl")
            unique(records, key)
            report[name] = records
            if name == "robustness":
                pairs = [(r["original"], r["variant"]) for r in records
                         if type(r["original"]) is bool and type(r["variant"]) is bool]
                report["paired"] = dict(total=len(records), eligible=len(pairs),
                                        losses=pairs.count((True, False)), gains=pairs.count((False, True)),
                                        agreement=ratio(sum(a == b for a,b in pairs), len(pairs)))
            if name == "replay":
                report["replay_counts"] = Counter(r["status"] for r in records)
        else:
            report["limitations"].append(f"No {name} records supplied.")
    if "registry" in report:
        for record in report["registry"]:
            if not all(re.fullmatch("sha256:[0-9a-fA-F]{64}", record[key])
                       for key in ("manifest_hash", "report_hash", "target_id", "runtime_code_hash")):
                raise ValueError("invalid registry digest")
            if type(record["revoked"]) is not bool:
                raise ValueError("invalid revocation state")
        report["registry_summary"] = dict(records=len(report["registry"]),
                                          revoked=sum(r["revoked"] for r in report["registry"]))
    return report


def flatten(value, prefix=""):
    if isinstance(value, dict):
        for key, child in sorted(value.items()):
            if key not in ("rows", "findings", "registry", "robustness", "replay") or not isinstance(child, list):
                yield from flatten(child, f"{prefix}.{key}".strip("."))
    else:
        yield prefix, "unavailable" if value is None else str(value)


def render(report):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["measure", "value"])
    md = ["# AMASCA evaluation", "", report["scan"]["cohort"], "",
          "## Scope and exclusions", *["- "+s for s in report["limitations"]]]
    for section in sorted(report):
        if isinstance(report[section], dict):
            md.extend(["", "## "+section.replace("_", " ").title(), "", "| Measure | Value |", "|---|---|"])
            for key, value in flatten(report[section]):
                writer.writerow([section+"."+key, "'"+value if value.startswith(("=", "+", "-", "@")) else value])
                md.append(("| "+key.replace("|", "/")+" | "+value.replace("|", "/")+" |").replace("\n", " "))
    return {"report.json": encode(report)+"\n", "metrics.csv": output.getvalue(),
            "report.md": "\n".join(md)+"\n"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--findings", type=Path, action="append")
    group.add_argument("--scan", type=Path)
    parser.add_argument("--pilot", type=Path, action="append", default=[])
    parser.add_argument("--rank", type=Path, action="append", default=[])
    for name in ("pool", "models", "export", "audit", "registry", "robustness", "replay"):
        parser.add_argument("--"+name, type=Path)
    parser.add_argument("--out", type=Path, default=Path("artifacts/evaluation"))
    args = parser.parse_args(argv)
    report = build(args)
    files = render(report)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (args.out / name).write_bytes(content.encode())
    print(encode(report["scan"]))


if __name__ == "__main__":
    main()
