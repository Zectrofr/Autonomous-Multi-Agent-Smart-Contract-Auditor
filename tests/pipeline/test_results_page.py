"""Static results page (dashboard/results/build.py) built from small synthetic inputs.

Run: python -m unittest tests.pipeline.test_results_page -v
"""
import html
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.results import build as B  # noqa: E402

# Numbers that are part of fixed labels in the page template, not data.
LABEL_NUMBERS = {"95"}  # "95% CI"
NUM_RE = re.compile(r"(?<![\w.:/$-])\d[\d,]*(?:\.\d+)?(?![\w])")


def _w(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, list) and path.suffix == ".jsonl":
        path.write_text("".join(json.dumps(o) + "\n" for o in obj), encoding="utf-8")
    else:
        path.write_text(json.dumps(obj, indent=1), encoding="utf-8")


def make_fixture(root: Path):
    art = root / "artifacts"
    _w(art / "p42a-funnel" / "funnel.json", {
        "results": 917, "scan_set_without_result": 3,
        "total": {"inventory": 7311, "scan_set": 917, "compiled": 811, "scanned": 803,
                  "sources_with_findings": 799, "findings": 41207},
        "split": {"train": {"inventory": 5101, "scan_set": 613, "compiled": 577, "scanned": 571,
                            "sources_with_findings": 569, "findings": 30011},
                  "validation": {"inventory": 2210, "scan_set": 304, "compiled": 234, "scanned": 232,
                                 "sources_with_findings": 230, "findings": 11196}},
        "solc_major": {"0.8": {"inventory": 7311, "scan_set": 917, "compiled": 811, "scanned": 803,
                               "sources_with_findings": 799, "findings": 41207}},
        "statuses": {"scanned": 803, "compile_failed": 106, "scan_failed": 8}})
    metrics = {"validation": {"pr_auc": {"mean": 0.81234567, "ci95": [0.7012345, 0.9123456], "n_seeds": 3}},
               "test": {"pr_auc": {"mean": 0.7765432, "ci95": [0.6543210, 0.8888777], "n_seeds": 3}}}
    _w(art / "models" / "registry.json", {
        "schema": "amasca.model-registry/v1", "rules": {"promotion-v1": "rule text"},
        "entries": [
            {"seq": 0, "kind": "C1", "model_id": "C1:run-a/s", "method": "C1_xgboost", "promoted": True,
             "label_snapshot": None, "entry_sha256": "ab" * 32, "metrics": metrics,
             "decision": {"rule_id": "baseline-registration", "reason": "first"}},
            {"seq": 1, "kind": "C1", "model_id": "C1:run-b/s", "method": "C1_xgboost", "promoted": True,
             "label_snapshot": {"version": "v2"}, "entry_sha256": "cd" * 32, "metrics": metrics,
             "decision": {"rule_id": "promotion-v1", "reason": "ok"}}]})
    for v, pos, unl in (("v1", 0, 37), ("v2", 4, 33)):
        _w(art / "labels" / v / "manifest.json", {
            "built_at": "2026-12-01T00:00:00+00:00", "rule_version": "verifier-labels-v1",
            "counts": {"records": 37, "findings": 37, "attempts": 41,
                       "by_label_value": {"POSITIVE": pos, "NEGATIVE_SCOPE": 0, "UNLABELED": unl},
                       "by_split": {"test": {"UNLABELED": 19}, "unassigned": {"UNLABELED": unl - 19, "POSITIVE": pos}},
                       "attempt_outcomes": {"INFRA_ERROR/None": 29, "COMPLETED/UNCONFIRMED": 12}},
            "sources": [{"run_id": "r1", "attempts": 41, "inherited": False}]})
    sel = art / "gen-sel-x" / "selection" / "summary.json"
    _w(sel, {"run_id": "gen-sel-x", "policy_version": "p", "model_id": "C1:run-b/s", "note": "fixture",
             "candidates": 523, "fillable": 61, "budget": 17, "selected": 17, "rank_picks": 13,
             "exploration_picks": 4, "exploration_probability": 0.083333333,
             "selected_by_split": {"train": 11, "validation": 6},
             "selected_by_category": {"reentrancy": 17},
             "stage_a_skip_reasons": {"NO_DEPOSIT_FUNCTION": 233, "STATIC_PARSE_FAILED": 229},
             "stage_c": {"outcomes": {"GENERATED": 7, "LEGITIMATE_CHECK_FAILED": 10}}})
    bdir = art / "gen-batch-x"
    _w(bdir / "generated-batch-summary.json", {
        "run_id": "gen-batch-x", "updated_at": "2026-12-02T00:00:00+00:00", "status_counts": {"not_accepted": 1},
        "entries": [{"gen_id": "gen-aaa", "category": "reentrancy", "seeds": {"7": "exported"},
                     "accept": {"qualifies": False, "failed": ["original_violated"], "confirm": None}}]})
    (bdir / "gen-aaa-s7").mkdir(parents=True, exist_ok=True)
    (bdir / "gen-bbb-s7").mkdir(parents=True, exist_ok=True)  # still running, no summary entry
    cases = root / "cases"
    _w(cases / "c-one" / "case.json", {"case_id": "c-one", "class": "reentrancy",
                                       "review": {"status": "UNREVIEWED", "reviewer": None}})
    _w(cases / "c-two" / "case.json", {"case_id": "c-two", "class": "access-control",
                                       "review": {"status": "AUTO_VALIDATED", "reviewer": "automated-validation-v1"}})
    _w(cases / "manifest.json", {"run_id": "cases-run", "funnel": {"counts": {"picked": 5, "accepted": 0}},
                                 "cases": [{"case_id": "c-one", "reference_outcome": {
                                     "faulty": {"verdict": None, "execution_status": "TIMEOUT",
                                                "reason_code": "TIME_BUDGET_EXCEEDED"},
                                     "patched": {"verdict": "UNCONFIRMED", "execution_status": "COMPLETED",
                                                 "reason_code": "NO_VIOLATION_ESTABLISHED",
                                                 "replays_violated": [False, False]}}}]})
    _w(cases / "auto_validation.json", {"policy": "automated-validation-v1", "checked_at": "2026-12-03",
                                        "seed_runs": ["s-a"], "note": "automated validation",
                                        "cases": [{"case_id": "c-two", "qualifies": True, "failed": [],
                                                   "criteria": {"all_seeds": {"detail": {"s-a": {
                                                       "pass": True, "faulty": {"detail": "d1"},
                                                       "patched": {"detail": "d2"}}}}}}]})
    run = art / "demo-run"
    aid = "job-001.t1"
    entries = [
        {"finding_id": "case:x", "finding": {"category": "access-control", "scanner": {"name": "case-seed"},
                                             "location": {"path": "f.sol", "contract": "T"}},
         "prediction": {"rank": 1, "score": 0.65432198, "model_id": "m"},
         "verdict": {"verdict": "CONFIRMED", "execution_status": "COMPLETED",
                     "reason_code": "PROPERTY_VIOLATION_REPLAYED", "attempt_id": aid, "oracle_id": "o",
                     "replays_violated": [True, True]},
         "testing": {"tries": 1}},
        {"finding_id": "fd-unknown", "finding": {"category": "reentrancy"},
         "prediction": {"rank": 2, "score": 0.0123456, "model_id": "m"},
         "verdict": {"verdict": None, "execution_status": "INFRA_ERROR", "reason_code": "ENVIRONMENT_FAILURE"}}]
    _w(run / "report" / "report.json", {"run_id": "demo-run", "entries": entries, "disclaimer": "d"})
    _w(run / "report.json", {"run_id": "demo-run", "jobs": {"outcomes": {"CONFIRMED": 1}}, "rows": []})
    _w(run / "verification" / aid / "inputs" / "proposal" / "proposal.json", {
        "property_id": "P-1", "author": "a", "steps": [{"op": "call", "to": "$victim", "function": "f()",
                                                       "args": [], "value_wei": "0"}]})
    _w(run / "report" / "commitments.json", [{"finding_id": "case:x", "record_id": 5, "block": 9,
                                              "report_hash": "sha256:" + "ef" * 32, "manifest_sha256": "sha256:" + "aa" * 32,
                                              "tx": "0x" + "bb" * 32}])
    _w(run / "report" / "verification.json", {"ok": True, "records": [{"record_id": 5, "bundle_valid": True,
                                                                      "revoked": False}]})
    return art, cases


