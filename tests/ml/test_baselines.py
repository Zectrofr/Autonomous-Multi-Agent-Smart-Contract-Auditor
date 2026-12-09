import json
from pathlib import Path
import tempfile
import unittest

from auditor.finding_records import POLICY, canonical, digest, identity
from schemas.proposal_validation import validate_proposal
from triage.baselines import load_package, rank_pool, run

BUDGET = {"attempts": 1, "tokens": 2000, "wall_time_ms": 60000}


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def fixture(self, severities=("Low", "High", "High", None), duplicate=False):
        p = self.root / "input"
        p.mkdir()
        raw_source = b"contract X {}"
        source = {"files": [{"path": "corpus/x.sol", "sha256": digest(raw_source), "size": len(raw_source)}]}
        sid = identity("source", source)
        build = {"source_id": sid, "compiler": "fixture"}
        bid = identity("build", build)
        detectors = [{"id": str(i), "check": "rule", "impact": severity, "description": str(i)} for i, severity in enumerate(severities)]
        if duplicate:
            detectors.append(dict(detectors[0]))
        raw = canonical({"success": True, "results": {"detectors": detectors}})
        name = f"evidence/{digest(raw)}.json"
        findings, obs = {}, []
        for i, d in enumerate(detectors):
            value = {"source_id": sid, "build_id": bid, "scanner": "slither", "scanner_version": "0.11.6",
                     "observation": {k: v for k, v in d.items() if k != "id"}}
            fid = identity("finding", value)
            ref = f"{name}#/results/detectors/{i}"
            scanner = {"name": "slither", "version": "0.11.6", "rule_id": "rule", "raw_record_ref": ref}
            if fid not in findings:
                findings[fid] = {"schema_version": "0.1.0-proposal", "finding_id": fid, "source_id": sid,
                                 "build_id": bid, "category": "slither:rule", "location": {"path": "corpus/x.sol",
                                 "function": None, "start_line": None, "end_line": None}, "scanner": []}
            findings[fid]["scanner"].append(scanner)
            obs.append({"csv_record": i+1, "finding_id": fid, "identity_input": value,
                        "raw_slither_id": d["id"], "raw_record_ref": ref})
        files = {name: raw, f"sources/{digest(raw_source)}.sol": raw_source,
                 "sources.json": canonical({sid: source}), "builds.json": canonical({bid: build}),
                 "findings.jsonl": b"".join(canonical(f)+b"\n" for f in findings.values()),
                 "observations.jsonl": b"".join(canonical(o)+b"\n" for o in obs)}
        for n, data in files.items():
            (p/n).parent.mkdir(exist_ok=True, parents=True)
            (p/n).write_bytes(data)
        manifest = {"format_version": 1, "identity_policy": POLICY, "hash_algorithm": "SHA-256",
                    "finding_schema_version": "0.1.0-proposal", "source_count": 1, "build_count": 1,
                    "observation_count": len(obs), "unique_finding_count": len(findings),
                    "files_sha256": {n: digest(data) for n, data in files.items()}}
        (p/"manifest.json").write_bytes(canonical(manifest))
        return p

    def test_full_order_selection_schema_and_duplicates(self):
        pool, _, _ = load_package(self.fixture(duplicate=True))
        for policy in ("scanner-severity", "seeded-random"):
            ranked, decisions = rank_pool(pool, policy, 2, 42, BUDGET)
            self.assertEqual({r["finding_id"] for r in ranked}, set(pool))
            self.assertEqual(len(ranked), len(pool))
            self.assertEqual([r["rank"] for r in ranked], list(range(1,len(pool)+1)))
            self.assertEqual(sum(d["selected"] for d in decisions), 2)
            self.assertEqual(sum(len(d["observations"]) for d in decisions), 5)
            for r in ranked: validate_proposal("RankedCandidate", r)

    def test_severity_ties_and_missing_last(self):
        pool, _, _ = load_package(self.fixture())
        ranked, decisions = rank_pool(pool, "scanner-severity", 1, 0, BUDGET)
        self.assertEqual([r["score"] for r in ranked], [4,4,2,-1])
        self.assertLess(ranked[0]["finding_id"], ranked[1]["finding_id"])
        self.assertEqual(decisions[-1]["missing_severity_observations"], 1)
        self.assertTrue(decisions[-1]["severity_fallback"])

    def test_random_independent_of_input_order(self):
        p = self.fixture()
        pool, _, _ = load_package(p)
        first = rank_pool(pool, "seeded-random", 2, 42, BUDGET)
        raw = b"\n".join(reversed((p/"findings.jsonl").read_bytes().splitlines()))+b"\n"
        (p/"findings.jsonl").write_bytes(raw)
        m = json.loads((p/"manifest.json").read_bytes())
        m["files_sha256"]["findings.jsonl"] = digest(raw)
        (p/"manifest.json").write_bytes(canonical(m))
        other, _, _ = load_package(p)
        self.assertEqual(first, rank_pool(other, "seeded-random", 2, 42, BUDGET))

    def test_k_zero_small_and_oversized(self):
        pool, _, _ = load_package(self.fixture())
        for k in (0,1,100):
            ranked, decisions = rank_pool(pool,"scanner-severity",k,42,BUDGET)
            self.assertEqual(len(ranked),4)
            self.assertEqual(sum(d["selected"] for d in decisions),min(k,4))

    def test_empty_package(self):
        path, report = run(self.root,self.fixture(()),"empty","seeded-random",10,42,BUDGET)
        self.assertEqual(report["selected_count"],0)
        self.assertEqual((path/"ranked_candidates.jsonl").read_bytes(),b"")

    def test_invalid_budgets_k_and_seed(self):
        for key in BUDGET:
            for v in (0,-1,True,1.5,float('inf'),float('nan')):
                with self.subTest(key=key,v=v), self.assertRaisesRegex(ValueError,"positive integers"):
                    rank_pool({},"scanner-severity",10,42,dict(BUDGET,**{key:v}))
        for k in (-1,True,1.2):
            with self.assertRaisesRegex(ValueError,"K must"):
                rank_pool({},"scanner-severity",k,42,BUDGET)
        with self.assertRaisesRegex(ValueError,"seed"):
            rank_pool({},"seeded-random",1,None,BUDGET)

    def test_modified_hash_fails(self):
        p = self.fixture()
        (p/"findings.jsonl").write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            load_package(p)

    def test_missing_raw_evidence_fails(self):
        p = self.fixture()
        next((p/"evidence").iterdir()).unlink()
        with self.assertRaisesRegex(ValueError,"evidence"):
            load_package(p)

    def test_missing_observation_rejected_even_after_rehash(self):
        p = self.fixture()
        (p/"observations.jsonl").write_bytes(b"")
        m = json.loads((p/"manifest.json").read_bytes())
        m["files_sha256"]["observations.jsonl"] = digest(b"")
        (p/"manifest.json").write_bytes(canonical(m))
        with self.assertRaisesRegex(ValueError,"Missing observation"):
            load_package(p)

    def test_unknown_severity_and_optimization(self):
        pool, _, _ = load_package(self.fixture(("weird", "Optimization", "Informational")))
        ranked, decisions = rank_pool(pool,"scanner-severity",10,42,BUDGET)
        self.assertEqual([r["score"] for r in ranked],[1,0,-1])
        self.assertEqual(decisions[-1]["unrecognized_severity_observations"],1)

    def test_export_hashes_binding_and_no_overwrite(self):
        p = self.fixture()
        path, m = run(self.root,p,"run","scanner-severity",2,42,BUDGET)
        self.assertEqual(m["pool_count"],m["selected_count"]+m["excluded_count"])
        self.assertEqual(m["input_package_manifest_sha256"],digest((p/"manifest.json").read_bytes()))
        for n,sha in m["files_sha256"].items(): self.assertEqual(digest((path/n).read_bytes()),sha)
        self.assertEqual(m["execution_resources_consumed"],dict.fromkeys(BUDGET,0))
        with self.assertRaisesRegex(ValueError,"fresh"):
            run(self.root,p,"run","scanner-severity",2,42,BUDGET)


if __name__ == "__main__":
    unittest.main()
