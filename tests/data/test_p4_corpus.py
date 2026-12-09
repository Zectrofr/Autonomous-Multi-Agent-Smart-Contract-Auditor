"""P4.1 corpus pipeline: normalisation / dedupe, near-duplicate families, split determinism, sampling.

Synthetic Solidity fixtures only; no network, no corpus download.
"""
import unittest
from collections import Counter

from data import p4_corpus as P

BASE = """pragma solidity ^0.8.0;
// owner-only vault
contract Vault {
    address public owner;
    mapping(address => uint256) public balances;
    constructor() { owner = msg.sender; }
    function deposit() external payable { balances[msg.sender] += msg.value; }
    function withdraw(uint256 amount) external {
        require(balances[msg.sender] >= amount, "low");
        balances[msg.sender] -= amount;
        payable(msg.sender).transfer(amount);
    }
    function sweep(address to) external { require(msg.sender == owner); payable(to).transfer(address(this).balance); }
}
"""
# same code, different comments and whitespace: same normalised hash, different raw hash
REFORMATTED = BASE.replace("// owner-only vault", "/* a different\n   comment */").replace("    ", "\t")
# near duplicate: one literal and one extra function changed
NEAR = BASE.replace('"low"', '"insufficient"').replace(
    "    function sweep", "    function ping() external pure returns (uint256) { return 1; }\n    function sweep")
OTHER = """pragma solidity 0.4.24;
contract Lottery {
    uint public pot; address[] players;
    function enter() public payable { require(msg.value == 1 ether); players.push(msg.sender); pot += msg.value; }
    function pick() public { uint i = uint(keccak256(block.timestamp)) % players.length; players[i].transfer(pot); pot = 0; }
}
"""


def describe_all(texts):
    return {name: P.describe(t) for name, t in texts.items()}


class Normalisation(unittest.TestCase):
    def test_comment_and_whitespace_variants_dedupe(self):
        a, b = P.describe(BASE), P.describe(REFORMATTED)
        self.assertNotEqual(a["raw_sha256"], b["raw_sha256"])
        self.assertEqual(a["normalised_sha256"], b["normalised_sha256"])
        self.assertEqual(a["minhash"], b["minhash"])

    def test_comment_markers_inside_strings_are_kept(self):
        t1 = 'contract C { string s = "http://x"; }'
        t2 = 'contract C { string s = "http://y"; }'
        self.assertIn('"http://x"', P.normalise(t1))
        self.assertNotEqual(P.describe(t1)["normalised_sha256"], P.describe(t2)["normalised_sha256"])

    def test_code_change_changes_hash(self):
        self.assertNotEqual(P.describe(BASE)["normalised_sha256"], P.describe(NEAR)["normalised_sha256"])

    def test_pragma_and_major(self):
        self.assertEqual(P.pragma_info(BASE), ("^0.8.0", "0.8"))
        self.assertEqual(P.pragma_info(OTHER), ("0.4.24", "0.4"))
        self.assertEqual(P.pragma_info("// pragma solidity 0.5.0;\ncontract A {}"), (None, None))
        d = P.describe("contract A {}", compiler_version="v0.6.12+commit.27d51765")
        self.assertEqual((d["solc_major"], d["solc_major_from"]), ("0.6", "compiler_version"))

    def test_size_bucket(self):
        self.assertEqual([P.size_bucket(n) for n in (1, 99, 100, 999, 2999, 3000)],
                         ["lt100", "lt100", "100-299", "300-999", "1000-2999", "ge3000"])


class Families(unittest.TestCase):
    def test_numpy_and_pure_python_minhash_agree(self):
        hs = P.shingle_hashes(P.tokens(P.normalise(BASE)))
        import builtins
        real_import = builtins.__import__

        def no_numpy(name, *a, **k):
            if name == "numpy":
                raise ImportError
            return real_import(name, *a, **k)
        builtins.__import__ = no_numpy
        try:
            pure = P.minhash(hs)
        finally:
            builtins.__import__ = real_import
        self.assertEqual(P.minhash(hs), pure)

    def test_near_duplicates_group_and_distinct_code_does_not(self):
        d = describe_all({"base": BASE, "near": NEAR, "other": OTHER})
        self.assertGreaterEqual(P.jaccard_estimate(d["base"]["minhash"], d["near"]["minhash"]), P.JACCARD)
        items = {v["normalised_sha256"]: v["minhash"] for v in d.values()}
        fam = P.group_families(items)
        self.assertEqual(fam[d["base"]["normalised_sha256"]], fam[d["near"]["normalised_sha256"]])
        self.assertNotEqual(fam[d["base"]["normalised_sha256"]], fam[d["other"]["normalised_sha256"]])

    def test_grouping_is_order_independent(self):
        d = describe_all({"base": BASE, "near": NEAR, "other": OTHER})
        items = {v["normalised_sha256"]: v["minhash"] for v in d.values()}
        rev = dict(reversed(list(items.items())))
        self.assertEqual(P.group_families(items), P.group_families(rev))


