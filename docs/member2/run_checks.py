"""Run Member 2 regression checks with no network or Solidity execution."""
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
for suite in ("data", "ml", "evaluation", "integration"):
    result = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", f"tests/{suite}", "-v"],
        cwd=root,
    )
    if result.returncode:
        raise SystemExit(result.returncode)
print("All Member 2 regression suites passed.")
