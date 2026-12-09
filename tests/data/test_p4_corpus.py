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


class RepresentativeFamilies(unittest.TestCase):
    """A source joins only if similar to the family's representative, never through a chain of members."""

    @staticmethod
    def _mh(values):
        return tuple(values) + tuple(range(10**6, 10**6 + P.NUM_PERM - len(values)))

    def test_no_chaining_through_members(self):
        # a ~ b (0.875) and b ~ c (0.875), but a vs c is 0.75 < 0.8: a and c must not share a family
        base = list(range(P.NUM_PERM))
        a = tuple(base)
        b = tuple(base[:112] + [9_000_000 + i for i in range(16)])
        c = tuple(base[:96] + [8_000_000 + i for i in range(16)] + [9_000_000 + i for i in range(16)])
        self.assertGreaterEqual(P.jaccard_estimate(a, b), P.JACCARD)
        self.assertGreaterEqual(P.jaccard_estimate(b, c), P.JACCARD)
        self.assertLess(P.jaccard_estimate(a, c), P.JACCARD)
        items = {"0a": a, "0b": b, "0c": c}
        rep = P.group_families(items)
        self.assertEqual(rep["0a"], rep["0b"])
        self.assertNotEqual(rep["0a"], rep["0c"])
        chained = P.group_families_chained(items)
        self.assertEqual(len(set(chained.values())), 1)      # the P4.1 rule chains all three

    def test_family_id_is_the_first_member_by_sorted_id(self):
        d = describe_all({"base": BASE, "near": NEAR})
        items = {v["normalised_sha256"]: v["minhash"] for v in d.values()}
        fam = P.group_families(items)
        self.assertEqual(set(fam.values()), {"fam-" + min(items)[:16]})


