# Clean-clone check: checklist for Member 2

Purpose: repeat the P8.2 clean-clone check on a second machine. When it passes there, backlog **B1-7** (validation from
a clean clone or a second machine) can be closed by a joint decision; this file does not close it.

Steps follow [reproduction.md](../reproduction.md); the script automates sections 1, 2, 4, 8 and 13.

## Before

- [ ] Windows 11 (the tested platform; Linux is untested for the verifier, see reproduction.md "Unresolved").
- [ ] Python 3.11 installed (note the path of `python.exe`).
- [ ] Git, and network access to GitHub, PyPI and `binaries.soliditylang.org` (solc downloads, sha256-checked).
- [ ] Foundry 1.8.1 installed (`forge --version` -> `1.8.1`); the code finds it in `AMASCA_FOUNDRY_BIN`, PATH or
      `~/.foundry/bin`.
- [ ] About 5 GB free disk (venv with torch CPU, solc set) and 30-60 min.
- [ ] Ollama is **not** needed (no model). The offline demo runs with `AMASCA_ISOLATION=host`.
- [ ] Docker Desktop running with the pinned images (reproduction.md section 5) for `--suite-isolation auto`. Without
      Docker use `--suite-isolation host`: then 2 tests in `tests/agents` (`test_p5_job_outcome.PendingStopsJob`) are
      expected to fail, because case `sb-unprotected0` needs solc 0.4.15 and the Windows host binary of that version is
      a prerelease build the verifier refuses (ENVIRONMENT_FAILURE). Record that, do not count it as a pass.

## Run

From any checkout of the repository (the script clones a fresh copy into a temp directory and does not touch the
checkout it is started from):

```powershell
$env:AMASCA_PYTHON = "C:\path\to\python3.11\python.exe"
.\scripts\clean_clone_check.ps1 --source https://github.com/Zectrofr/Autonomous-Multi-Agent-Smart-Contract-Auditor.git `
    --branch main --ml --suite-isolation auto --python $env:AMASCA_PYTHON --report-dir $HOME\amasca-clean-clone-report
```

(`python scripts\clean_clone_check.py ...` with the same arguments works too. Add `--keep` to keep the clone.)

## Check the report

`clean-clone-report.md` / `.json` in the report directory; full step logs in `logs/`.

- [ ] `git clone`, `create venv`, `pip install requirements.txt`, `pip install triage/requirements-ml.txt`: PASS.
- [ ] `solc_fetch` PASS and `solc_pins.json unchanged` PASS (on Linux this step is expected to fail: known issue).
- [ ] `verification.lock --check`: PASS (`LOCK OK`). A failure here usually means line endings (CRLF) changed a
      trusted file: record it, do not "fix" it with `lock --write`.
- [ ] Test suites: `tests/integration`, `tests/pipeline`, `tests/blockchain`, `tests/agents`, `tests/data`,
      `tests/evaluation`, `tests/ml`: PASS (skips are allowed; note the counts).
- [ ] Offline demo: `demo clean-demo-faulty` PASS (verdict CONFIRMED), its `evidence.validate` PASS (VALID);
      `demo clean-demo-patched` PASS (verdict UNCONFIRMED), its `evidence.validate` PASS.
- [ ] Compare the counts with [p8.2-handoff.md](p8.2-handoff.md) (development machine run).

## Record

- [ ] Add a short handoff in `docs/member2/` with: machine (CPU, RAM, OS), Python and Foundry versions, the report's
      step table (status, duration) and the tail of any failed step. Never edit a result; a failed or timed-out step is
      recorded as such, not as a pass.
- [ ] Tell Member 1; B1-7 is closed only after both agree.
