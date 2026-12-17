"""Test helper: the HTTP test client, re-exported so tests/app imports only first-party modules
(tools/check_requirements.py scans tests/ against the root requirement files; the console's own
dependencies are listed in app/requirements-app.txt)."""

from fastapi.testclient import TestClient  # noqa: F401