class ImportStatus(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from data import p4_libs as L
        self.L = L
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for pkg, tag, files in (("contracts", "v4.9.6", ["token/ERC20/ERC20.sol", "security/ReentrancyGuard.sol"]),
                                ("contracts", "v5.0.2", ["token/ERC20/ERC20.sol", "utils/ReentrancyGuard.sol"]),
                                ("contracts", "v3.4.2", ["math/SafeMath.sol"])):
            for f in files:
                p = L.lib_dir(self.root, pkg, tag) / f
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("pragma solidity ^0.8.0;\n")
        L._files.cache_clear()

    def tearDown(self):
        self.L._files.cache_clear()
        self.tmp.cleanup()

    def status(self, text, pragma, siblings=()):
        return self.L.import_status(text, pragma, lambda rel: rel in siblings, self.root)

    def test_none_resolvable_unresolved(self):
        self.assertEqual(self.status("contract A {}", "^0.8.0"), "none")
        oz = 'import "@openzeppelin/contracts/token/ERC20/ERC20.sol";'
        self.assertEqual(self.status(oz, "^0.8.0"), "resolvable")
        self.assertEqual(self.status(oz, "^0.4.24"), "unresolved")          # no release for 0.4
        self.assertEqual(self.status('import "./Lib.sol";', "^0.8.0"), "unresolved")   # not in the corpus
        self.assertEqual(self.status('import "./Lib.sol";', "^0.8.0", {"./Lib.sol"}), "resolvable")
        self.assertEqual(self.status('import "hardhat/console.sol";', "^0.8.0"), "unresolved")
        self.assertEqual(self.status('// import "x.sol";\ncontract A {}', "^0.8.0"), "none")

    def test_era_and_fallback(self):
        self.assertEqual(self.L.choose_release("^0.8.0", ["@openzeppelin/contracts/security/ReentrancyGuard.sol"],
                                               self.root), "v4.9.6")
        self.assertEqual(self.L.choose_release("^0.8.20", ["@openzeppelin/contracts/token/ERC20/ERC20.sol"],
                                               self.root), "v5.0.2")
        # 0.8.0 source importing a 5.x-only path falls back to 5.0.2
        self.assertEqual(self.L.choose_release("^0.8.0", ["@openzeppelin/contracts/utils/ReentrancyGuard.sol"],
                                               self.root), "v5.0.2")
        self.assertEqual(self.L.choose_release(">=0.6.0 <0.8.0", ["@openzeppelin/contracts/math/SafeMath.sol"],
                                               self.root), "v3.4.2")

    def test_flattened_bundle(self):
        bundle = ('pragma solidity ^0.8.0;\nimport "./IERC20.sol";\nimport "@openzeppelin/contracts/token/ERC20/ERC20.sol";\n'
                  'interface IERC20 {}\ncontract ERC20 is IERC20 {}\ncontract T is ERC20 {}\n')
        self.assertEqual(self.status(bundle, "^0.8.0"), "flattened")       # before library resolution
        partial = bundle.replace("interface IERC20 {}\n", "")
        self.assertEqual(self.status(partial, "^0.8.0"), "unresolved")
        stripped = self.L.strip_imports(bundle)
        self.assertEqual(len(stripped), len(bundle))
        self.assertEqual(stripped.count("\n"), bundle.count("\n"))
        self.assertEqual(self.L.imports_of(stripped), [])
        self.assertIn("contract T is ERC20 {}", stripped)
        two = "// SPDX-License-Identifier: MIT\ncontract A {}\n// SPDX-License-Identifier: MIT\ncontract B {}\n"
        once = self.L.preprocess(two, "strip_imports+dedupe_spdx")
        self.assertEqual((once.count("SPDX-License-Identifier"), len(once)), (1, len(two)))
        self.assertEqual(P.PREPROCESSING["flattened"], "strip_imports+dedupe_spdx+reorder_units+dedupe_pragmas")
        # names in comments or strings do not count as declarations
        self.assertEqual(self.status('import "./X.sol";\n// contract X {}\nstring s = "contract X";', "^0.8.0"),
                         "unresolved")

    BUNDLE = ('// SPDX-License-Identifier: MIT\npragma solidity ^0.8.0;\npragma experimental ABIEncoderV2;\n'
              'import "./B.sol";\n/// @title derived\ncontract C is B, IFoo {\n  function f() public { SafeM.x(); }\n}\n'
              '// SPDX-License-Identifier: MIT\npragma abicoder v2;\npragma experimental SMTChecker;\n'
              'pragma experimental SMTChecker;\nabstract contract B is A {\n  // contract Z is Q {}\n'
              '  string s = "contract Fake {";\n}\ninterface IFoo {}\nlibrary SafeM { function x() internal {} }\n'
              'struct S { uint a; }\ncontract A { C c; }\n')

    def _order(self, text):
        return [n for n in __import__("re").findall(r'^(?:abstract )?(?:contract|interface|library) (\w+)', text, 8)]

    def test_reorder_units_bases_first_and_line_map(self):
        steps = P.PREPROCESSING["flattened"]
        out, lmap = self.L.preprocess_map(self.BUNDLE, steps)
        self.assertEqual(out, self.L.preprocess(self.BUNDLE, steps))
        order = self._order(out)
        self.assertEqual(sorted(order), ["A", "B", "C", "IFoo", "SafeM"])
        for base, derived in (("A", "B"), ("B", "C"), ("IFoo", "C"), ("SafeM", "C")):
            self.assertLess(order.index(base), order.index(derived))
        self.assertEqual(out.count("\n"), self.BUNDLE.count("\n"))
        self.assertEqual(out.count("SPDX-License-Identifier"), 1)
        self.assertEqual(out.count("ABIEncoderV2") + out.count("abicoder"), 1)      # first ABI coder kept
        self.assertEqual(out.count("SMTChecker"), 1)
        self.assertIn('string s = "contract Fake {";', out)                        # string / comment untouched
        self.assertIn("/// @title derived\ncontract C", out)                      # doc comment moves with its unit
        pre = self.L.preprocess(self.BUNDLE, "strip_imports+dedupe_spdx").split("\n")
        for i, line in enumerate(out.split("\n")[:-1], 1):       # every build line maps to its original line
            j = self.L.map_line(lmap, i)
            if "pragma" not in pre[j - 1]:
                self.assertEqual(pre[j - 1], line, (i, line))

    def test_dedupe_pragmas_quoted_value(self):
        two = 'pragma experimental "ABIEncoderV2";\ncontract A {}\npragma experimental ABIEncoderV2;\n'
        out = self.L.dedupe_pragmas(two)
        self.assertEqual((out.count("ABIEncoderV2"), len(out)), (1, len(two)))

    def test_reorder_units_keeps_ordered_text(self):
        ordered = "pragma solidity ^0.8.0;\ninterface I {}\ncontract A is I {}\ncontract B is A { I i; }\n"
        self.assertEqual(self.L.reorder_units(ordered), ordered)
        # a use cycle (A uses B, B is A) never puts a derived contract before its base
        cyc = "contract B is A {}\ncontract A { B b; }\n"
        self.assertEqual(self._order(self.L.reorder_units(cyc)), ["A", "B"])

    def test_scan_set_excludes_unresolved(self):
        recs = [{"source_id": f"src-{i:04d}", "family_id": f"fam-{i:04d}", "solc_major": "0.8",
                 "size_bucket": "lt100",
                 "import_status": ("none", "resolvable", "unresolved", "flattened")[i % 4]}
                for i in range(400)]
        chosen = P.scan_set(recs, target=1000)
        self.assertEqual(len(chosen), 300)
        self.assertNotIn("unresolved", {r["import_status"] for r in chosen})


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
        fams["fam-solidifi-curated"] = ["solidifi", "smartbugs-curated"]
        s = P.assign_splits(fams)
        self.assertEqual({s["fam-curated"], s["fam-case"], s["fam-solidifi-curated"]}, {"test"})
        self.assertNotIn("solidifi", P.FORCED_TEST)   # P4.3b: SolidiFI alone is assigned like the rest

    def test_solidifi_families_go_through_assignment(self):
        fams = dict(self.FAMS)
        sol = {f"fam-sol-{i:03d}": ["solidifi"] for i in range(400)}
        fams.update(sol)
        s = P.assign_splits(fams)
        c = Counter(s[f] for f in sol)
        self.assertGreater(c["train"], c["test"])
        self.assertEqual(set(c), {"train", "validation", "test"})

    def test_size_aware_balance_with_large_families(self):
        # heavy-tailed synthetic corpus: many singletons, some mid-size, a few very large families
        sizes = {}
        for i in range(20000):
            k = i % 1000
            sizes[f"fam-{i:05d}"] = (2000 + 37 * k if k < 4 else 60 + 9 * k if k < 30 else 6 + k % 45 if k < 150
                                     else 2 + k % 4 if k < 450 else 1)
        fams = {f: ["disl"] for f in sizes}
        fams["fam-curated"] = ["smartbugs-curated"]
        sizes["fam-curated"] = 300
        s = P.assign_splits(fams, sizes=sizes)
        self.assertEqual(s["fam-curated"], "test")
        self.assertEqual(s, P.assign_splits(dict(reversed(list(fams.items()))), sizes=sizes))
        tot = sum(sizes.values())
        got, nfam = Counter(), Counter(s.values())
        for f, sp in s.items():
            got[sp] += sizes[f]
        for sp, target in (("train", 0.70), ("validation", 0.15), ("test", 0.15)):
            self.assertAlmostEqual(got[sp] / tot, target, delta=0.01)
            self.assertAlmostEqual(nfam[sp] / len(s), target, delta=0.01)

    def test_one_split_per_family(self):
        # split is a function of the family id: every source of a family lands in the same split
        recs = [{"family_id": f"fam-{i % 50:04d}"} for i in range(500)]
        s = P.assign_splits({r["family_id"]: ["disl"] for r in recs})
        per_fam = {}
        for r in recs:
            per_fam.setdefault(r["family_id"], set()).add(s[r["family_id"]])
        self.assertTrue(all(len(v) == 1 for v in per_fam.values()))


class SplitStrata(unittest.TestCase):
    """Family-size strata assignment (1, 2-5, 6-50, 51-1000, >1000 sources)."""

    @staticmethod
    def _corpus(n=6000):
        sizes = {f"fam-{i:05d}": (1 if i % 3 == 0 else 2 + i % 4 if i % 3 == 1 else 6 + i % 40) for i in range(n)}
        sizes.update({f"big-{i}": 1200 + 100 * i for i in range(20)})
        sizes.update({f"mid-{i}": 51 + 13 * i for i in range(60)})
        return {f: ["disl"] for f in sizes}, sizes

    def test_family_stratum_bounds(self):
        self.assertEqual([P.family_stratum(n) for n in (1, 2, 5, 6, 50, 51, 1000, 1001)],
                         ["1", "2-5", "2-5", "6-50", "6-50", "51-1000", "51-1000", ">1000"])

    def test_deterministic_and_seeded(self):
        fams, sizes = self._corpus()
        a = P.assign_splits(fams, seed=11, sizes=sizes)
        self.assertEqual(a, P.assign_splits(dict(reversed(list(fams.items()))), seed=11, sizes=dict(reversed(list(sizes.items())))))
        self.assertEqual(a, P.assign_splits(fams, seed=11, sizes=sizes))
        self.assertNotEqual(a, P.assign_splits(fams, seed=12, sizes=sizes))

    def test_family_and_source_ratios_near_target(self):
        fams, sizes = self._corpus()
        s = P.assign_splits(fams, sizes=sizes)
        nfam, nsrc = Counter(s.values()), Counter()
        for f, sp in s.items():
            nsrc[sp] += sizes[f]
        tot = sum(sizes.values())
        for sp, target in P.SPLIT_TARGETS:
            self.assertAlmostEqual(nfam[sp] / len(s), target, delta=0.01)
            self.assertAlmostEqual(nsrc[sp] / tot, target, delta=0.015)
        # and inside each of the three populous strata
        for st in ("1", "2-5", "6-50"):
            fs = [f for f in s if P.family_stratum(sizes[f]) == st]
            c = Counter(s[f] for f in fs)
            for sp, target in P.SPLIT_TARGETS:
                self.assertAlmostEqual(c[sp] / len(fs), target, delta=0.02)

    def test_benchmark_and_case_families_forced_to_test(self):
        fams, sizes = self._corpus()
        forced = {"x-curated": (["smartbugs-curated"], 1), "x-solidifi": (["solidifi", "smartbugs-curated"], 4),
                  "x-case": (["amasca-cases"], 30), "x-big": (["disl", "smartbugs-curated"], 5000)}
        for f, (ds, n) in forced.items():
            fams[f], sizes[f] = ds, n
        s = P.assign_splits(fams, sizes=sizes)
        self.assertEqual({s[f] for f in forced}, {"test"})

    def test_no_family_in_two_splits(self):
        fams, sizes = self._corpus()
        s = P.assign_splits(fams, sizes=sizes)
        self.assertEqual(set(s), set(fams))
        self.assertTrue(set(s.values()) <= {"train", "validation", "test"})
        recs = [{"family_id": f, "i": i} for f in list(fams)[:500] for i in range(3)]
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



class CommittedSplitFiles(unittest.TestCase):
    """The committed split / scan-set files agree with each other and hold ids and hashes only."""

    def setUp(self):
        import json
        sp, ss = P.SPLITS_DIR / "p4-splits.json", P.SCAN_SET_PATH
        if not (sp.is_file() and ss.is_file()):
            self.skipTest("data/splits P4 files not present")
        self.splits = json.loads(sp.read_text(encoding="utf-8"))
        self.scan = P.load_scan_set()

    def test_scan_set_is_gzip_only(self):
        self.assertFalse((P.SPLITS_DIR / "p4-scan-set.json").exists())
        self.assertEqual(P.SCAN_SET_PATH.read_bytes()[:2], b"\x1f\x8b")
        self.assertEqual(set(self.scan["eligible_import_status"]), {"none", "resolvable", "flattened"})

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


if __name__ == "__main__":
    unittest.main()
