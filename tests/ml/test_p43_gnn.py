import unittest

import p43_synthetic as syn
from triage import ml_data
from triage.gnn.slice_graph import build_slice, locate_function, program_from_slither, slice_for_finding

try:
    import torch  # noqa: F401
    import torch_geometric  # noqa: F401
    HAVE_PYG = True
except ImportError:
    HAVE_PYG = False


class SliceBuilderTests(unittest.TestCase):
    def test_slice_has_typed_edges_and_seed(self):
        g = build_slice(syn.program(True), "A.withdraw()", [11])
        seeds = [n for n in g["nodes"] if n["flags"]["is_seed"]]
        self.assertEqual([n["line"] for n in seeds], [11])
        types = {e[2] for e in g["edges"]}
        self.assertTrue({"control", "control_rev", "data", "data_rev", "call", "call_rev"} <= types)
        self.assertTrue(g["flags"]["delegatecall"] and g["flags"]["unresolved_call"])
        self.assertFalse(g["flags"]["truncated"])

    def test_node_cap_sets_truncation_flag(self):
        g = build_slice(syn.program(False), "A.withdraw()", [11], node_cap=3)
        self.assertEqual(len(g["nodes"]), 3)
        self.assertTrue(g["flags"]["truncated"])
        self.assertEqual(g["nodes_before_cap"], 7)
        self.assertTrue(all(0 <= a < 3 and 0 <= b < 3 for a, b, _ in g["edges"]))

    def test_unmatched_lines_fall_back_to_function_and_flag_it(self):
        g = build_slice(syn.program(False), "A.withdraw()", [999])
        self.assertTrue(g["flags"]["no_seed_line_match"])

    def test_unknown_function_is_extraction_failure(self):
        g = slice_for_finding(syn.program(False), syn.finding("f", "s", "r", function="nope()"))
        self.assertTrue(g["flags"]["extraction_failed"])
        self.assertEqual(locate_function(syn.program(False), "A.sol", "withdraw()"), "A.withdraw()")

    def test_slither_adapter_maps_attributes(self):
        program = program_from_slither(_FakeSlither())
        fn = program["functions"]["C.pay()"]
        self.assertEqual(fn["succ"], [[0, 1]])
        self.assertEqual(fn["nodes"][1]["state_writes"], ["C.bal"])
        self.assertTrue(fn["nodes"][1]["low_level_call"] and fn["nodes"][1]["delegatecall"])
        self.assertTrue(fn["nodes"][1]["unresolved_call"])
        self.assertEqual(fn["nodes"][0]["calls"], ["C.pay()"])


@unittest.skipUnless(HAVE_PYG, "torch / torch_geometric not installed")
class GnnTrainingTests(unittest.TestCase):
    def test_trains_with_same_splits_and_metrics(self):
        from triage.gnn import train_gnn
        findings, labels, splits, fams, meta, graphs = syn.dataset(n_families=40)
        f = ml_data.load_findings(findings)
        lab, _ = ml_data.load_labels(labels)
        data, _ = ml_data.assemble(f, lab, fams["source_families"], ml_data.load_family_splits(splits))
        g = {r["finding_id"]: r["graph"] for r in graphs}
        g.pop(findings[0]["finding_id"])  # one missing graph exercises the metadata fallback
        m = {r["finding_id"]: r for r in meta}
        report, fitted = train_gnn.train_and_evaluate(f, data, m, fams["source_families"], g, [0],
                                                      min_labels=20, epochs=15)
        self.assertEqual(set(report["per_seed"]["0"]["metrics"]), set(ml_data.SPLITS))
        self.assertEqual(sum(c["metadata_fallback"] for c in report["graph_coverage"].values()), 1)
        self.assertGreater(report["summary"]["validation"]["pr_auc_labeled"]["mean"], 0.6)
        self.assertEqual(len(fitted[0][1]), len(findings))

    def test_refuses_without_labels(self):
        from triage.gnn import train_gnn
        findings, labels, splits, fams, meta, graphs = syn.dataset(n_families=10, per_family=1)
        f = ml_data.load_findings(findings)
        data, _ = ml_data.assemble(f, {}, fams["source_families"], ml_data.load_family_splits(splits))
        with self.assertRaisesRegex(ml_data.InsufficientLabels, "found 0 verified labels"):
            train_gnn.train_and_evaluate(f, data, {}, fams["source_families"], {}, [0])


# ---- duck-typed stand-ins for the Slither objects the adapter reads

class _Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class LowLevelCall:
    function_name = "delegatecall"


class Assignment:
    function_name = None


def _fake_function():
    var = _Obj(canonical_name="C.bal")
    fn = _Obj(full_name="pay()", nodes=[], source_mapping=_Obj(filename=_Obj(relative="C.sol")))
    fn.contract_declarer = _Obj(name="C")
    entry = _Obj(node_id=0, type=_Obj(name="ENTRY_POINT"), irs=[], internal_calls=[_Obj(function=fn)],
                 high_level_calls=[], low_level_calls=[], local_variables_written=[], local_variables_read=[],
                 state_variables_read=[], state_variables_written=[], source_mapping=_Obj(lines=[3]))
    call = _Obj(node_id=1, type=_Obj(name="EXPRESSION"), irs=[LowLevelCall(), Assignment()], internal_calls=[],
                high_level_calls=[], low_level_calls=[("target", "delegatecall")], local_variables_written=[],
                local_variables_read=[], state_variables_read=[], state_variables_written=[var],
                source_mapping=_Obj(lines=[4]), sons=[])
    entry.sons = [call]
    fn.nodes = [entry, call]
    return fn


class _FakeSlither:
    def __init__(self):
        self.contracts = [_Obj(functions_and_modifiers_declared=[_fake_function()])]


if __name__ == "__main__":
    unittest.main()
