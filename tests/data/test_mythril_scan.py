"""Bounded Mythril adapter (auditor/mythril_scan.py), with the process runner mocked (no Docker, no myth).

The issue documents below are hand-written in the shape of Mythril 0.24.8 `myth analyze -o json`
(mythril/analysis/report.py Issue.as_dict + Report.as_json, and cli.exit_with_error); they are not
recorded tool output.
"""
import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from auditor import mythril_scan as M
from schemas.proposal_validation import validate_proposal

REPO = Path(__file__).resolve().parents[2]
VAULT = REPO / "verification" / "fixtures" / "Vault.sol"

ISSUES = [
    {"title": "External Call To User-Supplied Address", "swc-id": "107", "contract": "Vault",
     "description": "A call to a user-supplied address is executed.\nAn external message call to an address "
                    "specified by the caller is executed.",
     "function": "withdraw()", "severity": "Low", "address": 391,
     "tx_sequence": {"initialState": {"accounts": {}}, "steps": [{"input": "0x3ccfd60b", "value": "0x0"}]},
     "min_gas_used": 1101, "max_gas_used": 36703, "sourceMap": "461:44",
     "filename": "/src/Vault.sol", "lineno": 21, "code": 'msg.sender.call{value: amount}("")'},
    {"title": "State access after external call", "swc-id": "107", "contract": "Vault",
     "description": "Write to persistent state following external call\nThe contract account state is "
                    "accessed after an external call to a user defined address.",
     "function": "withdraw()", "severity": "Medium", "address": 541,
     "tx_sequence": {"initialState": {"accounts": {}}, "steps": [{"input": "0x3ccfd60b", "value": "0x1"}]},
     "min_gas_used": 1102, "max_gas_used": 37000, "sourceMap": "550:24",
     "filename": "/src/Vault.sol", "lineno": 23, "code": "balances[msg.sender] = 0"},
]
OK = json.dumps({"success": True, "error": None, "issues": ISSUES})
ZERO = json.dumps({"success": True, "error": None, "issues": []})
BUILD_ERR = json.dumps({"success": False, "issues": [], "error": "Solc experienced a fatal error (code: 1).\n\n"
                        "/src/Vault.sol:21:9: ParserError: Expected ';' but got identifier"})
CRASH_JSON = json.dumps({"success": False, "issues": [], "error": "Analysis error encountered: z3 exception"})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="myth-", dir=REPO / "artifacts" if (REPO / "artifacts").is_dir() else None))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = [mock.patch.object(M, "_linux_solc", return_value=self.tmp / "solc-linux"),
             mock.patch.object(M, "_docker_ready", return_value=None)]
        for x in p:
            x.start()
            self.addCleanup(x.stop)
        self.calls = []

    def run_with(self, result, name="out", **kw):
        def fake(argv, timeout, cname=None):
            self.calls.append((argv, timeout, cname))
            return result
        with mock.patch.object(M, "_execute", side_effect=fake):
            return M.scan(VAULT, "0.8.28", self.tmp / name, timeout_s=kw.pop("timeout_s", 60), **kw)


