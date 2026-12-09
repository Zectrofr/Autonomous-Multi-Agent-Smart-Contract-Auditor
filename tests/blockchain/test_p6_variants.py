"""P6.1 paired variants: committed variants are consistent, and each rewrite keeps what it promises.

Static checks run everywhere; the rewrite checks need solc (container or host).
"""

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from support import ROOT, gate

from verification import variants as V
from verification.cases import CASES, REFERENCES, load_case, render
from verification.compiler import compile_contract
from verification.recipe import load_recipe

MANIFEST = json.loads(V.MANIFEST.read_text(encoding="utf-8")) if V.MANIFEST.is_file() else None


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _records():
    return [(vj.parent, json.loads(vj.read_text(encoding="utf-8")))
            for vj in sorted(CASES.glob("*/variants/*/variant.json"))]


class CommittedVariants(unittest.TestCase):
    def test_manifest_reconciles_with_the_variant_files(self):
        self.assertIsNotNone(MANIFEST, "run `python -m verification.variants run --run-id ...`")
        recs = _records()
        by_case = {}
        for d, rec in recs:
            by_case.setdefault(rec["base_case_id"], []).append(rec)
        rows = {r["case_id"]: r for r in MANIFEST["cases"]}
        self.assertEqual(set(rows), set(by_case))
        for cid, row in rows.items():
            self.assertEqual(row["tried"], len(by_case[cid]), cid)
            self.assertEqual(row["accepted"], sum(r["status"] == "accepted" for r in by_case[cid]), cid)
            # the funnel only narrows
            seq = [row[k] for k in ("tried", "compiled", "legit_ok", "faulty_kept", "patched_kept", "accepted")]
            self.assertEqual(seq, sorted(seq, reverse=True), cid)
        self.assertEqual(MANIFEST["totals"]["accepted"], sum(r["status"] == "accepted" for _, r in recs))
        # every pending-review base case was tried
        self.assertEqual(set(rows), set(V.base_cases()))

    def test_each_variant_is_paired_recorded_and_in_its_family(self):
        for d, rec in _records():
            cid, vid = rec["base_case_id"], rec["variant_id"]
            self.assertEqual(d, CASES / cid / "variants" / vid)
            case = load_case(CASES / cid)
            self.assertEqual(rec["family_id"], case["family_id"], f"{cid}/{vid}")   # splits keep them together
            self.assertTrue(rec["rewrites"], f"{cid}/{vid}: no rewrite recorded")
            for side in ("faulty", "patched"):
                f = rec["files"][side]
                self.assertEqual(_sha(ROOT / f["path"]), f["sha256"], f"{cid}/{vid}/{side}")
                self.assertEqual(f["base_sha256"], _sha(CASES / cid / f"{side}.sol"), f"{cid}/{vid}/{side}")
                self.assertNotEqual(f["sha256"], f["base_sha256"], f"{cid}/{vid}/{side}")
                r = load_recipe(d / f"recipe.{side}.json")
                self.assertEqual(_sha(d / f"recipe.{side}.json"), rec["files"][f"recipe.{side}"]["sha256"])
                self.assertEqual(r["target"]["source"], f["path"])
                self.assertEqual(r["family_id"], case["family_id"])
                if rec.get("pinned_via"):     # pinned through an accepted base review (B6-3 / auto-validation)
                    self.assertEqual(r["review"]["pinned_via"], rec["pinned_via"])
                    self.assertEqual(r["review"]["status"], case["review"]["status"])
                else:
                    self.assertEqual(r["review"]["status"], "UNREVIEWED")
                # the variant recipe is the base recipe with only the source and the ids changed
                base = render(case, side)
                for key in ("setup", "legitimate", "property_params", "actor_model", "accounts", "aux",
                            "property_id", "template"):
                    self.assertEqual(r[key], base[key], f"{cid}/{vid}/{side}: {key}")
                self.assertEqual({k: v for k, v in r["target"].items() if k != "source"},
                                 {k: v for k, v in base["target"].items() if k != "source"})

    def test_accepted_variants_have_evidence_and_excluded_have_reasons(self):
        recs = _records()
        self.assertTrue(any(r["status"] == "accepted" for _, r in recs))
        for d, rec in recs:
            val = rec.get("validation") or {}
            if rec["status"] == "accepted":
                self.assertEqual(val["stages"], list(V.STAGES), d)
                self.assertTrue(all(val["legitimate"][s]["passed"] for s in ("faulty", "patched")), d)
                fo, po = val["reference_outcome"]["faulty"], val["reference_outcome"]["patched"]
                self.assertTrue(fo["manifest_valid"] and fo["replays_violated"] and all(fo["replays_violated"]), d)
                self.assertNotEqual(fo["verdict"], "CONFIRMED", d)      # unpinned variant recipes never confirm
                self.assertEqual((po["verdict"], po["reason_code"]), ("UNCONFIRMED", "NO_VIOLATION_ESTABLISHED"), d)
                self.assertTrue(po["manifest_valid"], d)
                self.assertTrue(fo["manifest"] and po["manifest"], d)
            else:
                self.assertEqual(rec["status"], "excluded", d)
                self.assertTrue(val.get("exclusion_reason"), d)
                self.assertIn(val.get("excluded_at"), V.STAGES, d)

    def test_only_accepted_variants_are_targets(self):
        paths = V.accepted_variant_recipes()
        accepted = {d for d, r in _records() if r["status"] == "accepted"}
        self.assertEqual({p.parent for p in paths}, accepted)
        self.assertEqual(len(paths), 2 * len(accepted))

    def test_reference_triggers_stay_outside_the_variant_folders(self):
        for d, _ in _records():
            for p in d.iterdir():
                self.assertIn(p.name, {"faulty.sol", "patched.sol", "recipe.faulty.json", "recipe.patched.json",
                                       "variant.json"}, p)
                if p.suffix == ".sol":
                    text = p.read_text(encoding="utf-8")
                    for ref in REFERENCES.glob("*.sol"):
                        self.assertNotIn(f"contract {ref.stem}", text, p)


