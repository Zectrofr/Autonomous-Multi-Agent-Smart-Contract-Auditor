"""AMASCA Console API tests (fixture trees, stubbed pipeline child: no Docker, no model, no chain).

Run: .venv\\Scripts\\python -m unittest discover -s tests/app -v
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import fixtures as F  # noqa: E402
from app.api import audit, config as C  # noqa: E402
from app.api.main import create_app  # noqa: E402
from app.api.testing import TestClient  # noqa: E402

VERDICTS = {"CONFIRMED", "UNCONFIRMED", "VERIFIED_NEGATIVE_SCOPE", None}
ENV_KEYS = ("AMASCA_CONSOLE_REPO", "AMASCA_CONSOLE_ARTIFACTS", "AMASCA_CONSOLE_CORPUS", "AMASCA_CONSOLE_STUB",
            "AMASCA_CONSOLE_STUB_DELAY")
NEGATIVE_WORDS = ("NEGATIVE_SCOPE", "safe", "SAFE", "pass", "PASS")


class EnvCase(unittest.TestCase):
    """Temp repo / artifacts / corpus trees, selected through the AMASCA_CONSOLE_* variables."""

    build = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows: a child log may close late
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.art = base / "artifacts"
        self.corpus = base / "corpus"
        for d in (self.repo, self.art, self.corpus):
            d.mkdir()
        if self.build:
            F.build_repo(self.repo)
            F.build_artifacts(self.art)
            F.build_corpus(self.corpus)
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
        os.environ.update(AMASCA_CONSOLE_REPO=str(self.repo), AMASCA_CONSOLE_ARTIFACTS=str(self.art),
                          AMASCA_CONSOLE_CORPUS=str(self.corpus))
        self.client = TestClient(create_app())

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def get(self, url, status=200):
        r = self.client.get(url)
        self.assertEqual(r.status_code, status, r.text[:500])
        return r.json()


class ReadEndpoints(EnvCase):
    def test_health(self):
        h = self.get("/api/health")
        self.assertTrue(h["ok"])
        self.assertIn("repo_head", h)

    def test_overview_kpis_from_files(self):
        o = self.get("/api/overview")
        k = o["kpis"]
        self.assertEqual(k["inventory"], 8117)
        self.assertEqual(k["scan_set"], 1000)
        self.assertEqual(k["scanned"], 940)
        self.assertEqual(k["findings"], 12345)
        self.assertEqual(k["validated_cases"], 1)
        self.assertEqual(k["cases_total"], 2)
        self.assertEqual(k["verifier_positives"], 5)       # latest snapshot v2
        self.assertEqual(k["latest_snapshot"], "v2")
        self.assertEqual(k["promoted"]["C1"]["model_id"], "C1:run1/unmatched_as_0")   # latest promoted C1
        self.assertEqual(k["promoted"]["C1"]["curated_pr_auc"]["mean"], 0.72)
        self.assertEqual(k["promoted"]["C2"]["curated_pr_auc"]["ci95"], [0.64, 0.84])
        self.assertEqual(o["missing"], [])
        self.assertEqual(o["recent_runs"][0]["run_id"], "demo-run")
        self.assertTrue(o["sources"])

    def test_dataset(self):
        d = self.get("/api/dataset")
        self.assertEqual(d["funnel"]["raw_unique"], 8117)
        self.assertEqual(d["funnel"]["inventory"], 5000)
        self.assertEqual(d["funnel"]["compiled"], 950)
        self.assertEqual(d["by_split"]["train"]["scan_set"], 800)
        self.assertEqual(d["statuses"]["scan_timeout"], 10)
        names = {s["name"]: s for s in d["sources_list"]}
        self.assertEqual(names["smartbugs-curated"]["count"], 143)
        self.assertEqual(names["smartbugs-curated"]["licence"], "Apache-2.0")
        self.assertIsNone(names["smartbugs-curated"]["status"])   # not recorded -> unknown, not "ok"
        self.assertEqual(names["disl"]["status"], "not obtained")

    def test_models_comparison(self):
        m = self.get("/api/models")
        self.assertEqual(len(m["entries"]), 3)
        self.assertEqual(m["promoted"]["C1"]["seq"], 1)
        arms = {(c["arm"], c["pool"]): c for c in m["comparison"]}
        self.assertEqual(arms[("C1 XGBoost", "curated_test")]["mean"], 0.72)
        self.assertEqual(arms[("C2 GNN", "test")]["mean"], 0.97)
        self.assertEqual(arms[("severity baseline", "curated_test")]["mean"], 0.28)
        self.assertEqual(arms[("severity baseline", "curated_test")]["n_seeds"], 1)
        self.assertEqual(arms[("random baseline", "validation")]["ci95"], [0.04, 0.09])
        self.assertIn("promotion-v1", m["rules"])
        self.assertEqual(m["missing"], [])

    def test_verification(self):
        v = self.get("/api/verification")
        cases = {c["case_id"]: c for c in v["cases"]}
        a, b = cases["case-a"], cases["case-b"]
        self.assertEqual(a["review_status"], "AUTO_VALIDATED")
        self.assertEqual(a["faulty"]["verdict"], "CONFIRMED")
        self.assertEqual(a["patched"]["verdict"], "UNCONFIRMED")
        self.assertEqual(a["variants"], {"total": 2, "pinned": 1})
        self.assertEqual({k: a["auto_validation"][k] for k in ("qualifies", "failed")}, {"qualifies": True, "failed": []})
        self.assertIsNone(v["reference_rerun"])               # no re-run file in the fixture tree
        self.assertIsNone(a["rerun"])
        self.assertIsNone(b["faulty"]["verdict"])            # timeout stays a null verdict
        self.assertEqual(b["faulty"]["execution_status"], "TIMEOUT")
        self.assertIsNone(b["patched"])                      # not recorded -> null, never a negative
        self.assertIsNone(b["variants"])
        self.assertEqual(v["status_counts"], {"AUTO_VALIDATED": 1, "UNREVIEWED": 1})
        self.assertEqual(v["case_manifest"]["run_id"], "fixture-cases")   # run that recorded the reference outcomes
        snaps = {s["version"]: s for s in v["snapshots"]}
        self.assertTrue(snaps["v1"]["current"])
        self.assertFalse(snaps["v1"]["latest"])
        self.assertTrue(snaps["v2"]["latest"])
        self.assertEqual(v["generated"]["selection"]["stage_c_outcomes"], {"generated": 4})
        self.assertIsNone(v["generated"]["batch"]["entries"][0]["confirm"])

    def test_runs_list_and_detail(self):
        rs = self.get("/api/runs")
        self.assertEqual([r["run_id"] for r in rs], ["demo-run"])
        r = rs[0]
        self.assertEqual(r["verdict_counts"], {"CONFIRMED": 1, "no_verdict": 2})
        self.assertEqual(r["contract_sha256"], "e" * 64)
        self.assertEqual(r["model"], "qwen2.5-coder:14b")
        self.assertEqual(r["stage_ms_total"], 8 + 3046 + 1 + 1086 + 4 + 0 + 49364 + 7138 + 24 + 6)
        d = self.get("/api/runs/demo-run")
        self.assertEqual(d["report"]["run_id"], "demo-run")
        self.assertEqual(d["stages"][1]["offset_ms"], 0)
        self.assertEqual(d["stages"][6]["offset_ms"], 21000)
        self.get("/api/runs/no-such-run", 404)
        self.get("/api/runs/..%2F..%2Fetc", 404)

    def test_report_md(self):
        r = self.client.get("/api/runs/demo-run/report.md")
        self.assertEqual(r.status_code, 404)                 # absent file -> not available, no placeholder
        text = "# Run demo-run\n\n| rank | finding |\n|---|---|\n| 1 | fd-1 |\n"
        (self.art / "demo-run" / "report.md").write_text(text, encoding="utf-8", newline="\n")
        r = self.client.get("/api/runs/demo-run/report.md")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.headers["content-type"].startswith("text/markdown"))
        self.assertEqual(r.text, text)
        self.assertEqual(self.client.get("/api/runs/no-such-run/report.md").status_code, 404)

    def test_evidence_zip(self):
        import io, zipfile
        r = self.client.get("/api/runs/demo-run/evidence.zip")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "application/zip")
        self.assertIn("demo-run-evidence.zip", r.headers["content-disposition"])
        names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
        self.assertIn("demo-run/report.json", names)
        self.assertTrue(all(n.startswith("demo-run/") for n in names))
        self.assertEqual(self.client.get("/api/runs/no-such-run/evidence.zip").status_code, 404)
        self.assertEqual(self.client.get("/api/runs/..%2F..%2Fetc/evidence.zip").status_code, 404)

    def test_source_attempts_manifest_registry(self):
        s = self.get("/api/runs/demo-run/source")
        self.assertEqual(s["text"], F.FAULTY_SOL)
        self.assertEqual(s["findings"][0]["lines"], [1, 1])
        a = self.get("/api/runs/demo-run/attempts")["attempts"]
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0]["verdict"], "CONFIRMED")
        self.assertEqual(a[0]["try"], 1)
        self.assertEqual(a[0]["proposal_steps"][0]["function"], "f()")
        m = self.get("/api/runs/demo-run/manifest/job-001-case-a.faulty.t1")
        self.assertEqual(m["schema"], "amasca.evidence-manifest/v1")
        self.get("/api/runs/demo-run/manifest/nope", 404)
        reg = self.get("/api/runs/demo-run/registry")
        self.assertEqual(reg["records"][0]["record_id"], 1)
        self.assertTrue(reg["records"][0]["bundle_valid"])
        self.assertEqual(reg["records"][0]["block"], 3)

    def test_replay_ordering(self):
        rp = self.get("/api/runs/demo-run/replay")
        ev = rp["events"]
        offs = [e["offset_ms"] for e in ev]
        self.assertEqual(offs, sorted(offs))
        self.assertEqual(ev[0], {**ev[0], "type": "stage", "stage": "source", "status": "running", "offset_ms": 0})
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(ev[-1]["exit_code"], 0)
        names = [(e.get("stage"), e.get("status")) for e in ev if e["type"] == "stage"]
        for stage in ("source", "scan", "agent", "report"):
            self.assertLess(names.index((stage, "running")), names.index((stage, [s for n, s in names if n == stage][1])))
        i_run = next(i for i, e in enumerate(ev) if e.get("stage") == "agent" and e["status"] == "running")
        i_end = next(i for i, e in enumerate(ev) if e.get("stage") == "agent" and e["status"] != "running")
        i_att = next(i for i, e in enumerate(ev) if e["type"] == "attempt")
        self.assertTrue(i_run < i_att < i_end)
        self.assertEqual(ev[i_att]["offset_ms"], 51000)      # 23:10:40 - 23:09:49
        self.assertEqual(ev[i_end]["offset_ms"], 21000 + 49364)
        # a skipped stage has only its final event (as in the live stream)
        w = [e for e in ev if e.get("stage") == "warmup"]
        self.assertEqual([e["status"] for e in w], ["skipped"])

    def test_demo_contracts_and_models_available(self):
        dc = self.get("/api/demo-contracts")
        ids = [d["id"] for d in dc]
        self.assertIn("case-a.faulty", ids)
        self.assertIn("case-a.patched", ids)
        self.assertNotIn("case-b.faulty", ids)     # UNREVIEWED case is not offered
        self.assertIn("demo-Pool", ids)
        pool = next(d for d in dc if d["id"] == "demo-Pool")
        self.assertEqual(pool["expected_note"], "A demo pool for the walkthrough. Second line.")
        fa = next(d for d in dc if d["id"] == "case-a.faulty")
        self.assertIn("CONFIRMED / PROPERTY_VIOLATION_REPLAYED", fa["expected_note"])
        self.assertEqual(len(fa["sha256"]), 64)
        ma = self.get("/api/models/available")
        self.assertIn("ollama", ma["providers"])
        from pipeline import run as R
        self.assertEqual(ma["default_models"]["ollama"], R.DEFAULT_OLLAMA_MODEL)
        self.assertEqual(ma["models_seen_in_runs"]["ollama"], ["qwen2.5-coder:14b"])

    def test_spa_fallback_without_frontend(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("AMASCA Console", r.text)
        self.assertEqual(self.client.get("/api/nope").status_code, 404)


class MissingInputs(EnvCase):
    build = False

    def test_overview_nulls_and_missing(self):
        o = self.get("/api/overview")
        k = o["kpis"]
        for key in ("inventory", "scan_set", "scanned", "findings", "validated_cases", "cases_total",
                    "verifier_positives", "latest_snapshot"):
            self.assertIsNone(k[key], key)
        self.assertEqual(k["promoted"], {"C1": None, "C2": None})
        miss = " ".join(o["missing"])
        for frag in ("index_stats.json", "funnel.json", "case.json", "registry.json", "labels"):
            self.assertIn(frag, miss)

    def test_dataset_models_verification_missing(self):
        d = self.get("/api/dataset")
        self.assertIsNone(d["funnel"]["inventory"])
        self.assertIsNone(d["funnel"]["raw_unique"])
        self.assertIsNone(d["sources_list"])
        self.assertTrue(any("provenance.json" in m for m in d["missing"]))
        m = self.get("/api/models")
        self.assertIsNone(m["entries"])
        self.assertEqual(m["comparison"], [])
        self.assertTrue(any("registry.json" in x for x in m["missing"]))
        v = self.get("/api/verification")
        self.assertEqual(v["cases"], [])
        self.assertIsNone(v["generated"]["selection"])
        self.assertTrue(any("gen-sel-" in x for x in v["missing"]))
        self.assertEqual(self.get("/api/runs"), [])

    def test_missing_positive_key_is_null(self):
        F.w(self.art / "labels" / "v1" / "manifest.json", {"counts": {"by_label_value": {"UNLABELED": 4}}})
        o = self.get("/api/overview")
        self.assertIsNone(o["kpis"]["verifier_positives"])
        self.assertTrue(any("by_label_value.POSITIVE" in m for m in o["missing"]))

    def test_baseline_missing_listed(self):
        F.build_artifacts(self.art)
        (self.art / "models" / "run1" / "manifest.json").unlink()
        m = self.get("/api/models")
        self.assertFalse([c for c in m["comparison"] if "baseline" in c["arm"]])
        self.assertTrue(any("run1" in x and "manifest.json" in x for x in m["missing"]))


class NeverNegative(EnvCase):
    def test_untested_rows_never_negative(self):
        runs = self.get("/api/runs")
        for r in runs:
            self.assertNotIn("NEGATIVE", json.dumps(r["verdict_counts"]))
        for url in ("/api/runs/demo-run/attempts", "/api/runs/demo-run/replay", "/api/verification"):
            body = self.get(url)
            for obj in _walk(body):
                if "verdict" in obj:
                    self.assertIn(obj["verdict"], VERDICTS, url)
                    if obj["verdict"] is None:
                        self.assertNotIn(obj.get("label"), NEGATIVE_WORDS)
        rows = self.get("/api/runs/demo-run")["report"]["rows"]
        for row in rows[1:]:
            self.assertIsNone(row["outcome"]["verdict"])
        # a timed-out reference outcome stays a null verdict, a missing side stays null
        b = next(c for c in self.get("/api/verification")["cases"] if c["case_id"] == "case-b")
        self.assertIsNone(b["faulty"]["verdict"])
        self.assertIsNone(b["patched"])

    def test_summary_counts_unknown_as_no_verdict(self):
        from app.api.runs import verdict_counts
        rows = [{"outcome": {"verdict": None, "execution_status": s}} for s in
                ("TIMEOUT", "INFRA_ERROR", "NOT_TESTED", "UNSUPPORTED", "REJECTED", "BUILD_ERROR")]
        self.assertEqual(verdict_counts(rows), {"no_verdict": 6})


def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


class AuditInput(EnvCase):
    def post(self, body, status):
        r = self.client.post("/api/audit", json=body)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def test_rejects_bad_input(self):
        before = set(os.listdir(self.art))
        self.assertIn(".sol", self.post({"source_text": "contract A {}", "filename": "a.txt"}, 400)["error"])
        big = "// x\n" * (C_MAX // 5 + 10)
        self.assertIn("limit", self.post({"source_text": big, "filename": "a.sol"}, 400)["error"])
        self.assertIn("unknown contract_id", self.post({"contract_id": "../../etc/passwd"}, 400)["error"])
        self.assertIn("unknown contract_id", self.post({"contract_id": "case-b.faulty"}, 400)["error"])
        self.post({"contract_id": "case-a.faulty", "source_text": "contract A {}"}, 400)
        self.post({"contract_id": "case-a.faulty", "provider": "other"}, 400)
        self.post({"contract_id": "case-a.faulty", "model": "x; rm -rf /"}, 400)
        self.post({"contract_id": "case-a.faulty", "top_k": 0}, 400)
        self.assertEqual(set(os.listdir(self.art)), before)   # nothing created for rejected input

    def test_run_id_format(self):
        rid = audit.new_run_id("Case A / faulty.sol")
        self.assertRegex(rid, r"^console-\d{8}-\d{6}-case-a-faulty-so")
        self.assertTrue(C.safe_id(rid))


C_MAX = audit.MAX_SOURCE_BYTES


class StubRun(EnvCase):
    """POST /api/audit -> background child in stub mode -> SSE stream until done."""

    def setUp(self):
        super().setUp()
        os.environ["AMASCA_CONSOLE_STUB"] = "1"
        os.environ["AMASCA_CONSOLE_STUB_DELAY"] = "0.3"
        self.old_idle = audit.IDLE_LIMIT_S
        audit.IDLE_LIMIT_S = 120

    def tearDown(self):
        audit.IDLE_LIMIT_S = self.old_idle
        for p in audit.PROCS.values():
            if p.poll() is None:
                p.kill()
            p.wait(timeout=30)
        audit.PROCS.clear()
        super().tearDown()

    def stream(self, run_id):
        events = []
        with self.client.stream("GET", f"/api/audit/{run_id}/events") as r:
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.headers["content-type"].startswith("text/event-stream"))
            for line in r.iter_lines():
                if line.startswith("data: "):
                    events.append(json.loads(line[6:]))
        return events

    def check_events(self, run_id, events):
        log = (self.art / run_id / "console-child.log")
        msg = log.read_text(encoding="utf-8", errors="replace")[-3000:] if log.is_file() else ""
        self.assertEqual(events[-1]["type"], "done", msg)
        self.assertEqual(events[-1]["exit_code"], 0, msg)
        self.assertFalse([e for e in events if e["type"] == "error"], msg)
        from pipeline import run as R
        finals = [e["stage"] for e in events if e["type"] == "stage" and e["status"] != "running"
                  and not e.get("update")]
        self.assertEqual(finals, list(R.STAGES))
        running = [e["stage"] for e in events if e["type"] == "stage" and e["status"] == "running"]
        self.assertEqual(running, list(R.STAGES))
        att = [e for e in events if e["type"] == "attempt"]
        self.assertEqual(sorted(a["attempt_id"] for a in att), sorted(set(a["attempt_id"] for a in att)))  # dedupe
        by = {a["attempt_id"]: a for a in att}
        t1, t2 = (by[k] for k in sorted(by))
        self.assertIsNone(t1["verdict"])
        self.assertEqual(t1["execution_status"], "BUILD_ERROR")
        self.assertEqual(t2["verdict"], "UNCONFIRMED")
        self.assertEqual(t2["try"], 2)
        for e in events:
            self.assertIn("t", e)

    def test_demo_contract_stream(self):
        r = self.client.post("/api/audit", json={"contract_id": "case-a.faulty", "top_k": 3,
                                                 "provider": "ollama", "model": "qwen2.5-coder:7b"})
        self.assertEqual(r.status_code, 200, r.text)
        run_id = r.json()["run_id"]
        self.assertTrue(run_id.startswith("console-"))
        events = self.stream(run_id)
        self.check_events(run_id, events)
        self.assertTrue((self.art / run_id / "report.json").is_file())
        # the finished console run is listed and replays from its recorded events
        runs = {x["run_id"]: x for x in self.get("/api/runs")}
        self.assertTrue(runs[run_id]["has_report"])
        self.assertTrue(r.json()["stub"])                     # stub runs are marked as such
        self.assertTrue(runs[run_id]["stub"])
        self.assertTrue(self.get(f"/api/runs/{run_id}")["stub"])
        self.assertIsNone(runs["demo-run"]["stub"])           # not a console run: no request record
        rp = self.get(f"/api/runs/{run_id}/replay")
        self.assertEqual(rp["timing_source"], "console-events.jsonl")
        offs = [e["offset_ms"] for e in rp["events"]]
        self.assertEqual(offs, sorted(offs))
        self.assertEqual(rp["events"][-1]["type"], "done")
        att = [e for e in rp["events"] if e["type"] == "attempt"]       # attempts come from the verification files
        self.assertEqual(len(att), 2)
        self.assertTrue(all(isinstance(a["offset_ms"], int) for a in att))

    def test_pasted_source_stream(self):
        r = self.client.post("/api/audit", json={"source_text": F.FAULTY_SOL, "filename": "My Token.sol", "top_k": 2})
        self.assertEqual(r.status_code, 200, r.text)
        run_id = r.json()["run_id"]
        self.assertTrue((self.art / run_id / "input" / "My_Token.sol").is_file())
        self.check_events(run_id, self.stream(run_id))

    def test_child_direct(self):
        rid = "console-direct"
        contract = self.repo / "verification" / "cases" / "case-a" / "faulty.sol"
        cp = subprocess.run([sys.executable, "-m", "app.api.run_child", "--contract", str(contract), "--run-id", rid,
                             "--artifacts-root", str(self.art)], cwd=str(C.CODE_ROOT), env=C.child_env(),
                            capture_output=True, text=True, timeout=300)
        self.assertEqual(cp.returncode, 0, cp.stdout[-2000:] + cp.stderr[-2000:])
        lines = [json.loads(x) for x in (self.art / rid / "console-events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(lines[-1], {**lines[-1], "type": "done", "exit_code": 0})
        self.assertEqual(lines[0]["type"], "stage")
        self.assertEqual(json.loads((self.art / rid / "console-child.json").read_text(encoding="utf-8"))["stub"], True)


@unittest.skipUnless((C.CODE_ROOT / "artifacts" / "models" / "registry.json").is_file(),
                     "real artifacts/models/registry.json not present")
class RealArtifactsSmoke(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.pop(k, None) for k in ENV_KEYS}
        self.client = TestClient(create_app())

    def tearDown(self):
        for k, v in self.saved.items():
            if v is not None:
                os.environ[k] = v

    def test_real_endpoints(self):
        for url in ("/api/overview", "/api/dataset", "/api/models", "/api/verification", "/api/runs"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
        m = self.client.get("/api/models").json()
        self.assertTrue(m["entries"])
        self.assertIsNotNone(m["promoted"]["C1"])
        o = self.client.get("/api/overview").json()
        self.assertEqual(set(o["kpis"]), {"inventory", "scan_set", "scanned", "findings", "validated_cases", "qualifies_now",
                                          "cases_total", "verifier_positives", "latest_snapshot", "promoted"})
        for k, v in o["kpis"].items():
            if v is None:
                self.assertTrue(o["missing"], k)   # every null comes with a missing path


class PolishChecks(EnvCase):
    """Console polish: reference re-run source, criteria drift reason, latest real run, registry check file,
    preflight of Ollama / Docker."""

    def _rerun(self, run_id, cases, mtime):
        attempts = []
        for cid in cases:
            for side, verdict, reason in (("faulty", "CONFIRMED", "PROPERTY_VIOLATION_REPLAYED"),
                                          ("patched", "UNCONFIRMED", "NO_VIOLATION_ESTABLISHED")):
                for target in ("base", "v1", "v2"):
                    attempts.append({"attempt_id": f"{cid}.{side}.{target}", "case_id": cid, "side": side,
                                     "target": target, "verdict": verdict, "execution_status": "COMPLETED",
                                     "reason_code": reason})
        p = F.w(self.art / run_id / "auto_validation" / "rerun.json",
                {"run_id": run_id, "policy": "automated-validation-v1", "attempts": attempts})
        os.utime(p, (mtime, mtime))

    def test_reference_rerun_is_primary(self):
        self._rerun("auto-val-old", ["case-a", "case-b"], 1_700_000_000)
        self._rerun("auto-val-new", ["case-a"], 1_800_000_000)
        v = self.get("/api/verification")
        rr = v["reference_rerun"]
        self.assertEqual(rr["run_id"], "auto-val-new")          # newest file by modification time
        self.assertEqual(rr["totals"], {"faulty": {"targets": 3, "CONFIRMED": 3},
                                        "patched": {"targets": 3, "UNCONFIRMED": 3}})
        self.assertTrue(rr["written_at"].startswith("2027-01-15"))
        cases = {c["case_id"]: c for c in v["cases"]}
        self.assertEqual([t["verdict"] for t in cases["case-a"]["rerun"]["faulty"]], ["CONFIRMED"] * 3)
        self.assertEqual([t["target"] for t in cases["case-a"]["rerun"]["patched"]], ["base", "v1", "v2"])
        self.assertIsNone(cases["case-b"]["rerun"])               # not in the newest re-run: null, not a result
        self.assertEqual(cases["case-a"]["faulty"]["verdict"], "CONFIRMED")   # earlier run kept

    def test_auto_validated_case_criteria_reason(self):
        F.w(self.repo / "verification" / "cases" / "auto_validation.json", {
            "policy": "automated-validation-v1", "checked_at": "2026-12-10T21:12:24+00:00", "seed_runs": ["s1", "s2"],
            "cases": [{"case_id": "case-a", "qualifies": False, "failed": ["faulty_replays_violated", "all_seeds"],
                       "criteria": {
                           "faulty_replays_violated": {"pass": False, "detail": {
                               "verdict": "UNCONFIRMED", "reason_code": "EVIDENCE_INCOMPLETE",
                               "stale": "recipe.faulty.json: run used sha256 aaa, file on disk is bbb"}},
                           "all_seeds": {"pass": False, "detail": {
                               "s1": {"faulty": {"detail": "no job"}, "patched": {"detail": "no job"}, "pass": False},
                               "s2": {"faulty": {"detail": "no job"}, "patched": {"detail": "no job"}, "pass": False}}}}}]})
        v = self.get("/api/verification")
        a = {c["case_id"]: c for c in v["cases"]}["case-a"]
        self.assertEqual(a["review_status"], "AUTO_VALIDATED")    # case.json is read, never changed
        av = a["auto_validation"]
        self.assertFalse(av["qualifies"])
        self.assertEqual(av["checked_at"], "2026-12-10T21:12:24+00:00")
        self.assertIn("file on disk is bbb", av["failed_detail"]["faulty_replays_violated"])
        self.assertEqual(av["failed_detail"]["all_seeds"], "no job for this case in seed runs s1, s2")
        self.assertEqual(a["review_date"], "2026-12-09")

    def test_overview_latest_real_run(self):
        # a newer stub run is skipped: its outcomes are not real results
        stub = F.build_run(self.art / "console-stub", run_id="console-stub")
        rep = json.loads((stub / "report.json").read_text(encoding="utf-8"))
        rep["written_at"] = "2026-12-18T10:00:00+00:00"
        F.w(stub / "report.json", rep)
        F.w(stub / "console-request.json", {"run_id": "console-stub", "stub": True})
        lr = self.get("/api/overview")["latest_run"]
        self.assertEqual(lr["run_id"], "demo-run")
        self.assertEqual(lr["attempts"], 1)
        self.assertEqual(lr["verdicts"], {"CONFIRMED": 1})
        self.assertEqual(lr["registry"], {"ok": True, "records": 1, "checked_at": None,
                                          "source": "report/verification.json"})

    def test_overview_latest_run_none(self):
        import shutil
        shutil.rmtree(self.art / "demo-run")
        self.assertIsNone(self.get("/api/overview")["latest_run"])

    def test_verify_registry_keeps_recorded_file(self):
        from app.api import runs
        recorded = self.art / "demo-run" / "report" / "verification.json"
        before = recorded.read_bytes()

        def fake_check(cmd, timeout_s, *, parse_json):
            # the real command rewrites report/verification.json
            recorded.write_text(json.dumps({"ok": False, "rewritten": True}), encoding="utf-8")
            return {"command": "python -m agent.report verify", "ok": True, "records": [{"record_id": 1}],
                    "problems": [], "exit_code": 0, "status": "completed", "output": "{}"}

        saved = runs._run_check
        runs._run_check = fake_check
        try:
            r = self.client.post("/api/runs/demo-run/verify-registry")
        finally:
            runs._run_check = saved
        self.assertEqual(r.status_code, 200, r.text[:300])
        self.assertEqual(recorded.read_bytes(), before)            # recorded result unchanged
        out = self.art / "demo-run" / "report" / "registry-verify.json"
        saved_res = json.loads(out.read_text(encoding="utf-8"))
        self.assertTrue(saved_res["ok"])
        self.assertIn("verified_at", saved_res)
        reg = self.get("/api/runs/demo-run/registry")
        self.assertEqual(reg["console_verify"]["verified_at"], saved_res["verified_at"])
        self.assertTrue(reg["verification"]["ok"])                 # still the run's own record
        lr = self.get("/api/overview")["latest_run"]
        self.assertEqual(lr["registry"]["source"], "report/registry-verify.json")

    def _post_with(self, ollama, docker):
        os.environ.pop("AMASCA_CONSOLE_STUB", None)
        saved = (audit.check_ollama, audit.check_docker)
        audit.check_ollama = lambda model, timeout_s=4.0: ollama
        audit.check_docker = lambda timeout_s=15.0: docker
        try:
            return self.client.post("/api/audit", json={"contract_id": "case-a.faulty", "provider": "ollama"})
        finally:
            audit.check_ollama, audit.check_docker = saved

    def test_preflight_blocks_without_ollama_or_docker(self):
        dirs_before = sorted(p.name for p in self.art.iterdir())
        r = self._post_with("Ollama is not reachable at http://localhost:11434", "the Docker engine is not running")
        self.assertEqual(r.status_code, 503, r.text[:300])
        body = r.json()
        self.assertEqual([m["component"] for m in body["missing"]], ["Ollama", "Docker"])
        self.assertIn("Ollama, Docker are not available", body["error"])
        self.assertEqual(body["replay_run_id"], "demo-run")       # a recorded run with a CONFIRMED row
        self.assertEqual(sorted(p.name for p in self.art.iterdir()), dirs_before)   # nothing started

        r = self._post_with(None, "the Docker engine is not running")
        self.assertEqual(r.status_code, 503)
        self.assertEqual([m["component"] for m in r.json()["missing"]], ["Docker"])

    def test_preflight_unknown_contract_is_input_error(self):
        os.environ.pop("AMASCA_CONSOLE_STUB", None)
        r = self.client.post("/api/audit", json={"contract_id": "nope", "provider": "ollama"})
        self.assertEqual(r.status_code, 400)


class UxChecks(EnvCase):
    """Console UX pass: demo cards read the reference re-run, GET /api/preflight, one run at a time, cancel."""

    _rerun = PolishChecks._rerun

    def tearDown(self):
        for p in audit.PROCS.values():
            if p.poll() is None:
                p.kill()
            p.wait(timeout=30)
        audit.PROCS.clear()
        audit.RUN_STUB.clear()
        super().tearDown()

    def test_demo_contracts_read_reference_rerun(self):
        self._rerun("auto-val-new", ["case-a"], 1_800_000_000)
        demos = {d["id"]: d for d in self.get("/api/demo-contracts")}
        f = demos["case-a.faulty"]["reference_rerun"]
        self.assertEqual((f["run_id"], f["in_rerun"], f["targets"], f["counts"]),
                         ("auto-val-new", True, 3, {"CONFIRMED": 3}))
        p = demos["case-a.patched"]["reference_rerun"]
        self.assertEqual(p["counts"], {"UNCONFIRMED": 3})
        # same figures as the Verification page
        v = {c["case_id"]: c for c in self.get("/api/verification")["cases"]}["case-a"]["rerun"]
        self.assertEqual(len(v["faulty"]), f["targets"])
        others = [d for d in demos.values() if d.get("case_id") and d["case_id"] != "case-a"]
        for d in others:                                   # not in the re-run: no outcome, not a negative
            self.assertFalse(d["reference_rerun"]["in_rerun"])
            self.assertEqual(d["reference_rerun"]["counts"], {})
        self.assertIn("run_id", demos["case-a.faulty"]["earlier_run"])

    def test_case_figures_one_source(self):
        ov = self.get("/api/overview")["kpis"]
        vk = self.get("/api/verification")["kpis"]
        self.assertEqual((vk["validated_cases"], vk["cases_total"], vk["qualifies_now"]),
                         (ov["validated_cases"], ov["cases_total"], ov["qualifies_now"]))
        self.assertIsNotNone(vk["validated_cases"])

    def test_stage_estimates(self):
        e = self.get("/api/stage-estimates?model=qwen2.5-coder:14b")
        self.assertEqual(e["n"], 0)                          # fixture runs are not console runs: no estimate
        self.assertEqual(e["stages"], {})
        for i, ms in enumerate((1000, 3000, 2000)):
            rid = f"console-est-{i}"
            d = F.build_run(self.art / rid, run_id=rid)
            F.w(d / "console-request.json", {"run_id": rid, "stub": False})
            (d / "console-events.jsonl").write_text("", encoding="utf-8")
            rep = json.loads((d / "report.json").read_text(encoding="utf-8"))
            for st in rep["stages"]:
                st["ms"] = ms
            F.w(d / "report.json", rep)
        model = json.loads((self.art / "console-est-0" / "report.json").read_text(encoding="utf-8"))["provider"]["model_id"]
        e = self.get(f"/api/stage-estimates?model={model}")
        self.assertEqual(e["n"], 3)
        self.assertEqual(e["stages"]["scan"], {"median_ms": 2000, "n": 3})
        self.assertNotIn("warmup", e["stages"])              # skipped stages give no estimate
        self.assertEqual(self.get("/api/stage-estimates?model=other")["n"], 0)

    def test_attempt_replays_copied(self):
        a = self.get("/api/runs/demo-run/attempts")["attempts"][0]
        self.assertIsNone(a["replays"])                       # not recorded: null, not a mismatch
        F.w(self.art / "demo-run" / "verification" / a["attempt_id"] / "replay_comparison.json",
            {"observation_digests": ["aa", "aa"], "digests_match": True, "violated": [True, True],
             "evidence_complete": [True, True], "attribution_ok": [True, True], "runs": []})
        r = self.get("/api/runs/demo-run/attempts")["attempts"][0]["replays"]
        self.assertEqual(r["observation_digests"], ["aa", "aa"])
        self.assertTrue(r["digests_match"])

    def test_demo_contracts_without_rerun(self):
        for d in self.get("/api/demo-contracts"):
            if d.get("case_id"):
                self.assertIsNone(d["reference_rerun"])    # no re-run file: unknown

    def _patched_checks(self, ollama, docker, foundry):
        saved = (audit.check_ollama, audit.check_docker, audit.check_foundry)
        audit.check_ollama = lambda model, timeout_s=4.0: ollama
        audit.check_docker = lambda timeout_s=15.0: docker
        audit.check_foundry = lambda: foundry
        return saved

    def test_preflight_endpoint(self):
        saved = self._patched_checks("Ollama is not reachable at http://localhost:1", None, None)
        old_iso = os.environ.get("AMASCA_ISOLATION")
        try:
            pf = self.get("/api/preflight")
            self.assertIs(pf["ollama"]["ok"], False)
            self.assertIn("not reachable", pf["ollama"]["detail"])
            self.assertIs(pf["docker"]["ok"], True)
            self.assertIs(pf["foundry"]["ok"], True)
            self.assertIsNone(pf["active_run_id"])
            pf = self.get("/api/preflight?model=qwen2.5-coder:7b")
            self.assertEqual(pf["ollama"]["model"], "qwen2.5-coder:7b")
            os.environ["AMASCA_ISOLATION"] = "host"           # Docker not needed: not checked (null), not a failure
            pf = self.get("/api/preflight")
            self.assertIsNone(pf["docker"]["ok"])
            audit.check_foundry = lambda: "forge and anvil not found on PATH"
            self.assertIs(self.get("/api/preflight")["foundry"]["ok"], False)
            self.get("/api/preflight?model=bad%20name!", status=400)
        finally:
            audit.check_ollama, audit.check_docker, audit.check_foundry = saved
            if old_iso is None:
                os.environ.pop("AMASCA_ISOLATION", None)
            else:
                os.environ["AMASCA_ISOLATION"] = old_iso

    def test_foundry_check_real(self):
        r = audit.check_foundry()
        self.assertTrue(r is None or "not found" in r)

    def test_one_run_at_a_time(self):
        class Running:
            pid, returncode = 0, None
            def poll(self): return None
            def kill(self): pass
            def wait(self, timeout=None): return 0
        audit.PROCS["console-busy"] = Running()
        audit.RUN_STUB["console-busy"] = False
        os.environ.pop("AMASCA_CONSOLE_STUB", None)
        dirs_before = sorted(p.name for p in self.art.iterdir())
        r = self.client.post("/api/audit", json={"contract_id": "case-a.faulty", "provider": "ollama"})
        self.assertEqual(r.status_code, 409, r.text[:300])
        self.assertEqual(r.json()["active_run_id"], "console-busy")
        self.assertIn("in progress", r.json()["error"])
        self.assertEqual(sorted(p.name for p in self.art.iterdir()), dirs_before)
        self.assertEqual(audit.active_run(), "console-busy")
        audit.RUN_STUB["console-busy"] = True                # a stub run does not block
        self.assertIsNone(audit.active_run())
        del audit.PROCS["console-busy"]

    def test_cancel_stub_run(self):
        import time
        os.environ["AMASCA_CONSOLE_STUB"] = "1"
        os.environ["AMASCA_CONSOLE_STUB_DELAY"] = "3"
        r = self.client.post("/api/audit", json={"contract_id": "case-a.faulty", "top_k": 3})
        self.assertEqual(r.status_code, 200, r.text)
        rid = r.json()["run_id"]
        ev = self.art / rid / "console-events.jsonl"
        t0 = time.monotonic()
        while time.monotonic() - t0 < 120 and not (ev.is_file() and ev.read_text(encoding="utf-8").strip()):
            time.sleep(0.2)
        res = self.client.post(f"/api/audit/{rid}/cancel")
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertTrue(body["cancelled"], body)
        self.assertTrue(body["unfinished_stages"])
        self.assertIsNot(audit.PROCS[rid].poll(), None)        # the child is stopped
        lines = [json.loads(x) for x in ev.read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertEqual(lines[-1]["type"], "done")
        self.assertIsNone(lines[-1]["exit_code"])              # no exit code: outcome unknown, not a failure
        self.assertEqual(lines[-2]["type"], "cancelled")
        self.assertEqual(lines[-2]["unfinished"], body["unfinished_stages"])
        finals = {e["stage"]: e["status"] for e in lines if e["type"] == "stage" and e["status"] != "running"}
        for st in body["unfinished_stages"]:                  # unfinished stages get no status at all
            self.assertNotIn(st, finals)
        # the stream replays to the end and stops
        with self.client.stream("GET", f"/api/audit/{rid}/events") as s:
            got = [json.loads(l[6:]) for l in s.iter_lines() if l.startswith("data: ")]
        self.assertEqual([e["type"] for e in got[-2:]], ["cancelled", "done"])
        again = self.client.post(f"/api/audit/{rid}/cancel").json()
        self.assertFalse(again["cancelled"])
        self.assertEqual(self.client.post("/api/audit/console-unknown/cancel").status_code, 404)



class LockChecks(EnvCase):
    """2.3: the active-run lock lets the one-run guard and Cancel survive a server restart."""

    RID = "console-20261218-120000-lock-test"

    def _run_dir(self, events):
        d = self.art / self.RID
        d.mkdir()
        (d / "console-events.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in events), encoding="utf-8", newline="\n")
        return d

    def _sleeper(self):
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL)
        self.addCleanup(lambda: (p.poll() is None and p.kill()))
        return p

    def setUp(self):
        super().setUp()
        audit.PROCS.clear()
        audit.RUN_STUB.clear()
        os.environ.pop("AMASCA_CONSOLE_STUB", None)

    def test_guard_and_cancel_after_restart(self):
        d = self._run_dir([{"type": "stage", "stage": "source", "status": "ok", "t": "2026-12-18T12:00:00+00:00",
                            "offset_ms": 0},
                           {"type": "stage", "stage": "scan", "status": "running", "t": "2026-12-18T12:00:01+00:00",
                            "offset_ms": 900}])
        p = self._sleeper()
        audit.write_lock(self.RID, p.pid, False)
        client = TestClient(create_app())                      # a new server process: PROCS is empty
        self.assertEqual(audit.PROCS, {})
        self.assertEqual(audit.active_run(), self.RID)
        self.assertEqual(client.get("/api/preflight").json()["active_run_id"], self.RID)
        before = sorted(x.name for x in self.art.iterdir())
        r = client.post("/api/audit", json={"contract_id": "case-a.faulty", "provider": "ollama"})
        self.assertEqual(r.status_code, 409, r.text[:300])
        self.assertEqual(r.json()["active_run_id"], self.RID)
        self.assertEqual(sorted(x.name for x in self.art.iterdir()), before)   # nothing started
        c = client.post(f"/api/audit/{self.RID}/cancel")
        self.assertEqual(c.status_code, 200, c.text)
        body = c.json()
        self.assertTrue(body["cancelled"], body)
        self.assertIn("scan", body["unfinished_stages"])
        self.assertNotIn("source", body["unfinished_stages"])
        p.wait(timeout=30)
        self.assertIsNotNone(p.poll())                         # the process was stopped
        self.assertFalse(audit.lock_path().exists())
        self.assertIsNone(audit.active_run())
        lines = [json.loads(x) for x in (d / "console-events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([lines[-2]["type"], lines[-1]["type"]], ["cancelled", "done"])
        self.assertIsNone(lines[-1]["exit_code"])

    def test_stale_lock_cleared_on_startup(self):
        d = self._run_dir([{"type": "stage", "stage": "source", "status": "ok", "t": "2026-12-18T12:00:00+00:00",
                            "offset_ms": 0},
                           {"type": "stage", "stage": "scan", "status": "running", "t": "2026-12-18T12:00:01+00:00",
                            "offset_ms": 900}])
        recorded = (d / "console-events.jsonl").read_bytes()
        p = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL)
        p.wait(timeout=30)
        audit.write_lock(self.RID, p.pid, False)
        client = TestClient(create_app())                      # startup clears the lock of a gone process
        self.assertFalse(audit.lock_path().exists())
        self.assertIsNone(audit.active_run())
        marker = json.loads((d / "console-interrupted.json").read_text(encoding="utf-8"))
        self.assertIn("scan", marker["unfinished"])
        self.assertNotIn("source", marker["unfinished"])
        self.assertEqual((d / "console-events.jsonl").read_bytes(), recorded)   # recorded file unchanged
        ev = client.get(f"/api/runs/{self.RID}/replay").json()["events"]
        self.assertEqual([ev[-2]["type"], ev[-1]["type"]], ["interrupted", "done"])
        self.assertIsNone(ev[-1]["exit_code"])
        self.assertTrue(ev[-1]["interrupted"])
        row = next(r for r in client.get("/api/runs").json() if r["run_id"] == self.RID)
        self.assertTrue(row["interrupted"])
        stream = client.get(f"/api/audit/{self.RID}/events").text
        self.assertIn('"type": "interrupted"', stream)
        self.assertIn('"interrupted": true', stream)
        # no live process: nothing to cancel
        self.assertEqual(client.post(f"/api/audit/{self.RID}/cancel").status_code, 404)

    def test_finished_run_with_stale_lock_is_not_marked(self):
        d = self._run_dir([{"type": "stage", "stage": "source", "status": "ok", "offset_ms": 0},
                           {"type": "done", "run_id": self.RID, "exit_code": 0, "offset_ms": 5}])
        p = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL)
        p.wait(timeout=30)
        audit.write_lock(self.RID, p.pid, False)
        TestClient(create_app())
        self.assertFalse(audit.lock_path().exists())
        self.assertFalse((d / "console-interrupted.json").exists())

    def test_child_releases_its_lock(self):
        from app.api import run_child
        audit.write_lock(self.RID, os.getpid(), False)
        run_child._release_lock(self.art, "console-other-run")
        self.assertTrue(audit.lock_path().exists())            # another run's lock is kept
        run_child._release_lock(self.art, self.RID)
        self.assertFalse(audit.lock_path().exists())

    def test_reused_pid_is_not_alive(self):
        self.assertTrue(audit.pid_alive(os.getpid()))
        import psutil
        ct = psutil.Process(os.getpid()).create_time()
        self.assertTrue(audit.pid_alive(os.getpid(), ct))
        self.assertFalse(audit.pid_alive(os.getpid(), ct - 3600))   # same pid, other process start time


if __name__ == "__main__":
    unittest.main()