class TestStatuses(Base):
    def test_findings_scanned_and_schema_valid(self):
        rec = self.run_with((1, OK, "", False))
        self.assertEqual(rec["status"], "scanned")
        self.assertEqual(rec["findings_count"], 2)
        rows = [json.loads(l) for l in (self.tmp / "out" / "findings.jsonl").read_text().splitlines()]
        self.assertEqual(len(rows), 2)
        for r in rows:
            validate_proposal("Finding", r)
            self.assertEqual(r["category"], "SWC-107")
            self.assertEqual(r["scanner"][0]["name"], "mythril")
            self.assertEqual(r["scanner"][0]["version"], "0.24.8")
            self.assertEqual(r["scanner"][0]["rule_id"], "SWC-107")
            ref = r["scanner"][0]["raw_record_ref"]
            self.assertRegex(ref, r"^raw/mythril-[0-9a-f]{64}\.json#/issues/[01]$")
            self.assertTrue((self.tmp / "out" / ref.split("#")[0]).is_file())
            self.assertEqual(r["location"]["path"], "Vault.sol")
            self.assertEqual(r["location"]["function"], "withdraw()")
        self.assertEqual(sorted(r["location"]["start_line"] for r in rows), [21, 23])
        self.assertIn("mythril_s", rec["timings"])

    def test_zero_findings_is_scanned_with_count_zero(self):
        rec = self.run_with((0, ZERO, "", False))
        self.assertEqual((rec["status"], rec["findings_count"]), ("scanned", 0))

    def test_timeout_is_not_zero_findings(self):
        rec = self.run_with((None, "", "", True))
        self.assertEqual(rec["status"], "timeout")
        self.assertIsNone(rec["findings_count"])
        self.assertFalse((self.tmp / "out" / "findings.jsonl").exists())
        # exit 124 only counts as a timeout when the wall clock was really spent; a quick 124 is a tool error
        rec = self.run_with((124, "", "", False), name="o2")
        self.assertEqual(rec["status"], "tool_error")

    def test_in_container_timeout_after_wall(self):
        wall = M.wall_clock_s(60)
        clock = iter([0.0, float(wall + 1), float(wall + 1), float(wall + 1)])
        with mock.patch.object(M.time, "monotonic", side_effect=lambda: next(clock)):
            rec = self.run_with((124, "", "", False))
        self.assertEqual(rec["status"], "timeout")
        self.assertIsNone(rec["findings_count"])

    def test_build_error(self):
        rec = self.run_with((0, BUILD_ERR, "", False))
        self.assertEqual(rec["status"], "build_error")
        self.assertIsNone(rec["findings_count"])
        self.assertIn("ParserError", rec["reason"])

    def test_malformed_output_is_tool_error(self):
        for i, out in enumerate(["Traceback (most recent call last):\n  ...\nKeyError: 'x'", '{"success": tru',
                                 "", json.dumps({"success": True, "error": None, "issues": ["bad"]})]):
            rec = self.run_with((1, out, "boom", False), name=f"m{i}")
            self.assertEqual(rec["status"], "tool_error", out)
            self.assertIsNone(rec["findings_count"])

    def test_unsuccessful_analysis_is_tool_error(self):
        self.assertEqual(self.run_with((0, CRASH_JSON, "", False))["status"], "tool_error")

    def test_oom_kill_is_tool_error(self):
        rec = self.run_with((137, "", "", False))
        self.assertEqual(rec["status"], "tool_error")
        self.assertIn("137", rec["reason"])

    def test_unpinned_solc_is_unsupported(self):
        with mock.patch.object(M, "_linux_solc", side_effect=M.Unsupported("solc 0.8.99 is not pinned")):
            rec = self.run_with((0, OK, "", False))
        self.assertEqual(rec["status"], "unsupported")
        self.assertEqual(self.calls, [])

    def test_docker_down_is_environment_error(self):
        with mock.patch.object(M, "_docker_ready", return_value="Docker engine not running"):
            rec = self.run_with((0, OK, "", False))
        self.assertEqual(rec["status"], "environment_error")
        self.assertEqual(self.calls, [])

    def test_host_mode_without_myth_is_unsupported(self):
        with mock.patch.object(M.shutil, "which", return_value=None):
            rec = self.run_with((0, OK, "", False), mode="host")
        self.assertEqual(rec["status"], "unsupported")


class TestIdentity(Base):
    def test_stable_ids_on_repeated_parse(self):
        a = self.run_with((1, OK, "", False), name="a")
        # a second run whose solver picked other transaction values / gas: same observation, same ids
        issues = json.loads(OK)["issues"]
        for x in issues:
            x["tx_sequence"]["steps"][0]["value"] = "0x99"
            x["max_gas_used"] += 7
        b = self.run_with((1, json.dumps({"success": True, "error": None, "issues": list(reversed(issues))}), "", False),
                          name="b")
        ids = lambda n: sorted(json.loads(l)["finding_id"] for l in (self.tmp / n / "findings.jsonl").read_text().splitlines())
        self.assertEqual(ids("a"), ids("b"))
        self.assertTrue(all(i.startswith("sha256:finding:v1:") for i in ids("a")))
        self.assertEqual(a["source_id"], b["source_id"])

    def test_parse_is_deterministic(self):
        doc = json.loads(OK)
        one = M.findings_from(doc, "src-1", "bld-1", "Vault.sol", "Vault.sol", "0.24.8", "raw/x.json")
        two = M.findings_from(json.loads(OK), "src-1", "bld-1", "Vault.sol", "Vault.sol", "0.24.8", "raw/x.json")
        self.assertEqual(one, two)
        other = M.findings_from(doc, "src-2", "bld-1", "Vault.sol", "Vault.sol", "0.24.8", "raw/x.json")
        self.assertNotEqual({f["finding_id"] for f in one}, {f["finding_id"] for f in other})


def slither_finding(fid, line, category="SWC-107", sid="src-1", path="Vault.sol"):
    return {"schema_version": "0.1.0-proposal", "finding_id": fid, "source_id": sid, "build_id": "bld-slither",
            "location": {"path": path, "function": "Vault.withdraw()", "start_line": line, "end_line": line},
            "category": category,
            "scanner": [{"name": "slither", "version": "0.11.6", "rule_id": "reentrancy-eth",
                         "raw_record_ref": "raw/x.json.gz#/results/detectors/0"}]}


