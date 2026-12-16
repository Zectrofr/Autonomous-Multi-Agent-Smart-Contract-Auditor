"""P5.1 / P5.2: verifier labels from generated recipes become labelled corpus rows (synthetic data only).

A synthetic benchmark corpus (p43_synthetic.write_corpus) plus a synthetic corpus scan (results.jsonl + raw Slither
JSON), generated recipes with their generation block, decisions.jsonl and a label snapshot. Checks: POSITIVE in a
train family becomes a train row featurised by the benchmark code; validation goes to validation; test-split labels
never become rows and the leak check catches a forced one; UNLABELED never a row; the join is by finding id / sha256
(decoy finding, tampered recipe, wrong source); C2 withholds a row without a slice graph; the training-input report.
"""
import gzip
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import p43_synthetic as syn  # noqa: E402
from triage import ml_data, p5_corpus_rows as pcr, p5_retrain  # noqa: E402
from triage.p43_train import detector_meta  # noqa: E402
from verification.recipe import AUTO_VALIDATOR_V2  # noqa: E402

CFAMS = {"train": "cfam-train", "validation": "cfam-val", "test": "cfam-test"}


def vlab(fid, value, attempt, src_sha, status="APPROVED", lid=None):
    lab = syn.label(fid, value, status=status, lid=lid or f"l-{fid}")
    lab["attempt_ids"] = [attempt]
    lab["scope"]["source_id"] = "sha256:" + src_sha
    return lab


class Fixture:
    """Benchmark corpus + corpus scan + generated recipes + decisions + snapshot, under one temp root."""

    def __init__(self, root: Path):
        self.root = root
        self.c = syn.write_corpus(root / "bench")
        doc = json.loads(self.c["splits"].read_text(encoding="utf-8"))
        for split, fam in CFAMS.items():
            doc["families"][split].append(fam)
        self.c["splits"].write_text(json.dumps(doc), encoding="utf-8")
        self.scan = root / "corpus-scan"
        (self.scan / "raw").mkdir(parents=True)
        self.index = self.c["index"]     # one corpus index for benchmark and corpus sources, as in P4
        self.recipes = root / "recipes"
        self.recipes.mkdir()
        self.results, self.index_rows, self.decisions, self.labels = [], [], [], []
        self.n = 0

    def add(self, split, value="POSITIVE", *, status="APPROVED", recipe_split=None, decoy=False, tamper=False,
            wrong_source=False, no_graph=False, other_fid=False):
        """One scanned corpus contract with a generated recipe and its verifier label. Returns ids."""
        self.n += 1
        sid = f"src-c{self.n:015x}"
        src_sha = hashlib.sha256(f"source {self.n}".encode()).hexdigest()
        fam = CFAMS[split]
        dets = [syn._detector("reentrancy-eth", "High", True)]
        if no_graph:
            dets = [{"check": "reentrancy-eth", "impact": "High", "confidence": "Medium", "elements": []}]
        dets.append(syn._detector("reentrancy-no-eth", "Medium", False))
        raw_body = json.dumps({"results": {"detectors": dets}}).encode("utf-8")
        (self.scan / "raw" / f"{sid}.json.gz").write_bytes(gzip.compress(raw_body))
        tested = syn.finding(f"sha256:finding:v1:{self.n:064x}", sid, "reentrancy-eth", function="Bank.withdraw()",
                             start=10, end=13)
        tested["scanner"][0]["raw_record_ref"] = f"raw/{sid}.json.gz#/results/detectors/0"
        other = syn.finding(f"sha256:finding:v1:{self.n + 1000:064x}", sid, "reentrancy-no-eth",
                            function="Bank.withdraw()" if decoy else "Bank.deposit()", start=20, end=22)
        other["scanner"][0]["raw_record_ref"] = f"raw/{sid}.json.gz#/results/detectors/1"
        self.results.append({"source_id": sid, "family_id": fam, "split": split, "status": "scanned",
                             "compiler": "0.4.26", "build_sha256": src_sha, "findings": [tested, other],
                             "raw_slither_sha256": hashlib.sha256(raw_body).hexdigest()})
        self.index_rows.append({"source_id": sid, "line_count": 77})
        gen_id = f"gen-{self.n:016x}"
        gfid = f"gen:reentrancy:{gen_id}:original"
        recipe = {"schema": "amasca.recipe/v2", "finding_id": gfid if not other_fid else gfid + "-x",
                  "family_id": f"fam:generated:{gen_id}",
                  "review": {"status": "AUTO_VALIDATED", "reviewer": AUTO_VALIDATOR_V2},
                  "generation": {"kind": "generated", "template": "t", "generator_version": "g",
                                 "corpus": {"source_id": sid, "split": recipe_split or split, "family_id": fam,
                                            "finding_ids": sorted([tested["finding_id"], other["finding_id"]]),
                                            "category": "reentrancy"},
                                 "inferences": {"contract": "Bank", "flagged_function": "withdraw",
                                                "source_sha256": src_sha},
                                 "control": {"changed_lines": 3}}}
        rpath = self.recipes / f"{gen_id}.json"
        rpath.write_text(json.dumps(recipe, sort_keys=True), encoding="utf-8", newline="\n")
        rsha = hashlib.sha256(rpath.read_bytes()).hexdigest()
        if tamper:
            rpath.write_text(json.dumps(dict(recipe, note="edited"), sort_keys=True), encoding="utf-8", newline="\n")
        aref = f"run/{gen_id}/job-001.t1"
        self.decisions.append({"attempt_ref": aref, "finding_id": gfid, "manifest": None,
                               "recipe": {"path": str(rpath), "sha256": rsha, "generated": True,
                                          "split": recipe_split or split}})
        label_value = value if status == "APPROVED" else "UNLABELED"
        self.labels.append(vlab(gfid, label_value, aref, "0" * 64 if wrong_source else src_sha, status=status))
        return {"gfid": gfid, "tested": tested["finding_id"], "other": other["finding_id"], "sid": sid}

    def write(self):
        with open(self.scan / "results.jsonl", "w", encoding="utf-8") as fh:
            for r in self.results:
                fh.write(json.dumps(r, separators=(",", ":")) + "\n")
        with open(self.index, "a", encoding="utf-8") as fh:
            for r in self.index_rows:
                fh.write(json.dumps(r) + "\n")
        snap = syn.write_snapshot(self.root / "labels" / "v4", self.labels, version="v4")
        with open(snap / "decisions.jsonl", "w", encoding="utf-8") as fh:
            for d in self.decisions:
                fh.write(json.dumps(d, sort_keys=True) + "\n")
        self.snap = snap
        return snap

    def resolve(self):
        snap = p5_retrain.load_snapshot(self.snap)
        ver, _ = p5_retrain.verifier_labels(snap["records"])
        return p5_retrain.resolve_corpus(snap, ver, self.snap, self.c["labels_dir"], self.c["splits"], self.scan,
                                         self.index, [self.root])

    def run(self, run_id, dry_run=True):
        return p5_retrain.run(run_id, self.root / "models", self.c["labels_dir"], [self.c["scan_dir"]],
                              self.c["index"], self.c["splits"], self.snap, seeds=(0,), epochs=1, n_boot=5,
                              threads=1, settings=["unmatched_as_0"], log=lambda *_: None,
                              corpus_scan_dir=self.scan, recipe_roots=[self.root], dry_run=dry_run)