class Splits(unittest.TestCase):
    FAMS = {f"fam-{i:04d}": ["disl"] for i in range(2000)}

    def test_deterministic_and_seeded(self):
        a, b = P.assign_splits(self.FAMS, seed=7), P.assign_splits(dict(reversed(list(self.FAMS.items()))), seed=7)
        self.assertEqual(a, b)
        self.assertNotEqual(a, P.assign_splits(self.FAMS, seed=8))

    def test_proportions_near_70_15_15(self):
        c = Counter(P.assign_splits(self.FAMS).values())
        self.assertAlmostEqual(c["train"] / 2000, 0.70, delta=0.04)
        self.assertAlmostEqual(c["validation"] / 2000, 0.15, delta=0.03)
        self.assertAlmostEqual(c["test"] / 2000, 0.15, delta=0.03)

    def test_benchmark_families_are_test(self):
        fams = dict(self.FAMS)
        fams.update({"fam-curated": ["disl", "smartbugs-curated"], "fam-solidifi": ["solidifi"],
                     "fam-case": ["amasca-cases", "smartbugs-wild"]})
        s = P.assign_splits(fams)
        self.assertEqual({s["fam-curated"], s["fam-solidifi"], s["fam-case"]}, {"test"})

    def test_one_split_per_family(self):
        # split is a function of the family id: every source of a family lands in the same split
        recs = [{"family_id": f"fam-{i % 50:04d}"} for i in range(500)]
        s = P.assign_splits({r["family_id"]: ["disl"] for r in recs})
        per_fam = {}
        for r in recs:
            per_fam.setdefault(r["family_id"], set()).add(s[r["family_id"]])
        self.assertTrue(all(len(v) == 1 for v in per_fam.values()))


class Sampling(unittest.TestCase):
    def _records(self, n=3000, fams=400):
        out = []
        for i in range(n):
            out.append({"source_id": f"src-{i:06d}", "family_id": f"fam-{i % fams:04d}",
                        "solc_major": ("0.4", "0.5", "0.8")[i % 3], "size_bucket": ("lt100", "300-999")[i % 2],
                        "datasets": [("disl", "smartbugs-wild")[i % 2]], "split": ("train", "test")[i % 4 == 0]})
        return out

    def test_scan_set_family_cap_and_determinism(self):
        recs = self._records()
        a = P.scan_set(recs, target=900, cap=3)
        self.assertEqual(a, P.scan_set(list(reversed(recs)), target=900, cap=3))
        self.assertEqual(len(a), 900)
        self.assertLessEqual(max(Counter(r["family_id"] for r in a).values()), 3)

    def test_scan_set_takes_all_when_pool_is_small(self):
        a = P.scan_set(self._records(), target=10_000, cap=3)
        self.assertEqual(len(a), 400 * 3)

    def test_pilot_train_only_and_exact_size(self):
        p = P.pilot(self._records(), size=200)
        self.assertEqual(len(p), 200)
        self.assertTrue(all(r["split"] == "train" for r in p))

    def test_allocate_sums_to_total(self):
        alloc = P.allocate({"a": 7, "b": 3, "c": 1}, 5)
        self.assertEqual(sum(alloc.values()), 5)
        self.assertTrue(all(alloc[k] <= v for k, v in {"a": 7, "b": 3, "c": 1}.items()))


if __name__ == "__main__":
    unittest.main()


class CommittedSplitFiles(unittest.TestCase):
    """The committed split / scan-set files agree with each other and hold ids and hashes only."""

    def setUp(self):
        import json
        sp, ss = P.SPLITS_DIR / "p4-splits.json", P.SPLITS_DIR / "p4-scan-set.json"
        if not (sp.is_file() and ss.is_file()):
            self.skipTest("data/splits P4 files not present")
        self.splits = json.loads(sp.read_text(encoding="utf-8"))
        self.scan = json.loads(ss.read_text(encoding="utf-8"))

    def test_no_family_in_two_splits(self):
        seen = Counter(f for fams in self.splits["families"].values() for f in fams)
        self.assertEqual([f for f, n in seen.items() if n > 1], [])
        self.assertTrue(set(self.splits["forced_test_families"]) <= set(self.splits["families"]["test"]))

    def test_scan_set_consistent(self):
        split_of = {f: s for s, fams in self.splits["families"].items() for f in fams}
        rows = self.scan["rows"]
        self.assertEqual(self.scan["fields"], ["source_id", "normalised_sha256", "raw_sha256", "family_id", "split"])
        self.assertEqual(len(rows), self.scan["count"])
        self.assertGreaterEqual(len(rows), 100_000)
        self.assertEqual(len({r[0] for r in rows}), len(rows))
        self.assertLessEqual(max(Counter(r[3] for r in rows).values()), P.FAMILY_CAP)
        for sid, norm, raw, fam, split in rows:
            self.assertEqual(split_of[fam], split)
            self.assertEqual(sid, "src-" + norm[:16])
            self.assertRegex(norm + raw, r"^[0-9a-f]{128}$")