class TestMerge(Base):
    def test_merge_same_key_and_keep_others(self):
        sl = [slither_finding("s-a", 23), slither_finding("s-b", 30, "SWC-104"),
              slither_finding("s-c", 21, sid="src-OTHER")]
        rec = self.run_with((1, OK, "", False), source_id="src-1", build_id="bld-myth", slither_findings=sl)
        merged = [json.loads(l) for l in (self.tmp / "out" / "merged-findings.jsonl").read_text().splitlines()]
        for r in merged:
            validate_proposal("Finding", r)
        by = {r["finding_id"]: r for r in merged}
        self.assertEqual([s["name"] for s in by["s-a"]["scanner"]], ["slither", "mythril"])
        self.assertEqual(by["s-a"]["build_id"], "bld-slither")
        self.assertEqual(len(by["s-b"]["scanner"]), 1)
        self.assertEqual(len(by["s-c"]["scanner"]), 1)                 # other source_id: never merged
        self.assertEqual(len(merged), 4)                                # 3 slither + the unmatched line-21 one
        self.assertEqual(rec["merge"], {"slither_findings": 3, "mythril_findings": 2, "merged_into_slither": 1,
                                        "kept_separate": 1, "result_findings": 4})
        self.assertEqual(len(sl[0]["scanner"]), 1)                      # input not mutated

    def test_no_line_never_merges(self):
        m = M.findings_from({"success": True, "issues": [dict(ISSUES[0], lineno=None)]}, "src-1", "b", "Vault.sol",
                            "Vault.sol", "0.24.8", "raw/x.json")
        s = [dict(slither_finding("s", 1), location={"path": "Vault.sol", "function": None,
                                                       "start_line": None, "end_line": None})]
        merged, mapping = M.merge_with_slither(s, m)
        self.assertEqual(len(merged), 2)
        self.assertIsNone(mapping[0]["merged_into"])


class TestCommandLine(Base):
    def test_container_argv(self):
        self.run_with((0, ZERO, "", False), timeout_s=90)
        argv, timeout, cname = self.calls[0]
        self.assertEqual(argv[:3], ["docker", "run", "--rm"])
        image = "mythril/myth@sha256:49e11758e359d0b410f648df5bbcba28a52e091a78e4772b5c02b9043666b4ff"
        self.assertIn(image, argv)
        self.assertEqual(argv[argv.index("--network") + 1], "none")
        self.assertIn("--read-only", argv)
        mounts = [argv[i + 1] for i, a in enumerate(argv) if a == "--mount"]
        self.assertEqual(len(mounts), 2)
        self.assertTrue(all(m.endswith(",readonly") for m in mounts))
        self.assertTrue(any(",target=/src," in m for m in mounts))
        self.assertTrue(any("target=/opt/solcx/solc-v0.8.28" in m for m in mounts))
        i = argv.index(image)
        self.assertEqual(argv[i - 2:i], ["--entrypoint", "timeout"])
        self.assertEqual(argv[i + 1:i + 3], ["--kill-after=10", str(M.wall_clock_s(90))])
        tail = argv[i + 3:]
        self.assertEqual(tail[:5], ["myth", "analyze", "/src/Vault.sol", "-o", "json"])
        self.assertEqual(tail[tail.index("--solv") + 1], "0.8.28")
        self.assertEqual(tail[tail.index("--execution-timeout") + 1], "90")
        self.assertEqual(timeout, M.wall_clock_s(90) + M.KILL_GRACE_S)   # host-side kill after the inner one
        self.assertEqual(argv[argv.index("--name") + 1], cname)
        for flag in ("--memory", "--cpus", "--pids-limit", "--cap-drop"):
            self.assertIn(flag, argv)

    def test_staging_holds_only_the_contract(self):
        self.run_with((0, ZERO, "", False))
        self.assertEqual([p.name for p in (self.tmp / "out" / "stage").iterdir()], ["Vault.sol"])

    def test_cli_main(self):
        sl = self.tmp / "slither.json"
        sl.write_text(json.dumps([slither_finding("s-a", 23)]))
        with mock.patch.object(M, "_execute", return_value=(1, OK, "", False)), \
                contextlib.redirect_stdout(io.StringIO()):
            code = M.main(["--contract", str(VAULT), "--solc", "0.8.28", "--timeout-s", "30",
                           "--slither-findings", str(sl), "--source-id", "src-1", "--out", str(self.tmp / "cli")])
        self.assertEqual(code, 0)
        rec = json.loads((self.tmp / "cli" / "record.json").read_text())
        self.assertEqual(rec["merge"]["merged_into_slither"], 1)


if __name__ == "__main__":
    unittest.main()
