"""P4.2 scan driver: resume skips recorded sources, a stop mid-run plus restart gives no duplicates,
a torn last line is cut, extra scan-set files extend the work list, a dying worker process is isolated and
recorded as worker_crash while the pool is rebuilt, and the supervisor restart policy."""
import gzip
import json
import os
import sys
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path

from data import p4_scan as S

FIELDS = ["source_id", "normalised_sha256", "raw_sha256", "family_id", "split"]


def fake_scan(item):
    """Stand-in worker (module level so worker processes can import it)."""
    time.sleep(0.01)
    sid = item["source_id"]
    st = "scanned" if int(sid[-2:]) % 3 else "compile_failed"
    return {"source_id": sid, "normalised_sha256": item["normalised_sha256"], "status": st,
            "findings_count": 2 if st == "scanned" else None, "findings": []}


CRASH_ID = "src-0000000000000007"


def crashing_scan(item):
    """Stand-in worker that kills its own process (no exception, no result) on CRASH_ID."""
    if item["source_id"] == CRASH_ID:
        os._exit(3)
    return fake_scan(item)


def own_priority(_):
    import psutil
    return int(psutil.Process().nice())


def write_scan_set(path: Path, ids):
    rows = [[i, "n" + i, "r" + i, "fam-" + i, "train"] for i in ids]
    path.write_bytes(gzip.compress(json.dumps({"fields": FIELDS, "rows": rows}).encode()))


class CorpusCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.out, self.corpus = d / "scan", d / "corpus"
        self.corpus.mkdir()
        self.ids = [f"src-{i:016d}" for i in range(50)]
        with open(self.corpus / "index.jsonl", "w", encoding="utf-8") as fh:
            for i in self.ids + [f"src-{i:016d}" for i in range(50, 60)]:
                fh.write(json.dumps({"source_id": i, "normalised_sha256": "n" + i, "raw_paths": ["x"],
                                     "pragma": None, "solc_major": "0.8", "import_status": "none",
                                     "preprocessing": None}) + "\n")
        self.ss = d / "set.json.gz"
        write_scan_set(self.ss, self.ids)

    def tearDown(self):
        self.tmp.cleanup()

    def lines(self):
        return [json.loads(x) for x in (self.out / "results.jsonl").read_text(encoding="utf-8").splitlines()]


class Resume(CorpusCase):
    def test_stop_midway_then_restart_no_duplicates(self):
        first = S.run(self.out, self.corpus, [self.ss], workers=4, chunk=10, scan_fn=fake_scan, stop_after=20)
        self.assertTrue(first["stopped"])
        n1 = len(self.lines())
        self.assertGreaterEqual(n1, 20)
        self.assertLess(n1, 50)
        second = S.run(self.out, self.corpus, [self.ss], workers=4, chunk=10, scan_fn=fake_scan)
        self.assertFalse(second["stopped"])
        self.assertEqual(second["session_done"], 50 - n1)
        ids = [r["source_id"] for r in self.lines()]
        self.assertEqual(len(ids), 50)
        self.assertEqual(set(ids), set(self.ids))
        self.assertEqual(max(Counter(ids).values()), 1)
        third = S.run(self.out, self.corpus, [self.ss], workers=4, chunk=10, scan_fn=fake_scan)
        self.assertEqual(third["session_done"], 0)
        prog = (self.out / "progress.log").read_text(encoding="utf-8")
        self.assertIn("done 50/50", prog)
        self.assertIn("ETA", prog)

    def test_torn_last_line_is_cut_and_redone(self):
        S.run(self.out, self.corpus, [self.ss], workers=2, chunk=10, scan_fn=fake_scan, stop_after=5)
        res = self.out / "results.jsonl"
        res.write_bytes(res.read_bytes() + b'{"source_id": "src-00000000000000')
        done, _, _ = S.load_done(res)
        self.assertTrue(res.read_bytes().endswith(b"\n"))
        S.run(self.out, self.corpus, [self.ss], workers=2, chunk=10, scan_fn=fake_scan)
        ids = [r["source_id"] for r in self.lines()]
        self.assertEqual(sorted(ids), sorted(self.ids))

    def test_extra_scan_set_extends_work(self):
        S.run(self.out, self.corpus, [self.ss], workers=2, chunk=25, scan_fn=fake_scan)
        more = Path(self.tmp.name) / "more.json.gz"
        write_scan_set(more, self.ids[:5] + [f"src-{i:016d}" for i in range(50, 60)])
        res = S.run(self.out, self.corpus, [self.ss, more], workers=2, chunk=25, scan_fn=fake_scan)
        self.assertEqual((res["total"], res["session_done"]), (60, 10))
        ids = [r["source_id"] for r in self.lines()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 60)

    def test_stop_file(self):
        self.out.mkdir(parents=True)
        S.main(["stop", "--out", str(self.out)])
        self.assertTrue((self.out / "STOP").exists())
        # a new run clears an old STOP request at start
        res = S.run(self.out, self.corpus, [self.ss], workers=2, chunk=25, scan_fn=fake_scan)
        self.assertEqual(res["done"], 50)


