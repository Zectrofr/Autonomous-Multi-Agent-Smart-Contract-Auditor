"""Console start-up (app.serve): build isolation and no silent exit on a console control event."""

import os
import subprocess
import sys
import types
import unittest
from unittest import mock

from app import serve


class ServeStartupTest(unittest.TestCase):
    def test_build_runs_isolated(self):
        kw = serve._build_kwargs()
        self.assertIs(kw["stdin"], subprocess.DEVNULL)
        if os.name == "nt":
            self.assertTrue(kw["creationflags"] & subprocess.CREATE_NEW_PROCESS_GROUP)
        else:
            self.assertTrue(kw["start_new_session"])

    def test_build_passes_isolation_to_npm(self):
        calls = []
        with mock.patch.object(serve.shutil, "which", return_value="npm"), \
                mock.patch.object(serve, "_npm", return_value="npm"), \
                mock.patch.object(serve.subprocess, "call", side_effect=lambda *a, **k: calls.append(k) or 0):
            self.assertTrue(serve.build_frontend())
        self.assertTrue(calls)
        for k in calls:
            self.assertIs(k["stdin"], subprocess.DEVNULL)

    def test_control_event_is_reported_not_silent(self):
        fake = types.SimpleNamespace(run=mock.Mock(side_effect=KeyboardInterrupt))
        with mock.patch.dict(sys.modules, {"uvicorn": fake}), \
                mock.patch.object(serve, "needs_build", return_value=False), \
                mock.patch("builtins.print") as pr:
            rc = serve.main(["--no-browser", "--port", "8799"])
        self.assertEqual(rc, 130)
        self.assertTrue(any("console control event" in str(c) for c in pr.call_args_list))


if __name__ == "__main__":
    unittest.main()