class Resolve(unittest.TestCase):
    def test_train_positive_becomes_a_train_row_and_validation_goes_to_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(Path(tmp))
            a = fx.add("train", "POSITIVE")
            b = fx.add("validation", "NEGATIVE_SCOPE")
            fx.write()
            res = fx.resolve()
            rows = {r["finding"]["finding_id"]: r for r in res["rows"]}
            self.assertEqual(set(rows), {a["tested"], b["tested"]})      # the tested finding, never the other one
            self.assertEqual((rows[a["tested"]]["split"], rows[a["tested"]]["label"]), ("train", 1))
            self.assertEqual((rows[b["tested"]]["split"], rows[b["tested"]]["label"]), ("validation", 0))
            self.assertEqual(res["mapping"], {a["gfid"]: a["tested"], b["gfid"]: b["tested"]})
            self.assertEqual(rows[a["tested"]]["source_findings"], 2)
            self.assertEqual(res["report"]["corpus_rows_by_split"],
                             {"train": {"POSITIVE": 1, "NEGATIVE_SCOPE": 0},
                              "validation": {"POSITIVE": 0, "NEGATIVE_SCOPE": 1}})

    def test_test_split_excluded_and_a_forced_one_is_caught_by_the_leak_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(Path(tmp))
            t = fx.add("test", "POSITIVE")
            claim = fx.add("test", "POSITIVE", recipe_split="train")       # recipe claims train, manifest says test
            fx.write()
            res = fx.resolve()
            self.assertEqual(res["rows"], [])
            self.assertEqual(res["not_joined"], {t["gfid"]: pcr.R_TEST, claim["gfid"]: pcr.R_SPLIT_MISMATCH})
            splits = ml_data.load_family_splits(json.loads(fx.c["splits"].read_text(encoding="utf-8")))
            with self.assertRaises(ValueError):
                ml_data.check_no_test_leak({"train": [{"finding_id": t["tested"], "family_id": CFAMS["test"],
                                                       "label": 1}], "validation": []}, splits)

    def test_unlabeled_and_pending_never_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(Path(tmp))
            fx.add("train", status="PENDING")
            fx.write()
            res = fx.resolve()
            self.assertEqual((res["rows"], res["report"]["generated_labels"]), ([], 0))

    def test_join_by_id_and_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(Path(tmp))
            decoy = fx.add("train", decoy=True)          # two findings on the tested function: not identified
            tamper = fx.add("train", tamper=True)        # recipe on disk differs from the recorded sha256
            wrong = fx.add("train", wrong_source=True)   # label source sha256 is not the recipe's source
            other = fx.add("train", other_fid=True)      # recipe finding_id differs from the label's
            fx.write()
            res = fx.resolve()
            self.assertEqual(res["rows"], [])
            self.assertEqual(res["not_joined"], {decoy["gfid"]: pcr.R_TESTED_MANY, tamper["gfid"]: pcr.R_RECIPE_MISSING,
                                                 wrong["gfid"]: pcr.R_SOURCE_SHA, other["gfid"]: pcr.R_FINDING_ID})

    def test_build_sha_mismatch_not_joined(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(Path(tmp))
            a = fx.add("train")
            fx.results[-1]["build_sha256"] = "f" * 64
            fx.write()
            self.assertEqual(fx.resolve()["not_joined"], {a["gfid"]: pcr.R_BUILD_SHA})


class Retrain(unittest.TestCase):
    def test_dry_run_rows_features_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(Path(tmp))
            a = fx.add("train", "POSITIVE")
            b = fx.add("validation", "POSITIVE")
            fx.add("test", "POSITIVE")
            fx.add("train", status="PENDING")
            fx.write()
            m = fx.run("dry", dry_run=True)
            root = fx.root / "models" / "dry"
            e = m["settings"]["unmatched_as_0"]
            self.assertFalse(e["trained"])
            merge = e["label_report"]["merge"]
            self.assertEqual((merge["joined_generated_corpus"], merge["training_rows_contributed"],
                              merge["validation_rows_contributed"]), (2, 1, 1))
            self.assertEqual(merge["not_joined_reasons"], {pcr.R_TEST: 1})
            ti = e["training_input"]["C1"]
            self.assertEqual((ti["train"]["verifier:POSITIVE"], ti["validation"]["verifier:POSITIVE"],
                              ti["test"]["verifier:POSITIVE"]), (1, 1, 0))
            # featurised by the benchmark code: detector metadata from the raw Slither JSON, scan compiler, index lines
            meta = {r["finding_id"]: r for r in ml_data.read_jsonl(root / "inputs" / "verifier-meta.jsonl")}
            det = syn._detector("reentrancy-eth", "High", True)
            self.assertEqual(meta[a["tested"]], json.loads(json.dumps(detector_meta(a["tested"], det, "0.4.26", 77))))
            self.assertIn(b["tested"], meta)
            self.assertIn("verifier_findings", m["input_sha256"])
            self.assertTrue((root / "training-input.json").is_file())

    def test_end_to_end_training_and_c2_withholding(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(Path(tmp))
            fx.add("train", "POSITIVE")
            nog = fx.add("train", "NEGATIVE_SCOPE", no_graph=True)
            fx.add("validation", "POSITIVE")
            fx.write()
            m = fx.run("cand", dry_run=False)
            e = m["settings"]["unmatched_as_0"]
            self.assertTrue(e["trained"])
            self.assertEqual(m["verifier_rows_c2_withheld"]["finding_ids"], [nog["tested"]])
            ti = e["training_input"]
            self.assertEqual((ti["C1"]["train"]["verifier:POSITIVE"], ti["C1"]["train"]["verifier:NEGATIVE"]), (1, 1))
            self.assertEqual((ti["C2"]["train"]["verifier:NEGATIVE"], ti["C2"]["train"]["verifier_skipped_no_graph"]),
                             (0, 1))
            report = (fx.root / "models" / "cand" / "report.md").read_text(encoding="utf-8")
            self.assertIn("verifier labels contributed 2 training rows", report)
            self.assertIn("C2: 1 rows withheld", report)

    def test_no_generated_labels_keeps_the_benchmark_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(Path(tmp))
            fx.write()
            m = fx.run("plain", dry_run=True)
            self.assertNotIn("verifier_findings", m["input_sha256"])
            self.assertFalse((fx.root / "models" / "plain" / "inputs" / "verifier-meta.jsonl").exists())
            self.assertEqual(m["verifier_corpus_rows"]["corpus_rows"], 0)


if __name__ == "__main__":
    unittest.main()
