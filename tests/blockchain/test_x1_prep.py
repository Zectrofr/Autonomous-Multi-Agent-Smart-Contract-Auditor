"""X1 preparation (guide p.22): shortlist schema, recipe validation and the clean
refusal when no archive RPC is available. No network and no containers here."""

import copy
import json
import unittest
from pathlib import Path

from support import ROOT

from verification.properties import PROPERTY_IDS
from verification.x1 import run as x1run
from verification.x1.schema import (CLASS_PROPERTY, SchemaError, validate_incident,
                                     validate_shortlist, validate_x1_recipe)

DOC = json.loads((ROOT / "verification/x1/incidents.json").read_text(encoding="utf-8"))


class Shortlist(unittest.TestCase):
    def test_shortlist_validates(self):
        incidents = validate_shortlist(DOC)
        self.assertGreaterEqual(len(incidents), 10)

    def test_classes_are_supported_only(self):
        for e in DOC["incidents"]:
            self.assertIn(e["class"], ("reentrancy", "access-control"), e["id"])

    def test_each_class_maps_to_a_trusted_oracle(self):
        for cls, pid in CLASS_PROPERTY.items():
            self.assertIn(pid, PROPERTY_IDS, cls)

    def test_provenance_present(self):
        src = DOC["source"]
        for key in ("repository", "revision", "license"):
            self.assertTrue(src.get(key), key)

    def test_ranks_and_ids_unique(self):
        ids = [e["id"] for e in DOC["incidents"]]
        ranks = [e["rank"] for e in DOC["incidents"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ranks), len(set(ranks)))

    def test_bad_incidents_rejected(self):
        base = DOC["incidents"][0]
        for mutate in (
            lambda e: e.update(victim="0x1234"),
            lambda e: e.update(**{"class": "integer-overflow"}),
            lambda e: e.update(chain="solana"),
            lambda e: e.update(fork_block=-1),
            lambda e: e.update(poc_sha256="nope"),
            lambda e: e.update(poc_path="../../etc/passwd"),
            lambda e: e.pop("victim"),
        ):
            bad = copy.deepcopy(base)
            mutate(bad)
            with self.assertRaises(SchemaError):
                validate_incident(bad)

    def test_duplicate_rank_rejected(self):
        bad = copy.deepcopy(DOC)
        bad["incidents"][1]["rank"] = bad["incidents"][0]["rank"]
        with self.assertRaises(SchemaError):
            validate_shortlist(bad)


class Recipe(unittest.TestCase):
    def test_recipe_from_each_incident(self):
        for e in DOC["incidents"]:
            r = x1run.build_recipe(e)
            self.assertEqual(r["schema"], "amasca.x1-recipe/v1")
            self.assertEqual(r["stratum"], "x1")
            self.assertEqual(r["property_id"], CLASS_PROPERTY[e["class"]])
            self.assertIs(r["reference"]["evaluator_only"], True)
            self.assertFalse(r["actor_model"]["impersonation"])

    def test_recipe_rejects_wrong_property(self):
        r = x1run.build_recipe(DOC["incidents"][0])
        r["property_id"] = "HONEST-DEPOSITOR-SOLVENCY-02"
        with self.assertRaises(SchemaError):
            validate_x1_recipe(r, known_properties=set(PROPERTY_IDS))

    def test_recipe_rejects_unknown_oracle(self):
        r = x1run.build_recipe(DOC["incidents"][0])
        with self.assertRaises(SchemaError):
            validate_x1_recipe(r, known_properties={"SOME-OTHER-ORACLE"})

    def test_recipe_requires_evaluator_only_reference(self):
        r = x1run.build_recipe(DOC["incidents"][0])
        r["reference"]["evaluator_only"] = False
        with self.assertRaises(SchemaError):
            validate_x1_recipe(r)

    def test_recipe_rejects_impersonation(self):
        r = x1run.build_recipe(DOC["incidents"][0])
        r["actor_model"]["impersonation"] = True
        with self.assertRaises(SchemaError):
            validate_x1_recipe(r)


class Refusal(unittest.TestCase):
    def setUp(self):
        self._saved = __import__("os").environ.pop(x1run.FORK_ENV, None)

    def tearDown(self):
        if self._saved is not None:
            __import__("os").environ[x1run.FORK_ENV] = self._saved

    def test_run_refuses_without_archive_rpc(self):
        rc = x1run.main(["run", "--incident", DOC["incidents"][0]["id"]])
        self.assertEqual(rc, 2)

    def test_resolve_fork_url_refuses_non_http(self):
        with self.assertRaises(x1run.X1Refusal):
            x1run.resolve_fork_url("ftp://nope")

    def test_unknown_incident_refuses(self):
        rc = x1run.main(["run", "--incident", "x1-does-not-exist", "--fork-url", "http://x"])
        self.assertEqual(rc, 2)

    def test_list_runs_offline(self):
        self.assertEqual(x1run.main(["list"]), 0)


if __name__ == "__main__":
    unittest.main()