def visible(page: str) -> str:
    page = re.sub(r"<style>.*?</style>", "", page, flags=re.S)
    page = re.sub(r'<ul class="cite">.*?</ul>', "", page, flags=re.S)  # sha256 of inputs, computed
    page = re.sub(r'<span class="counted"[^>]*>[^<]*</span>', " ", page)
    page = re.sub(r"<svg.*?</svg>", "", page, flags=re.S)  # same values as the table next to it
    return html.unescape(re.sub(r"<[^>]+>", " ", page))


def input_numbers(root: Path) -> set:
    out = set()
    for p in root.rglob("*.json"):
        for t in NUM_RE.findall(p.read_text(encoding="utf-8")):
            t = t.replace(",", "")
            out.add(t)
            if "." in t:
                out.add(f"{float(t):.4f}")
    return out


class ResultsPageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _build(self, **kw):
        art, cases = make_fixture(self.root)
        out = self.root / "out" / "index.html"
        res = B.build(art, out, cases_dir=cases, **kw)
        return res, out.read_text(encoding="utf-8")

    def test_every_number_comes_from_an_input(self):
        res, page = self._build()
        known = input_numbers(self.root)
        text = visible(page)
        bad = [t for t in NUM_RE.findall(text) if t.replace(",", "") not in known and t not in LABEL_NUMBERS]
        self.assertEqual(bad, [], f"numbers on the page not found in any input: {bad}")
        # the computed counts are record counts of the cited inputs
        counted = re.findall(r'<span class="counted"[^>]*>([^<]*)</span>', page)
        self.assertIn("2", counted)  # registry entries
        self.assertIn("1", counted)  # one case per review status
        for marker in ("41,207", "7,311", "0.8123", "0.7765", "0.6543", "GENERATED", "NO_DEPOSIT_FUNCTION"):
            self.assertIn(marker, text)
        self.assertIn('v2 <span class="current">(current)</span>', page)
        self.assertIn('<span class="current">(latest)</span>', page)
        self.assertIn("gen-bbb", text)  # in-progress directory listed, no outcome invented

    def test_missing_inputs_render_not_available(self):
        empty = self.root / "empty"
        empty.mkdir()
        out = self.root / "o.html"
        B.build(empty, out, cases_dir=self.root / "no-cases")
        page = out.read_text(encoding="utf-8")
        self.assertGreaterEqual(page.count("not available (input missing:"), 6)
        text = visible(page)
        self.assertNotRegex(text, r"(?<![\w.])0(?![\w.])", "a missing input must not render as 0")

    def test_size_limit(self):
        res, page = self._build()
        self.assertLess(res["bytes"], B.MAX_BYTES)
        old = B.MAX_BYTES
        try:
            B.MAX_BYTES = 100
            with self.assertRaises(SystemExit):
                self._build()
        finally:
            B.MAX_BYTES = old

    def test_no_external_urls(self):
        _, page = self._build()
        self.assertNotRegex(page, r"""(?i)(src|href)\s*=\s*["']?\s*(https?:)?//""")
        self.assertNotRegex(page, r"(?i)url\(\s*['\"]?https?:")
        self.assertNotRegex(page, r"(?i)@import")
        self.assertNotIn("<script", page.lower())

    def test_unknown_verdict_renders_unknown(self):
        _, page = self._build()
        text = visible(page)
        self.assertIn("unknown (no verdict: INFRA_ERROR / ENVIRONMENT_FAILURE)", text)
        self.assertIn("unknown (no verdict: TIMEOUT / TIME_BUDGET_EXCEEDED)", text)
        self.assertIn("unknown (no confirming run)", text)
        self.assertNotRegex(text.lower(), r"\bsafe\b|negative verdict")
        self.assertIn("CONFIRMED / PROPERTY_VIOLATION_REPLAYED", text)

    def test_default_demo_run_is_newest_confirmed(self):
        art, _ = make_fixture(self.root)
        self.assertEqual(B.find_demo_run(art), art / "demo-run")


if __name__ == "__main__":
    unittest.main()