class SelfHealing(CorpusCase):
    def test_worker_death_rebuilds_pool_and_isolates_culprit(self):
        res = S.run(self.out, self.corpus, [self.ss], workers=4, chunk=20, scan_fn=crashing_scan)
        rows = self.lines()
        ids = [r["source_id"] for r in rows]
        self.assertEqual(len(ids), 50)
        self.assertEqual(set(ids), set(self.ids))
        self.assertEqual(max(Counter(ids).values()), 1)
        by_id = {r["source_id"]: r for r in rows}
        self.assertEqual(by_id[CRASH_ID]["status"], "worker_crash")
        self.assertEqual(by_id[CRASH_ID]["crashes"], 2)
        self.assertIsNone(by_id[CRASH_ID]["findings_count"])
        others = [r for r in rows if r["source_id"] != CRASH_ID]
        self.assertTrue(all(r["status"] in ("scanned", "compile_failed") for r in others))
        self.assertGreaterEqual(res["pool_rebuilds"], 1)
        self.assertEqual(res["statuses"]["worker_crash"], 1)
        prog = (self.out / "progress.log").read_text(encoding="utf-8")
        self.assertIn("POOL REBUILD 1", prog)
        self.assertEqual(prog.count(f"ISOLATED worker died on {CRASH_ID}"), 2)
        self.assertIn("END done 50/50", prog)
        # resume: nothing left, the worker_crash line is not redone
        again = S.run(self.out, self.corpus, [self.ss], workers=4, chunk=20, scan_fn=crashing_scan)
        self.assertEqual((again["session_done"], again["pool_rebuilds"]), (0, 0))


class WorkerGuard(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows priority classes")
    def test_worker_runs_below_normal(self):
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(1, initializer=S._worker_guard) as pool:
            self.assertEqual(pool.submit(own_priority, None).result(), 0x00004000)


class Supervisor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.count = self.out / "launches.txt"

    def tearDown(self):
        self.tmp.cleanup()

    def cmd(self, code):
        return [sys.executable, "-c",
                f"open({str(self.count)!r}, 'a').write('x'); raise SystemExit({code})"]

    def test_non_zero_exit_restarts_up_to_limit(self):
        rc = S.supervise(self.cmd(3), self.out, max_restarts=3, delay=0, guard=False)
        self.assertEqual(rc, 3)
        self.assertEqual(self.count.read_text(), "xxxx")
        prog = (self.out / "progress.log").read_text(encoding="utf-8")
        for k in (1, 2, 3):
            self.assertIn(f"SUPERVISOR RESTART {k}/3 after exit code 3", prog)
        self.assertIn("SUPERVISOR GIVE UP", prog)
        self.assertFalse((self.out / "supervisor.pid").exists())

    def test_clean_exit_is_not_restarted(self):
        self.assertEqual(S.supervise(self.cmd(0), self.out, max_restarts=3, delay=0, guard=False), 0)
        self.assertEqual(self.count.read_text(), "x")
        self.assertFalse((self.out / "progress.log").exists())

    def test_stop_request_is_not_restarted(self):
        (self.out / "STOP").write_text("x")
        self.assertEqual(S.supervise(self.cmd(5), self.out, max_restarts=3, delay=0, guard=False), 5)
        self.assertEqual(self.count.read_text(), "x")


class ScheduledTask(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def launch(self, fwd, out):
        self.calls.append(fwd)
        return 0

    def test_launches_when_nothing_runs(self):
        self.assertEqual(S.task_run(["--workers", "4"], self.out, launch=self.launch), 0)
        self.assertEqual(self.calls, [["--workers", "4"]])
        self.assertIn("TASK launch", (self.out / "progress.log").read_text(encoding="utf-8"))

    def test_hold_and_done_block_relaunch(self):
        for flag in ("HOLD", "DONE"):
            (self.out / flag).write_text("x")
            S.task_run([], self.out, launch=self.launch)
            (self.out / flag).unlink()
        self.assertEqual(self.calls, [])

    def test_live_supervisor_blocks_relaunch(self):
        (self.out / "supervisor.pid").write_text(str(os.getpid()))      # this test process is python
        S.task_run([], self.out, launch=self.launch)
        self.assertEqual(self.calls, [])

    def test_stale_pid_file_does_not_block(self):
        (self.out / "runner.pid").write_text("999999999")
        S.task_run([], self.out, launch=self.launch)
        self.assertEqual(len(self.calls), 1)

    def test_stop_writes_hold(self):
        S.main(["stop", "--out", str(self.out)])
        self.assertTrue((self.out / "HOLD").exists() and (self.out / "STOP").exists())


class DoneMarker(CorpusCase):
    def test_complete_run_writes_done(self):
        S.run(self.out, self.corpus, [self.ss], 2, scan_fn=fake_scan, chunk=10)
        self.assertTrue((self.out / "DONE").exists())


if __name__ == "__main__":
    unittest.main()
