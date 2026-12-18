"""Verifier labels (evidence.labels) and the batch runner (pipeline.batch), on synthetic exports.

No Docker, no LLM: manifests are synthetic and the evidence validator is a stub, except one check that uses
the real validator on a real CONFIRMED attempt when such an artifact exists locally (skipped otherwise).

Run: python -m unittest discover -s tests/blockchain -p "test_verifier_labels*.py" -v
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.targets import Target, load_targets, source_id  # noqa: E402
from evidence import labels as L  # noqa: E402
from evidence.canonical import sha256_file, write_canonical  # noqa: E402
from pipeline import batch as B  # noqa: E402
from schemas.proposal_validation import validate_proposal  # noqa: E402

SRC_SHA = "ab" * 32
ENV = "env:sha256:" + "cd" * 32
ACTOR = "ef" * 32
REASON = {"CONFIRMED": "PROPERTY_VIOLATION_REPLAYED", "VERIFIED_NEGATIVE_SCOPE": "SCOPED_NEGATIVE_REVIEWED",
          "UNCONFIRMED": "NO_VIOLATION_ESTABLISHED"}
ACCEPTED = {"status": "AUTO_VALIDATED", "reviewer": "automated-validation-v1"}
PERSON = {"status": "REVIEWED", "reviewer": "a-person"}
UNREVIEWED = {"status": "UNREVIEWED", "reviewer": None}


class Exports:
    """Writes runs in the evidence.export layout under <tmp>/artifacts/<run>/."""

    def __init__(self, tmp: Path):
        self.root = tmp / "artifacts"
        self.root.mkdir(parents=True, exist_ok=True)

    def run(self, run_id, attempts, *, run_dir=None):
        """attempts: list of dicts with finding_id, attempt_id, verdict (or status), review, family, tamper."""
        run_dir = run_dir or (self.root / run_id)
        rows, side, findings = [], [], []
        for a in attempts:
            fid, aid = a["finding_id"], a["attempt_id"]
            verdict = a.get("verdict")
            status = a.get("status", "COMPLETED" if verdict else "UNSUPPORTED")
            reason = REASON.get(verdict) if verdict else {"UNSUPPORTED": "UNSUPPORTED_TARGET",
                                                          "TIMEOUT": "TIME_BUDGET_EXCEEDED",
                                                          "INFRA_ERROR": "ENVIRONMENT_FAILURE"}[status]
            findings.append({"finding_id": fid, "source_id": a.get("source_id", "sha256:" + SRC_SHA),
                             "build_id": "build:sha256:" + "11" * 32})
            ref = None
            if status == "COMPLETED":
                adir = run_dir / "verification" / aid
                rec_rel = "inputs/trusted/verification/cases/c/recipe.faulty.json"
                recipe = {"schema": "amasca.recipe/v2", "case_id": "c.faulty", "family_id": a.get("family", "fam:t:c"),
                          "review": a.get("review", ACCEPTED)}
                write_canonical(adir / rec_rel, recipe)
                rsha = sha256_file(adir / rec_rel)
                if a.get("tamper_recipe"):
                    (adir / rec_rel).write_text("{}", encoding="utf-8")
                manifest = {"attempt_id": aid, "finding_id": fid, "property_id": "ACCESS-INTEGRITY-02",
                            "environment_id": ENV, "created_at": "2026-12-10T03:31:31+00:00",
                            "decision": {"verdict": verdict, "scope": {"actor_model_sha256": ACTOR}},
                            "trusted_set": {"entries": [
                                {"role": "recipe", "path": "verification/cases/c/recipe.faulty.json",
                                 "artifact": rec_rel, "sha256": rsha},
                                {"role": "fixture_source", "path": "verification/cases/c/faulty.sol",
                                 "artifact": "inputs/x.sol", "sha256": SRC_SHA}]}}
                msha = write_canonical(adir / "manifest.json", manifest)
                ref = {"path": (adir / "manifest.json").as_posix(),
                       "sha256": ("00" * 32) if a.get("bad_ref_sha") else msha, "hash_algorithm": "sha256",
                       "valid": True, "errors": []}
            rows.append({"schema_version": "0.1.0-proposal", "attempt_id": aid, "finding_id": fid,
                         "execution_status": status, "verdict": verdict, "reason_code": reason,
                         "oracle_id": "ACCESS-INTEGRITY-02@sha256:" + "22" * 32 if ref else None,
                         "environment_id": ENV if ref else None, "evidence_manifest_ref": ref,
                         "resources": {"attempts": 1 if ref else 0, "tokens": 0, "wall_time_ms": 0}})
            side.append({"attempt_id": aid, "finding_id": fid})
        ex = run_dir / "export"
        ex.mkdir(parents=True, exist_ok=True)
        (ex / "attempts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        (ex / "index.json").write_text(json.dumps({"run_id": run_dir.name, "count": len(rows), "attempts": side}),
                                       encoding="utf-8")
        (run_dir / "scan").mkdir(parents=True, exist_ok=True)
        (run_dir / "scan" / "findings.shared.jsonl").write_text(
            "".join(json.dumps(f) + "\n" for f in findings), encoding="utf-8")
        return ex


def stub_validator(bad=()):
    return lambda attempt_dir: (["sha256 mismatch x"] if Path(attempt_dir).name in bad else [])


class LabelRuleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.ex = Exports(self.tmp)
        self.labels_root = self.tmp / "labels"

    def tearDown(self):
        self._tmp.cleanup()

    def build(self, dirs, bad=(), split_index=None, **kw):
        return L.build_snapshot(dirs, artifacts_root=self.ex.root, labels_root=self.labels_root,
                                validator=stub_validator(bad), split_index=split_index or {}, **kw)

    def labels(self, man):
        return {r["finding_id"]: r for r in map(json.loads, Path(man["path"], "labels.jsonl").read_text(
            encoding="utf-8").splitlines())}

    def test_rule_table(self):
        d = self.ex.run("r1", [
            {"finding_id": "f-pos", "attempt_id": "a1", "verdict": "CONFIRMED"},
            {"finding_id": "f-person", "attempt_id": "a2", "verdict": "CONFIRMED", "review": PERSON},
            {"finding_id": "f-unrev", "attempt_id": "a3", "verdict": "CONFIRMED", "review": UNREVIEWED},
            {"finding_id": "f-invalid", "attempt_id": "a4", "verdict": "CONFIRMED"},
            {"finding_id": "f-refsha", "attempt_id": "a5", "verdict": "CONFIRMED", "bad_ref_sha": True},
            {"finding_id": "f-tamper", "attempt_id": "a6", "verdict": "CONFIRMED", "tamper_recipe": True},
            {"finding_id": "f-neg", "attempt_id": "a7", "verdict": "VERIFIED_NEGATIVE_SCOPE"},
            {"finding_id": "f-unc", "attempt_id": "a8", "verdict": "UNCONFIRMED"},
            {"finding_id": "f-timeout", "attempt_id": "a9", "status": "TIMEOUT"},
            {"finding_id": "f-infra", "attempt_id": "a10", "status": "INFRA_ERROR"},
            {"finding_id": "f-unsup", "attempt_id": "a11"},
            {"finding_id": "f-selfauto", "attempt_id": "a12", "verdict": "CONFIRMED",
             "review": {"status": "REVIEWED", "reviewer": "automated-validation-v1"}},
        ])
        man = self.build([d], bad=("a4",))
        got = {k: (v["label_value"], v["review_status"]) for k, v in self.labels(man).items()}
        self.assertEqual(got, {
            "f-pos": ("POSITIVE", "APPROVED"), "f-person": ("POSITIVE", "APPROVED"),
            "f-unrev": ("UNLABELED", "PENDING"), "f-invalid": ("UNLABELED", "PENDING"),
            "f-refsha": ("UNLABELED", "PENDING"), "f-tamper": ("UNLABELED", "PENDING"),
            "f-neg": ("NEGATIVE_SCOPE", "APPROVED"), "f-unc": ("UNLABELED", "PENDING"),
            "f-timeout": ("UNLABELED", "PENDING"), "f-infra": ("UNLABELED", "PENDING"),
            "f-unsup": ("UNLABELED", "PENDING"), "f-selfauto": ("UNLABELED", "PENDING")})
        self.assertEqual(man["counts"]["by_label_value"], {"POSITIVE": 2, "NEGATIVE_SCOPE": 1, "UNLABELED": 9})
        self.assertEqual(man["counts"]["conflicts"]["total"], 0)

    def test_records_schema_valid_and_shape(self):
        d = self.ex.run("r1", [{"finding_id": "f1", "attempt_id": "a1", "verdict": "CONFIRMED"},
                               {"finding_id": "f2", "attempt_id": "a2"}])
        man = self.build([d])
        for r in self.labels(man).values():
            validate_proposal("ReviewedLabel", r)
            self.assertEqual(set(r), {"schema_version", "label_id", "finding_id", "attempt_ids", "label_value",
                                      "label_source", "scope", "review_status"})
        pos = self.labels(man)["f1"]
        self.assertEqual(pos["attempt_ids"], ["r1/a1"])
        self.assertEqual(pos["label_source"]["reviewer_id"], "verifier")
        self.assertEqual(pos["label_source"]["kind"], "EXECUTION_REVIEW")
        self.assertEqual(pos["scope"]["source_id"], "sha256:" + SRC_SHA)
        self.assertEqual(pos["scope"]["attacker_model_ref"], "sha256:" + ACTOR)
        self.assertTrue(pos["label_source"]["evidence_refs"][0].endswith("#sha256=" + sha256_file(
            self.ex.root / "r1" / "verification" / "a1" / "manifest.json")))
        unl = self.labels(man)["f2"]
        self.assertIsNone(unl["label_source"]["reviewer_id"])

    def test_conflicts_excluded_and_counted(self):
        a = self.ex.run("ra", [{"finding_id": "f-x", "attempt_id": "t1", "verdict": "CONFIRMED"},
                               {"finding_id": "f-ok", "attempt_id": "t2", "verdict": "CONFIRMED"}])
        b = self.ex.run("rb", [{"finding_id": "f-x", "attempt_id": "t1", "verdict": "VERIFIED_NEGATIVE_SCOPE"},
                               {"finding_id": "f-ok", "attempt_id": "t2", "verdict": "UNCONFIRMED"}])
        man = self.build([a, b])
        lab = self.labels(man)
        self.assertNotIn("f-x", lab)
        self.assertEqual(man["counts"]["conflicts"], {"total": 1, "by_kind": {"label": 1}})
        # UNCONFIRMED elsewhere is not negative evidence: f-ok stays POSITIVE, supported by ra only.
        self.assertEqual(lab["f-ok"]["label_value"], "POSITIVE")
        self.assertEqual(lab["f-ok"]["attempt_ids"], ["ra/t2"])
        conf = json.loads(Path(man["path"], "conflicts.json").read_text(encoding="utf-8"))
        self.assertEqual(conf[0]["finding_id"], "f-x")

    def test_source_mismatch_is_a_conflict(self):
        a = self.ex.run("ra", [{"finding_id": "f", "attempt_id": "t1"}])
        b = self.ex.run("rb", [{"finding_id": "f", "attempt_id": "t1", "source_id": "sha256:" + "99" * 32}])
        man = self.build([a, b])
        self.assertEqual(man["counts"]["conflicts"]["by_kind"], {"source": 1})
        self.assertEqual(man["counts"]["records"], 0)

    def test_snapshots_never_overwritten_and_inherit(self):
        a = self.ex.run("ra", [{"finding_id": "f1", "attempt_id": "t1", "verdict": "CONFIRMED"}])
        m1 = self.build([a])
        v1 = Path(m1["path"])
        before = {p.name: sha256_file(p) for p in v1.iterdir()}
        b = self.ex.run("rb", [{"finding_id": "f2", "attempt_id": "t1", "verdict": "CONFIRMED"}])
        m2 = self.build([b])
        self.assertEqual((m1["version"], m2["version"]), (1, 2))
        self.assertEqual(m2["parent_version"], 1)
        self.assertEqual(m2["parent_manifest_sha256"], before["manifest.json"])
        self.assertEqual({p.name: sha256_file(p) for p in v1.iterdir()}, before)
        self.assertEqual(sorted(s["run_id"] for s in m2["sources"]), ["ra", "rb"])
        self.assertEqual(set(self.labels(m2)), {"f1", "f2"})
        m3 = self.build([b], inherit=False)
        self.assertEqual(m3["version"], 3)
        self.assertEqual(set(self.labels(m3)), {"f2"})
        for s in m2["sources"]:
            self.assertEqual(len(s["attempts_sha256"]), 64)

    def test_existing_version_dir_is_never_reused(self):
        (self.labels_root / "v1").mkdir(parents=True)
        (self.labels_root / "v1" / "manifest.json").write_text(json.dumps({"sources": []}), encoding="utf-8")
        a = self.ex.run("ra", [{"finding_id": "f1", "attempt_id": "t1"}])
        man = self.build([a])
        self.assertEqual(man["version"], 2)
        self.assertEqual(json.loads((self.labels_root / "v1" / "manifest.json").read_text()), {"sources": []})

    def test_label_ids_deterministic(self):
        a = self.ex.run("ra", [{"finding_id": "f1", "attempt_id": "t1", "verdict": "CONFIRMED"},
                               {"finding_id": "f2", "attempt_id": "t2"}])
        m1 = self.build([a])
        m2 = L.build_snapshot([a], artifacts_root=self.ex.root, labels_root=self.tmp / "other",
                              validator=stub_validator(), split_index={})
        self.assertEqual(m1["labels_sha256"], m2["labels_sha256"])

    def test_family_and_split(self):
        a = self.ex.run("ra", [{"finding_id": "f1", "attempt_id": "t1", "verdict": "CONFIRMED", "family": "fam:t:x"},
                               {"finding_id": "f2", "attempt_id": "t2", "source_id": "sha256:" + "77" * 32}])
        man = self.build([a], split_index={SRC_SHA: "test"})
        self.assertEqual(man["counts"]["by_family"], {"fam:t:x": {"POSITIVE": 1}, "unassigned": {"UNLABELED": 1}})
        self.assertEqual(man["counts"]["by_split"], {"test": {"POSITIVE": 1}, "unassigned": {"UNLABELED": 1}})

    def test_identical_duplicate_rows_counted_once(self):
        a = self.ex.run("ra", [{"finding_id": "f1", "attempt_id": "t1"}])
        line = (a / "attempts.jsonl").read_text(encoding="utf-8")
        (a / "attempts.jsonl").write_text(line * 3, encoding="utf-8")
        man = self.build([a])
        self.assertEqual(man["sources"][0]["duplicate_rows_dropped"], 2)
        self.assertEqual(man["counts"]["attempts"], 1)

    def test_real_confirmed_attempt_with_real_validator(self):
        run_dir = ROOT / "artifacts" / "batch-20261217c" / "sb-multiowned.faulty"
        if not (run_dir / "export" / "attempts.jsonl").is_file():
            self.skipTest("no local batch-20261217c sb-multiowned.faulty export (made under the current lock)")
        rows = [json.loads(x) for x in (run_dir / "export" / "attempts.jsonl").read_text().splitlines()]
        conf = [r for r in rows if r["verdict"] == "CONFIRMED"]
        d = L.evaluate_attempt(conf[0], run_dir, "batch-20261217c/sb-multiowned.faulty", L._run_findings(run_dir),
                               L._default_validator)
        self.assertEqual(d["candidate"], "POSITIVE", d["reason"])
        self.assertEqual(d["family_id"], "fam:smartbugs:multiowned")


def fake_target(tmp: Path, case: str, kind: str, side: str, reviewed: bool = True) -> Target:
    src = tmp / "src" / f"{case}.{side}.sol"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text(f"// {case} {side}\n", encoding="utf-8")
    cid = f"{case}.{side}"
    return Target(case_id=cid, recipe_path=tmp / f"{cid}.json", property_id="ACCESS-INTEGRITY-02",
                  category="access-control", source_path=src, source_id=source_id(src), contract="C",
                  variant=side, seed_finding_id=f"case:access-control:{case}:{side}", kind=kind,
                  reviewed=reviewed, family_id="fam:t:" + case,
                  review_status="AUTO_VALIDATED" if reviewed else "UNREVIEWED")


class BatchTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "artifacts"
        self.targets = [fake_target(self.tmp, "c1", "case", "faulty"), fake_target(self.tmp, "c1", "case", "patched"),
                        fake_target(self.tmp, "c1~v1", "variant", "faulty"),
                        fake_target(self.tmp, "fx", "fixture", "faulty")]
        self.calls = []
        self.crash = set()

    def tearDown(self):
        self._tmp.cleanup()

    def mock_run(self, contract, *, run_id, artifacts_root, targets, **kw):
        """Stands in for pipeline.run.run: writes an export (CONFIRMED on faulty, UNCONFIRMED on patched)."""
        self.calls.append(run_id)
        assert targets is self.targets
        run_dir = Path(artifacts_root) / run_id
        if run_id in self.crash:
            (run_dir / "scan").mkdir(parents=True, exist_ok=True)     # a partial run directory
            raise RuntimeError("simulated crash")
        verdict = "CONFIRMED" if run_id.endswith("faulty") else "UNCONFIRMED"
        Exports(self.tmp).run(run_id, [{"finding_id": f"seed:{run_id}", "attempt_id": "job-1.t1",
                                         "verdict": verdict}], run_dir=run_dir)
        return {"stages": [{"stage": "export", "status": "ok"}]}

    def batch(self, **kw):
        lr = self.tmp / "labels"
        return B.run_batch("b1", settings={"model": "mock"}, run_fn=self.mock_run, targets=self.targets,
                           artifacts_root=self.root, labels_root=lr, log=lambda *_: None,
                           label_kwargs={"validator": stub_validator(), "split_index": {}}, **kw)

    def test_dry_run_enumerates_and_writes_nothing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = B.main(["--run-id", "b-dry", "--dry-run", "--artifacts-root", str(self.root)], targets=self.targets)
        self.assertEqual(rc, 0)
        text = out.getvalue()
        summary = json.loads(text[text.index("{"):])
        self.assertEqual(summary["total"], 4)
        self.assertEqual(summary["by_kind_side"], {"case/faulty": 1, "case/patched": 1, "fixture/faulty": 1,
                                                   "variant/faulty": 1})
        self.assertEqual(summary["would_run"], 4)
        self.assertFalse((self.root / "b-dry").exists())
        self.assertEqual(self.calls, [])

    def dry(self, *extra, targets=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            B.main(["--run-id", "b-dry", "--dry-run", "--artifacts-root", str(self.root), *extra], targets=targets)
        text = out.getvalue()
        return json.loads(text[text.index("{\n"):]), text

    def test_dry_run_real_targets(self):
        real = load_targets(include_variants=True)
        acc, _ = self.dry()
        self.assertTrue(acc["accepted_only"])
        self.assertEqual(acc["selected"]["total"], sum(1 for t in real if t.reviewed))
        self.assertEqual(acc["skipped_unaccepted"]["total"], sum(1 for t in real if not t.reviewed))
        self.assertEqual(acc["selected"]["accepted_recipe"], acc["selected"]["total"])
        summary, _ = self.dry("--all-targets")
        self.assertEqual(summary["skipped_unaccepted"]["total"], 0)
        self.assertEqual(summary["total"], len(real))
        sides = summary["by_kind_side"]
        for kind in ("case", "variant"):
            self.assertEqual(sides.get(f"{kind}/faulty"), sides.get(f"{kind}/patched"))
        # 2 variants per base case; the P6.3 challenge cases (separate stratum) have no variants
        from pipeline.challenge import challenge_cells
        n_challenge = 2 * len(challenge_cells())
        self.assertEqual(summary["by_kind"]["variant"], 2 * (summary["by_kind"]["case"] - n_challenge))

    def test_resume_skips_exported_and_records_crash(self):
        self.crash = {"c1.patched"}
        s1 = self.batch()
        st = {e["target"]: e["status"] for e in s1["entries"]}
        self.assertEqual(st["c1.patched"], "crashed")
        self.assertEqual(sum(1 for v in st.values() if v == "exported"), 3)
        crashed = next(e for e in s1["entries"] if e["status"] == "crashed")
        self.assertIn("simulated crash", crashed["error"])
        self.assertIn("not a negative", crashed["note"])
        self.assertEqual(s1["labels"]["version"], 1)
        self.assertEqual(s1["labels"]["counts"]["by_label_value"], {"POSITIVE": 3, "NEGATIVE_SCOPE": 0, "UNLABELED": 0})
        self.assertEqual(s1["labels"]["targets_without_export"], 1)

        self.calls.clear()
        self.crash = set()
        s2 = self.batch()
        self.assertEqual(self.calls, ["c1.patched"])           # only the target without an export
        self.assertTrue((self.root / "b1" / "c1.patched.incomplete-1").is_dir())   # partial run kept, moved aside
        self.assertEqual(s2["status_counts"], {"exported": 4})
        self.assertEqual(s2["labels"]["version"], 2)
        self.assertEqual(s2["labels"]["counts"]["by_label_value"], {"POSITIVE": 3, "NEGATIVE_SCOPE": 0, "UNLABELED": 1})
        saved = json.loads((self.root / "b1" / "batch-summary.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["status_counts"], {"exported": 4})

    def test_accepted_only_filter(self):
        self.targets += [fake_target(self.tmp, "u1", "case", "faulty", reviewed=False),
                         fake_target(self.tmp, "u1", "case", "patched", reviewed=False),
                         fake_target(self.tmp, "u1~v1", "variant", "patched", reviewed=False)]
        s = self.batch()                                    # default: accepted only
        self.assertEqual(sorted(self.calls), ["c1--v1.faulty", "c1.faulty", "c1.patched", "fx.faulty"])
        import re
        for name in self.calls:   # each target name is also a run id the verifier accepts
            self.assertRegex(name, r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
        self.assertTrue(s["accepted_only"])
        sk = s["skipped_unaccepted"]
        self.assertEqual(sk["total"], 3)
        self.assertEqual(sk["by_kind_side"], {"case/faulty": 1, "case/patched": 1, "variant/patched": 1})
        self.assertEqual(sorted(sk["targets"]), ["u1--v1.patched", "u1.faulty", "u1.patched"])
        self.assertNotIn("u1.faulty", {e["target"] for e in s["entries"]})
        saved = json.loads((self.root / "b1" / "batch-summary.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["skipped_unaccepted"]["total"], 3)
        self.calls.clear()
        s2 = B.run_batch("b2", settings={"model": "mock"}, run_fn=self.mock_run, targets=self.targets,
                         artifacts_root=self.root, build_labels=False, accepted_only=False, log=lambda *_: None)
        self.assertEqual(len(self.calls), 7)
        self.assertEqual(s2["skipped_unaccepted"]["total"], 0)
        acc, text = self.dry(targets=self.targets)
        self.assertEqual((acc["selected"]["total"], acc["skipped_unaccepted"]["total"]), (4, 3))
        self.assertEqual(text.count("\nskip  "), 3)
        allt, _ = self.dry("--all-targets", targets=self.targets)
        self.assertEqual((allt["selected"]["total"], allt["skipped_unaccepted"]["total"]), (7, 0))

    def test_limit_and_settings_guard(self):
        s = self.batch(limit=1, build_labels=False)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(s["status_counts"], {"exported": 1, "pending": 3})
        with self.assertRaises(ValueError):
            B.run_batch("b1", settings={"model": "other"}, run_fn=self.mock_run, targets=self.targets,
                        artifacts_root=self.root, build_labels=False, log=lambda *_: None)


if __name__ == "__main__":
    unittest.main()