SAMPLE = b"""// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

contract Box {
    mapping(address => uint256) public balances;
    address private keeper;
    uint256 internal total;

    modifier onlyKeeper() {
        require(msg.sender == keeper, "no");
        _;
    }

    constructor() { keeper = msg.sender; }

    // deposit for the caller
    function deposit() public payable {
        uint256 amount = msg.value;
        balances[msg.sender] += amount;
        total = _add(total, amount);
    }

    function _add(uint256 a, uint256 b) internal pure returns (uint256) { return a + b; }

    function sweep(address to, uint256 amount) public onlyKeeper returns (bool ok) {
        (ok, ) = to.call{value: amount}("");
    }
}
"""


@gate
class RewritesKeepTheirPromises(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="amasca-p6v-"))
        case = {"case_id": "unit", "target": {"contract": "Box", "solc": "0.8.28"}, "aux": []}
        cls.ctx = V.Ctx(case, "0.8.28", "Box", {"Box", "deposit", "sweep", "balances"}, {})

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _compile(self, src: bytes, name: str):
        p = self.tmp / f"{name}.sol"
        p.write_bytes(src)
        return compile_contract(p, "Box", "0.8.28")

    def test_each_rewrite_compiles_and_keeps_the_selectors(self):
        base = self._compile(SAMPLE, "base")
        for op in ({"op": "split_function"}, {"op": "inline_modifier"}, {"op": "dead_code"},
                   {"op": "reorder_members", "seed": 5}, {"op": "rename", "seed": 5},
                   {"op": "format", "indent": "\t", "strip_comments": True, "blank_lines": 0, "add_comments": True}):
            out, info = V.REWRITES[op["op"]](SAMPLE, self.ctx, op)
            self.assertIsNotNone(info, op)
            self.assertNotEqual(out, SAMPLE, op)
            art = self._compile(out, op["op"])
            self.assertEqual(art.selectors, base.selectors, op)

    def test_rename_spares_public_names_and_members(self):
        out, info = V.rename(SAMPLE, self.ctx, {"op": "rename", "seed": 1})
        renamed = set(info["names"])
        self.assertTrue({"keeper", "total", "amount", "_add", "onlyKeeper", "a", "b", "to", "ok"} <= renamed)
        for kept in ("balances", "deposit", "sweep", "Box", "msg", "value", "sender", "call"):
            self.assertNotIn(kept, renamed)
        self.assertIn(b"msg.sender", out)
        self.assertIn(b".call{value:", out)

    def test_reorder_keeps_storage_order(self):
        out, info = V.reorder_members(SAMPLE, self.ctx, {"op": "reorder_members", "seed": 3})
        self.assertTrue(info["storage_order_kept"])
        pos = [out.index(n) for n in (b"public balances", b"private keeper", b"internal total")]
        self.assertEqual(pos, sorted(pos))
        unit = V.solc_ast(out, "0.8.28")
        box = V._target(unit, "Box")
        names = [m.name for m in V.members(box)]
        self.assertNotEqual(names, [m.name for m in V.members(V._target(V.solc_ast(SAMPLE, "0.8.28"), "Box"))])

    def test_dead_code_is_never_called(self):
        out, info = V.dead_code(SAMPLE, self.ctx, {"op": "dead_code"})
        self.assertFalse(info["called"])
        self.assertEqual(out.count(info["function"].encode()), 1)      # declared, never referenced

    def test_split_moves_the_body_into_a_private_helper(self):
        out, info = V.split_function(SAMPLE, self.ctx, {"op": "split_function"})
        self.assertEqual(info["function"], "deposit")
        self.assertIn(f"function {info['helper']}() private".encode(), out)
        self.assertEqual(out.count(info["helper"].encode()), 2)          # defined once, called once

    def test_inline_modifier_only_where_it_is_last(self):
        out, info = V.inline_modifier(SAMPLE, self.ctx, {"op": "inline_modifier"})
        self.assertEqual(info["inlined"], ["onlyKeeper->sweep"])
        self.assertNotIn(b"public onlyKeeper", out)

    def test_format_keeps_the_header_and_drops_later_comments(self):
        out, _ = V.format_source(SAMPLE, self.ctx, {"op": "format", "indent": "  ", "strip_comments": True,
                                                    "blank_lines": 1, "add_comments": False})
        self.assertTrue(out.startswith(b"// SPDX-License-Identifier: MIT"))
        self.assertNotIn(b"deposit for the caller", out)
        self.assertIn(b"\n  function deposit()", out)


if __name__ == "__main__":
    unittest.main()
