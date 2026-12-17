"""Build the static offline results page (guide P8.1 / P8.3 support).

Read-only over existing run outputs. Writes one self-contained HTML file (inline CSS and SVG, no
script from the network, no CDN). Every number on the page is read from an input file that the
page cites by path and sha256; the only numbers this script computes are counts of records in those
files, and those are marked on the page as "counted". A missing input is rendered as
"not available (input missing: <path>)", never as 0. A missing verdict is rendered as unknown,
never as safe or negative. Model scores are shown as model scores, separate from verdicts.

Run:
  python -m dashboard.results.build --artifacts C:/MajorProject/AMASCA/artifacts \
      --out artifacts/results-page/index.html [--demo-run DIR] [--corpus C:/MajorProject/corpus]

Default output: <repo>/artifacts/results-page/index.html (gitignored).
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import html
import json
import os
import re
import sys
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
REPO = Path(__file__).resolve().parents[2]


# --------------------------------------------------------------------------- inputs

class Inputs:
    """Reads JSON inputs and records each one (path, sha256) for the citation lists."""

    def __init__(self):
        self.read: dict[str, str] = {}

    def load(self, path):
        p = Path(path)
        if not p.is_file():
            return None
        data = p.read_bytes()
        self.read[str(p)] = hashlib.sha256(data).hexdigest()
        return json.loads(data.decode("utf-8"))

    def load_jsonl(self, path):
        p = Path(path)
        if not p.is_file():
            return None
        data = p.read_bytes()
        self.read[str(p)] = hashlib.sha256(data).hexdigest()
        return [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]

    def cite(self, *paths):
        items = []
        for path in paths:
            p = str(Path(path))
            if p in self.read:
                items.append(f"<li><code>{esc(p)}</code> sha256 <code>{self.read[p]}</code></li>")
            else:
                items.append(f"<li><code>{esc(p)}</code>: input missing</li>")
        return '<ul class="cite">' + "".join(items) + "</ul>"


def esc(v) -> str:
    return html.escape(str(v), quote=True)


def missing(path) -> str:
    return f'<p class="missing">not available (input missing: <code>{esc(Path(path))}</code>)</p>'


def num(v) -> str:
    """Render a value read from an input. None renders as unknown, never as 0."""
    if v is None:
        return '<span class="unknown">unknown</span>'
    if isinstance(v, bool):
        return esc(str(v).lower())
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        return f"{v:.4f}"
    return esc(v)


def counted(n: int, what: str) -> str:
    """A count of records in a cited input (the only numbers this script computes)."""
    return f'<span class="counted" title="counted: {esc(what)}">{n:,}</span>'


def verdict_cell(verdict, execution_status=None, reason_code=None) -> str:
    if verdict:
        cls = "v-confirmed" if verdict == "CONFIRMED" else "v-other"
        rc = f" / {esc(reason_code)}" if reason_code else ""
        return f'<span class="{cls}">{esc(verdict)}{rc}</span>'
    detail = " / ".join(esc(x) for x in (execution_status, reason_code) if x)
    return '<span class="unknown">unknown (no verdict' + (f": {detail}" if detail else "") + ")</span>"


def table(headers, rows, caption=None) -> str:
    out = ["<table>"]
    if caption:
        out.append(f"<caption>{esc(caption)}</caption>")
    out.append("<thead><tr>" + "".join(f'<th scope="col">{esc(h)}</th>' for h in headers) + "</tr></thead><tbody>")
    for r in rows:
        out.append("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def bar_chart(title: str, items: list[tuple[str, int]]) -> str:
    """Horizontal bar chart (inline SVG) with text labels; a table with the same values follows it."""
    items = [(k, v) for k, v in items if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not items:
        return ""
    vmax = max(v for _, v in items) or 1
    row_h, label_w, bar_w = 22, 260, 360
    h = row_h * len(items) + 8
    parts = [f'<svg class="chart" role="img" aria-label="{esc(title)}" width="{label_w + bar_w + 120}" '
             f'height="{h}" viewBox="0 0 {label_w + bar_w + 120} {h}"><title>{esc(title)}</title>']
    for i, (k, v) in enumerate(items):
        y = 4 + i * row_h
        w = max(1, int(bar_w * v / vmax)) if v else 0
        parts.append(f'<text x="{label_w - 6}" y="{y + 15}" text-anchor="end">{esc(k)}</text>')
        parts.append(f'<rect x="{label_w}" y="{y + 3}" width="{w}" height="{row_h - 8}"></rect>')
        parts.append(f'<text x="{label_w + w + 6}" y="{y + 15}">{num(v)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def section(sid, title, body) -> str:
    return f'<section id="{sid}" aria-labelledby="{sid}-h"><h2 id="{sid}-h">{esc(title)}</h2>{body}</section>'


# --------------------------------------------------------------------------- a. dataset funnel

FUNNEL_COLS = ["inventory", "scan_set", "compiled", "scanned", "sources_with_findings", "findings"]


def section_funnel(inp: Inputs, funnel_path: Path, corpus) -> str:
    f = inp.load(funnel_path)
    if f is None:
        hint = ""
        if corpus:
            hint = (f"<p>Produce it with <code>python -m data.p4_funnel --corpus {esc(corpus)} "
                    f"--out {esc(funnel_path.parent)}</code>.</p>")
        return missing(funnel_path) + hint
    body = []
    total = f.get("total") or {}
    body.append(bar_chart("Dataset funnel totals (sources)",
                          [(c.replace("_", " "), total.get(c)) for c in FUNNEL_COLS[:-1] if c in total]))
    body.append(table(["stage"] + ["total"], [[esc(c.replace("_", " ")), num(total.get(c))] for c in FUNNEL_COLS],
                      caption="Totals"))
    for key, cap in (("split", "Per split"), ("solc_major", "Per solc major version")):
        grp = f.get(key)
        if not isinstance(grp, dict):
            body.append(f'<p class="missing">{esc(cap)}: not available (key <code>{key}</code> missing)</p>')
            continue
        rows = [[esc(k)] + [num(v.get(c)) for c in FUNNEL_COLS] for k, v in sorted(grp.items())]
        body.append(table([key.replace("_", " ")] + [c.replace("_", " ") for c in FUNNEL_COLS], rows, caption=cap))
    st = f.get("statuses")
    if isinstance(st, dict):
        body.append(table(["scan status", "sources"], [[esc(k), num(v)] for k, v in sorted(st.items())],
                          caption="Scan statuses"))
    if "scan_set_without_result" in f:
        body.append(f"<p>Scan-set rows without a result: {num(f['scan_set_without_result'])}</p>")
    return "".join(body) + inp.cite(funnel_path)


# --------------------------------------------------------------------------- b. models

def _pr(metrics, split):
    m = (metrics or {}).get(split) or {}
    pr = m.get("pr_auc") or {}
    if not pr:
        return '<span class="unknown">not recorded</span>'
    ci = pr.get("ci95")
    ci_s = f" (95% CI {num(ci[0])} to {num(ci[1])})" if isinstance(ci, list) and len(ci) == 2 else ""
    return f"{num(pr.get('mean'))}{ci_s}, seeds {num(pr.get('n_seeds'))}"


def section_models(inp: Inputs, registry_path: Path) -> str:
    r = inp.load(registry_path)
    if r is None:
        return missing(registry_path)
    entries = r.get("entries") or []
    body = [f"<p>Registry schema <code>{esc(r.get('schema'))}</code>; entries: "
            f"{counted(len(entries), 'entries in registry.json')}. PR-AUC values are model-score metrics "
            "(ranking quality on benchmark labels), not verdicts.</p>"]
    current = {}
    for e in entries:
        if e.get("promoted"):
            current[e.get("kind")] = e  # later promoted entry of a kind supersedes the earlier one
    if current:
        rows = [[esc(k), f"<code>{esc(e.get('model_id'))}</code>", num(e.get("seq")),
                 esc((e.get("label_snapshot") or {}).get("version") if e.get("label_snapshot") else "none recorded")]
                for k, e in sorted(current.items())]
        body.append(table(["kind", "currently promoted model", "registry seq", "label snapshot"], rows,
                          caption="Current promoted models (latest promoted entry per kind)"))
    rows = []
    for e in entries:
        d = e.get("decision") or {}
        rows.append([num(e.get("seq")), esc(e.get("kind")), f"<code>{esc(e.get('model_id'))}</code>",
                     esc(e.get("method")), _pr(e.get("metrics"), "validation"), _pr(e.get("metrics"), "test"),
                     "yes" if e.get("promoted") else "no", esc(d.get("rule_id")), esc(d.get("reason")),
                     f"<code>{esc((e.get('entry_sha256') or '')[:16])}</code>"])
    body.append(table(["seq", "kind", "model", "method", "validation PR-AUC (mean)", "test PR-AUC (mean)",
                       "promoted", "rule", "decision reason", "entry sha256 (prefix)"], rows,
                      caption="Registry entries"))
    extra = []
    for e in entries:
        for split in sorted((e.get("metrics") or {})):
            if split in ("validation", "test"):
                continue
            extra.append([num(e.get("seq")), esc(e.get("kind")), esc(split), _pr(e.get("metrics"), split)])
    if extra:
        body.append("<details><summary>Other recorded test pools</summary>" +
                    table(["seq", "kind", "pool", "PR-AUC (mean)"], extra) + "</details>")
    rules = r.get("rules") or {}
    if rules:
        body.append("<details><summary>Promotion rules</summary>" +
                    "".join(f"<p><code>{esc(k)}</code>: {esc(v)}</p>" for k, v in sorted(rules.items())) +
                    "</details>")
    return "".join(body) + inp.cite(registry_path)


# --------------------------------------------------------------------------- c. label snapshots

def section_labels(inp: Inputs, labels_dir: Path, registry_path: Path) -> str:
    paths = sorted(glob.glob(str(labels_dir / "v*" / "manifest.json")),
                   key=lambda p: int(re.sub(r"\D", "", Path(p).parent.name) or 0))
    if not paths:
        return missing(labels_dir / "v*" / "manifest.json")
    reg = inp.load(registry_path)
    current_versions = set()
    if reg:
        promoted = {}
        for e in reg.get("entries") or []:
            if e.get("promoted"):
                promoted[e.get("kind")] = e
        for e in promoted.values():
            ls = e.get("label_snapshot") or {}
            if ls.get("version"):
                current_versions.add(ls["version"])
    latest = Path(paths[-1]).parent.name
    body = ['<p>Current snapshot = the one referenced by the currently promoted models in the model registry '
            f'({esc(", ".join(sorted(current_versions)) or "none referenced")}); latest snapshot = the highest '
            f'version built ({esc(latest)}). '
            "UNLABELED is not a negative: unknown, untested, failed and unconfirmed items stay unlabeled.</p>"]
    for p in paths:
        m = inp.load(p)
        v = Path(p).parent.name
        tag = ' <span class="current">(current)</span>' if v in current_versions else ""
        if v == latest:
            tag += ' <span class="current">(latest)</span>'
        c = (m or {}).get("counts") or {}
        sub = [f"<h3>{esc(v)}{tag}</h3>",
               f"<p>built {esc(m.get('built_at'))}, rule <code>{esc(m.get('rule_version'))}</code>, "
               f"records {num(c.get('records'))}, findings {num(c.get('findings'))}, attempts "
               f"{num(c.get('attempts'))}</p>"]
        blv = c.get("by_label_value") or {}
        sub.append(bar_chart(f"{v} labels by value", sorted(blv.items())))
        sub.append(table(["label value", "records"], [[esc(k), num(n)] for k, n in sorted(blv.items())],
                         caption=f"{v}: by label value"))
        bs = c.get("by_split") or {}
        vals = sorted({k for d in bs.values() for k in d})
        sub.append(table(["split"] + vals, [[esc(s)] + [num(d.get(k, 0)) if k in d else "-" for k in vals]
                                            for s, d in sorted(bs.items())], caption=f"{v}: by split"))
        ao = c.get("attempt_outcomes") or {}
        sub.append(table(["attempt outcome (execution status / verdict)", "attempts"],
                         [[esc(k.replace("/None", " / no verdict")), num(n)] for k, n in sorted(ao.items())],
                         caption=f"{v}: attempt outcomes"))
        srcs = m.get("sources") or []
        sub.append(f"<details><summary>{esc(v)}: sources ({counted(len(srcs), 'sources in manifest')})"
                   "</summary>" + table(["run", "attempts", "inherited"],
                                        [[esc(s.get("run_id")), num(s.get("attempts")), num(s.get("inherited"))]
                                         for s in srcs]) + "</details>")
        body.append("".join(sub))
    return "".join(body) + inp.cite(*paths, registry_path)


# --------------------------------------------------------------------------- d. verifier outcomes

def section_cases(inp: Inputs, cases_dir: Path) -> str:
    man_path = cases_dir / "manifest.json"
    av_path = cases_dir / "auto_validation.json"
    case_paths = sorted(glob.glob(str(cases_dir / "*" / "case.json")))
    if not case_paths:
        return missing(cases_dir / "*" / "case.json")
    man = inp.load(man_path)
    av = inp.load(av_path)
    ref = {c.get("case_id"): c for c in (man or {}).get("cases") or []}
    avc = {c.get("case_id"): c for c in (av or {}).get("cases") or []}
    rows = []
    status_counts: dict[str, int] = {}
    for p in case_paths:
        case = inp.load(p) or {}
        cid = case.get("case_id") or Path(p).parent.name
        rv = case.get("review") or {}
        st = rv.get("status") or "unknown"
        status_counts[st] = status_counts.get(st, 0) + 1
        ro = (ref.get(cid) or {}).get("reference_outcome") or {}
        cells = []
        for side in ("faulty", "patched"):
            o = ro.get(side)
            if not o:
                cells.append('<span class="unknown">not available</span>')
                continue
            rep = o.get("replays_violated")
            cells.append(verdict_cell(o.get("verdict"), o.get("execution_status"), o.get("reason_code")) +
                         (f"<br><small>replays violated: {esc(json.dumps(rep))}</small>" if rep is not None else ""))
        a = avc.get(cid)
        if a is None:
            av_cell = '<span class="unknown">not available</span>'
            seeds_cell = '<span class="unknown">not available</span>'
        else:
            av_cell = ("qualifies" if a.get("qualifies") else "does not qualify") + (
                f"<br><small>failed: {esc(', '.join(a.get('failed') or []))}</small>" if a.get("failed") else "")
            seeds = (((a.get("criteria") or {}).get("all_seeds") or {}).get("detail") or {})
            seeds_cell = "<br>".join(
                f"<small>{esc(s)}: {'pass' if d.get('pass') else 'fail'}; faulty: "
                f"{esc((d.get('faulty') or {}).get('detail'))}; patched: {esc((d.get('patched') or {}).get('detail'))}"
                f"</small>" for s, d in sorted(seeds.items())) or "-"
        rows.append([f"<code>{esc(cid)}</code>", esc(case.get("class")), esc(st),
                     esc(rv.get("reviewer") or "-"), cells[0], cells[1], av_cell, seeds_cell])
    body = []
    body.append(bar_chart("Cases by review status", sorted(status_counts.items())))
    body.append(table(["review status", "cases (counted)"],
                      [[esc(k), counted(v, "case.json files with this review status")]
                       for k, v in sorted(status_counts.items())], caption="Case review status"))
    if man is None:
        body.append(missing(man_path))
    if av is None:
        body.append(missing(av_path))
    else:
        body.append(f"<p>Automated validation policy <code>{esc(av.get('policy'))}</code>, checked "
                    f"{esc(av.get('checked_at'))}, seed runs {esc(', '.join(av.get('seed_runs') or []))}; "
                    f"{esc(av.get('note'))}.</p>")
    body.append(table(["case", "class", "review status", "reviewer", "reference trigger on faulty",
                       "reference trigger on patched", "automated validation", "per seed run"], rows,
                      caption="Cases: review status (case.json), reference trigger outcomes (case manifest run "
                      f"{(man or {}).get('run_id')}) and automated-validation re-runs"))
    if man and isinstance(man.get("funnel"), dict):
        cnt = man["funnel"].get("counts") or {}
        body.append(table(["case funnel stage", "cases"], [[esc(k), num(v)] for k, v in cnt.items()],
                          caption=f"Case manifest funnel (run {man.get('run_id')})"))
    return "".join(body) + "<details><summary>Inputs</summary>" + inp.cite(man_path, av_path, *case_paths) + \
        "</details>"


def _newest(pattern: str):
    paths = glob.glob(pattern)
    return Path(max(paths, key=os.path.getmtime)) if paths else None


def section_generated(inp: Inputs, sel_path, batch_path) -> str:
    body = []
    body.append("<h3>Selection</h3>")
    sel = inp.load(sel_path) if sel_path else None
    if sel is None:
        body.append(missing(sel_path or "artifacts/gen-sel-*/selection/summary.json"))
    else:
        body.append(f"<p>Run <code>{esc(sel.get('run_id'))}</code>, policy <code>{esc(sel.get('policy_version'))}"
                    f"</code>, ranked by model <code>{esc(sel.get('model_id'))}</code> (model scores order the "
                    f"candidates; they are not verdicts). {esc(sel.get('note'))}.</p>")
        body.append(table(["quantity", "value"], [[esc(k.replace("_", " ")), num(sel.get(k))] for k in
                                                   ("candidates", "fillable", "budget", "selected", "rank_picks",
                                                    "exploration_picks", "exploration_probability")
                                                   if k in sel], caption="Selection strata"))
        for key, cap in (("selected_by_split", "Selected by split"), ("selected_by_category", "Selected by category"),
                         ("stage_a_skip_reasons", "Static pre-check skip reasons (stage A)")):
            d = sel.get(key)
            if isinstance(d, dict):
                body.append(bar_chart(cap, sorted(d.items())))
                body.append(table([cap, "count"], [[esc(k), num(v)] for k, v in sorted(d.items())]))
        sc = (sel.get("stage_c") or {}).get("outcomes")
        if isinstance(sc, dict):
            body.append(bar_chart("Generator outcomes (stage C)", sorted(sc.items())))
            body.append(table(["generator outcome (stage C)", "count"], [[esc(k), num(v)] for k, v in sorted(sc.items())]))
        rep = (sel.get("replacement") or {}).get("outcomes")
        if isinstance(rep, dict):
            body.append(table(["replacement draw outcome", "count"], [[esc(k), num(v)] for k, v in sorted(rep.items())]))
        body.append(inp.cite(sel_path))
    body.append("<h3>Generated batch (acceptance)</h3>")
    b = inp.load(batch_path) if batch_path else None
    if b is None:
        body.append(missing(batch_path or "artifacts/gen-batch-*/generated-batch-summary.json"))
        return "".join(body)
    entries = b.get("entries") or []
    body.append(f"<p>Run <code>{esc(b.get('run_id'))}</code>, summary updated {esc(b.get('updated_at'))}. "
                "The batch may still be running: only entries already in the summary are shown.</p>")
    sc = b.get("status_counts") or {}
    body.append(table(["status", "generated recipes"], [[esc(k), num(v)] for k, v in sorted(sc.items())],
                      caption="Status counts (from summary)"))
    rows = []
    for e in entries:
        acc = e.get("accept") or {}
        confirm = acc.get("confirm")
        rows.append([f"<code>{esc(e.get('gen_id'))}</code>", esc(e.get("category")),
                     esc(", ".join(f"{k}: {v}" for k, v in sorted((e.get("seeds") or {}).items()))),
                     "yes" if acc.get("qualifies") else "no", esc(", ".join(acc.get("failed") or [])) or "-",
                     verdict_cell(confirm.get("verdict"), confirm.get("execution_status"), confirm.get("reason_code"))
                     if isinstance(confirm, dict) else '<span class="unknown">unknown (no confirming run)</span>'])
    body.append(table(["generated recipe", "category", "per seed", "acceptance qualifies", "failed criteria",
                       "confirmation"], rows, caption="Per generated recipe"))
    known = {e.get("gen_id") for e in entries}
    pending = sorted({re.sub(r"-s\d+$", "", Path(d).name) for d in glob.glob(str(Path(batch_path).parent / "gen-*"))
                      if os.path.isdir(d)} - known)
    if pending:
        body.append(f"<p>Run directories without a summary entry yet (in progress; no outcome): "
                    f"{esc(', '.join(pending))}</p>")
    body.append(inp.cite(batch_path))
    return "".join(body)


# --------------------------------------------------------------------------- e. end-to-end trace

def find_demo_run(artifacts: Path):
    best = None
    for p in glob.glob(str(artifacts / "*" / "report.json")):
        try:
            r = json.loads(Path(p).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if ((r.get("jobs") or {}).get("outcomes") or {}).get("CONFIRMED") and isinstance(r.get("rows"), list):
            if best is None or os.path.getmtime(p) > os.path.getmtime(best):
                best = p
    return Path(best).parent if best else None


def section_trace(inp: Inputs, run_dir) -> str:
    if run_dir is None:
        return missing("artifacts/*/report.json with a CONFIRMED job")
    rpath = Path(run_dir) / "report" / "report.json"
    rep = inp.load(rpath)
    if rep is None:
        return missing(rpath)
    entries = rep.get("entries") or []
    e = next((x for x in entries if (x.get("verdict") or {}).get("verdict") == "CONFIRMED"), None)
    if e is None:
        return '<p class="missing">not available (no CONFIRMED entry in the report)</p>' + inp.cite(rpath)
    f = e.get("finding") or {}
    loc = f.get("location") or {}
    pred = e.get("prediction") or {}
    v = e.get("verdict") or {}
    t = e.get("testing") or {}
    aid = v.get("attempt_id")
    body = [f"<p>Run <code>{esc(rep.get('run_id'))}</code>. Each step below is read from that run's files.</p>",
            "<ol class=\"trace\">"]
    body.append(f"<li><strong>Finding</strong> <code>{esc(e.get('finding_id'))}</code>: category "
                f"{esc(f.get('category'))}, scanner {esc((f.get('scanner') or {}).get('name'))}, "
                f"<code>{esc(loc.get('path'))}</code> contract {esc(loc.get('contract'))}</li>")
    body.append(f"<li><strong>Rank / model score</strong> (a model score, not a verdict): rank "
                f"{num(pred.get('rank'))}, score {num(pred.get('score'))}, model <code>{esc(pred.get('model_id'))}"
                f"</code></li>")
    prop_path = Path(run_dir) / "verification" / str(aid) / "inputs" / "proposal" / "proposal.json"
    prop = inp.load(prop_path) if aid else None
    if prop is None:
        body.append(f"<li><strong>Check sequence</strong>: {missing(prop_path)}</li>")
    else:
        steps = []
        for s in prop.get("steps") or []:
            if s.get("op") == "deploy":
                steps.append(f"deploy {esc(s.get('contract'))} from {esc(s.get('source'))} args "
                             f"{esc(json.dumps(s.get('args')))}")
            else:
                steps.append(f"{esc(s.get('op'))} {esc(s.get('to'))}.{esc(s.get('function'))} args "
                             f"{esc(json.dumps(s.get('args')))} value_wei {esc(s.get('value_wei'))}")
        body.append(f"<li><strong>Check sequence</strong> (property <code>{esc(prop.get('property_id'))}</code>, "
                    f"author <code>{esc(prop.get('author'))}</code>; the actor runs these steps):<ol>" +
                    "".join(f"<li>{s}</li>" for s in steps) + "</ol></li>")
    body.append(f"<li><strong>Verdict</strong>: {verdict_cell(v.get('verdict'), v.get('execution_status'), v.get('reason_code'))}"
                f"; oracle <code>{esc(v.get('oracle_id'))}</code>; replays violated {esc(json.dumps(v.get('replays_violated')))}; "
                f"tries {num(t.get('tries'))}</li>")
    cpath = Path(run_dir) / "report" / "commitments.json"
    vpath = Path(run_dir) / "report" / "verification.json"
    com = inp.load(cpath)
    ver = inp.load(vpath)
    rec = next((c for c in (com or []) if c.get("finding_id") == e.get("finding_id")), None)
    if rec is None:
        body.append(f"<li><strong>Registry record</strong>: {missing(cpath)}</li>")
    else:
        vr = next((x for x in (ver or {}).get("records") or [] if x.get("record_id") == rec.get("record_id")), None)
        vtxt = (f"registry verify ok: {num(ver.get('ok'))}; record bundle valid: "
                f"{num(vr.get('bundle_valid')) if vr else 'unknown'}; revoked: {num(vr.get('revoked')) if vr else 'unknown'}"
                if ver is not None else missing(vpath))
        body.append(f"<li><strong>Registry record</strong> {num(rec.get('record_id'))} (block {num(rec.get('block'))}): "
                    f"report hash <code>{esc(rec.get('report_hash'))}</code>, evidence manifest "
                    f"<code>{esc(rec.get('manifest_sha256'))}</code>, tx <code>{esc(rec.get('tx'))}</code>; {vtxt}</li>")
    body.append("</ol>")
    others = [x for x in entries if x is not e]
    if others:
        body.append(table(["finding", "category", "rank", "model score", "verdict"],
                          [[f"<code>{esc(x.get('finding_id'))}</code>", esc((x.get('finding') or {}).get('category')),
                            num((x.get('prediction') or {}).get('rank')), num((x.get('prediction') or {}).get('score')),
                            verdict_cell((x.get('verdict') or {}).get('verdict'),
                                         (x.get('verdict') or {}).get('execution_status'),
                                         (x.get('verdict') or {}).get('reason_code'))] for x in others],
                          caption="Other findings in the same run"))
    disc = rep.get("disclaimer")
    if disc:
        body.append(f'<p class="note">{esc(disc)}</p>')
    return "".join(body) + inp.cite(rpath, prop_path, cpath, vpath)


# --------------------------------------------------------------------------- page

CSS = """
body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:0;color:#1d2330;background:#fafbfc;line-height:1.45}
header,main{max-width:1200px;margin:0 auto;padding:0 20px}
header{padding-top:18px}
h1{font-size:1.6em;margin:.2em 0}h2{border-bottom:2px solid #d0d5de;padding-bottom:4px;margin-top:1.6em}
nav a{margin-right:14px}
table{border-collapse:collapse;margin:10px 0 16px;font-size:.9em;background:#fff}
caption{text-align:left;font-weight:600;padding:4px 0}
th,td{border:1px solid #d0d5de;padding:4px 8px;vertical-align:top;text-align:left}
th{background:#eef1f5}
code{font-size:.88em;word-break:break-all}
.unknown{color:#8a5a00;font-style:italic}.missing{color:#a01818;font-weight:600}
.v-confirmed{color:#0b6b2f;font-weight:700}.v-other{color:#3d4a5c}
.current{color:#0b6b2f;font-weight:700}.counted{border-bottom:1px dotted #555}
svg.chart rect{fill:#3b6db3}svg.chart text{font-size:12px;fill:#1d2330}
ul.cite{font-size:.8em;color:#4a5363}.note{font-size:.9em;color:#4a5363}
"""


def build(artifacts: Path, out: Path, demo_run=None, corpus=None, cases_dir=None, funnel=None,
          sel_summary=None, batch_summary=None) -> dict:
    artifacts = Path(artifacts)
    inp = Inputs()
    cases_dir = Path(cases_dir) if cases_dir else REPO / "verification" / "cases"
    funnel = Path(funnel) if funnel else artifacts / "p42a-funnel" / "funnel.json"
    registry = artifacts / "models" / "registry.json"
    sel_summary = Path(sel_summary) if sel_summary else _newest(str(artifacts / "gen-sel-*" / "selection" / "summary.json"))
    batch_summary = Path(batch_summary) if batch_summary else _newest(str(artifacts / "gen-batch-*" / "generated-batch-summary.json"))
    demo = Path(demo_run) if demo_run else find_demo_run(artifacts)
    sections = [
        ("funnel", "a. Dataset funnel", section_funnel(inp, funnel, corpus)),
        ("models", "b. Models (C1 / C2 registry)", section_models(inp, registry)),
        ("labels", "c. Label snapshots", section_labels(inp, artifacts / "labels", registry)),
        ("cases", "d1. Verifier outcomes per case", section_cases(inp, cases_dir)),
        ("generated", "d2. Generated recipes: selection and acceptance", section_generated(inp, sel_summary, batch_summary)),
        ("trace", "e. End-to-end example trace", section_trace(inp, demo)),
    ]
    nav = "".join(f'<a href="#{sid}">{esc(t)}</a>' for sid, t, _ in sections)
    page = ("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>AMASCA results</title><style>" + CSS + "</style></head><body>"
            "<header><h1>AMASCA results</h1><p>Static offline page built from run outputs. Model scores rank "
            "findings; they are not verdicts. Unknown, untested, failed or timed-out items carry no verdict and are "
            "not negatives. Underlined numbers are counts of records in the cited inputs; every other number is "
            "copied from an input file.</p><nav aria-label=\"sections\">" + nav + "</nav></header><main>" +
            "".join(section(sid, t, b) for sid, t, b in sections) +
            "<section id=\"inputs\" aria-labelledby=\"inputs-h\"><h2 id=\"inputs-h\">All inputs read</h2>" +
            inp.cite(*sorted(inp.read)) + "</section></main></body></html>")
    data = page.encode("utf-8")
    if len(data) > MAX_BYTES:
        raise SystemExit(f"page is {len(data)} bytes, over the {MAX_BYTES} byte limit")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return {"out": str(out), "bytes": len(data), "inputs": dict(inp.read), "demo_run": str(demo) if demo else None,
            "selection": str(sel_summary) if sel_summary else None,
            "batch": str(batch_summary) if batch_summary else None}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--artifacts", type=Path, default=REPO / "artifacts")
    p.add_argument("--out", type=Path, default=REPO / "artifacts" / "results-page" / "index.html")
    p.add_argument("--demo-run", type=Path)
    p.add_argument("--corpus", type=Path, help="only used to print how to produce a missing funnel")
    p.add_argument("--cases-dir", type=Path)
    p.add_argument("--funnel", type=Path)
    p.add_argument("--selection-summary", type=Path)
    p.add_argument("--batch-summary", type=Path)
    a = p.parse_args(argv)
    res = build(a.artifacts, a.out, demo_run=a.demo_run, corpus=a.corpus, cases_dir=a.cases_dir, funnel=a.funnel,
                sel_summary=a.selection_summary, batch_summary=a.batch_summary)
    print(json.dumps({k: v for k, v in res.items() if k != "inputs"} | {"inputs_read": len(res["inputs"])}, indent=1))


if __name__ == "__main__":
    sys.exit(main())
