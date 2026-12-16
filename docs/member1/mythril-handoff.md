# Bounded Mythril adapter (guide step P2.1): handoff (branch `blockchain/mythril`)

From `main` at `2632fdc`. Code and mocked tests only. **The P4.2 corpus was NOT re-scanned with Mythril**, one real container smoke run on the Vault fixture was made (see "Container smoke run").

## Files
- `auditor/mythril_scan.py`: the adapter and its CLI.
- `auditor/mythril_pins.json`: the image pin. It is kept out of `verification/sandbox.py` so the verifier's trusted set and its lock are not touched.
- `tests/data/test_mythril_scan.py`: 18 tests with a mocked process runner (no Docker, no `myth`).
- `docs/member1/p42-scan-handoff.md`: a link to this file.

## Pin
- Image `mythril/myth`, tag `0.24.8`, OCI index digest `sha256:49e11758e359d0b410f648df5bbcba28a52e091a78e4772b5c02b9043666b4ff` (linux/amd64 manifest `sha256:ca947a2a79204667ae2ae93ea6aaaca0cea669f61bc4db6958e7556ea263bd80`).
- Resolved on 2026-12-16 from the registry (`registry-1.docker.io/v2/mythril/myth/manifests/0.24.8`, `docker-content-digest` header); the Docker Hub tag listing gives the same digest for `0.24.8` and `latest`.
- The adapter runs the image by digest: `mythril/myth@sha256:49e1...`.

## What it does
- **Container mode** (default): `docker run --rm` of the pinned image with `--network none`, `--read-only` root fs, tmpfs `/tmp`, `--cap-drop ALL`, `no-new-privileges`, user 1000, memory 4g (no swap), 2 CPUs, 512 pids.
  - The contract is copied into a fresh `stage/` directory, which is the only host directory mounted (read-only, at `/src`).
  - The pinned linux solc for `--solc X` (`verification/solc_pins.json`, `verification.toolchain.solc_linux`) is mounted read-only at `/opt/solcx/solc-vX` with `SOLCX_BINARY_PATH=/opt/solcx`, and `--solv X` is passed, so Mythril should use that binary and not download one (to be confirmed by the smoke run).
- **Host mode**: `myth` from PATH with `--solv X`. Solc then comes from Mythril's own py-solc-x resolution; this is recorded in `record.json` (`solc_resolution`).
- **Time budget, separate from Slither's**: `--execution-timeout N` (default 120), `--create-timeout min(N, 60)`, `--solver-timeout min(N, 10) s`, `-t 2`. A hard wall clock of N + 120 s is enforced by coreutils `timeout --kill-after=10` inside the container, and the container is removed from the host side 30 s after that (`docker rm -f`).
- **Terminal statuses** (each in `record.json` with `timings`, `exit_code`, `command`):
  - `scanned`: the JSON parsed and `success` is true. `findings_count` can be 0; that is still "scanned".
  - `timeout`: the wall clock fired. `findings_count` stays null: this is never zero findings and never a negative.
  - `build_error`: Mythril reports a solc error (`Solc experienced a fatal error`, ParserError, TypeError, etc.).
  - `tool_error`: a crash, an early kill (exit 137, for example the memory limit), unparsable output, `success: false` for a non-compile reason, or malformed issue records.
  - `unsupported`: the solc version is not pinned or not fetched, or there is no `myth` for host mode.
  - `environment_error`: the Docker engine does not answer.
  - Mythril exits 0 even on its own errors and 1 when it finds issues, so the exit code is not used to decide the status; the JSON is.
- **Findings** (`findings.jsonl`, schema `0.1.0-proposal`, each validated):
  - The id comes from `auditor.finding_records.identity("finding", ...)`, the same function as the Slither path. It is computed over a semantic observation (SWC id, title, contract, function, severity, address, line, code, description) that leaves out solver-chosen values (`tx_sequence`, gas). The same output parsed again, or a rerun whose solver picked other transaction values, gives the same ids.
  - Category: `SWC-<id>`, the same category space as the Slither path (`auditor.schema.swc_for`); without an SWC id, `mythril:<title>`.
  - Scanner entry: `{"name": "mythril", "version": "0.24.8", "rule_id": "SWC-107", "raw_record_ref": "raw/mythril-<sha256>.json#/issues/<i>"}`. The raw stdout is kept under `raw/`.
  - Default `source_id` / `build_id`: content-hash identities (file path, sha256, size; solc version). Pass `--source-id` / `--build-id` (and `--source-path`) to align with existing Slither records.
- **Merge with Slither** (`--slither-findings`, a JSON list or JSONL of Finding records):
  - Key: (source_id, location.path, start_line, category).
  - On a match, the Slither record keeps its finding_id and build_id and gains the Mythril scanner entry (the schema's scanner list holds both observations). Otherwise the Mythril finding is kept separate.
  - A different source_id never merges (no join by file name), and a finding without a line never merges.
  - Outputs: `merged-findings.jsonl`, `merge-map.json` (each Mythril id, where it went, the candidate Slither ids), and counts in `record.json` under `merge`.

## Commands
```bash
# from the repository root, venv python
python -m auditor.mythril_scan --contract verification/fixtures/Vault.sol --solc 0.8.28 --timeout-s 60 --mode container --out artifacts/mythril-smoke/scanner
python -m unittest tests.data.test_mythril_scan -v
python -m unittest discover -s tests/data
```
Exit code: 0 when the status is `scanned`, 2 otherwise.

## Tests (real output, 2026-12-16)
`python -m unittest tests.data.test_mythril_scan -v`:
```
test_cli_main ... ok
test_container_argv ... ok
test_staging_holds_only_the_contract ... ok
test_parse_is_deterministic ... ok
test_stable_ids_on_repeated_parse ... ok
test_merge_same_key_and_keep_others ... ok
test_no_line_never_merges ... ok
test_build_error ... ok
test_docker_down_is_environment_error ... ok
test_findings_scanned_and_schema_valid ... ok
test_host_mode_without_myth_is_unsupported ... ok
test_in_container_timeout_after_wall ... ok
test_malformed_output_is_tool_error ... ok
test_oom_kill_is_tool_error ... ok
test_timeout_is_not_zero_findings ... ok
test_unpinned_solc_is_unsupported ... ok
test_unsuccessful_analysis_is_tool_error ... ok
test_zero_findings_is_scanned_with_count_zero ... ok
----------------------------------------------------------------------
Ran 18 tests in 0.229s
OK
```
`python -m unittest discover -s tests/data`: `Ran 190 tests in 15.897s`, `OK (skipped=1)` (the skip is the SmartBugs class without local pilot data, as before).

The Mythril documents in the tests are hand-written in the shape of Mythril 0.24.8 `-o json` (`mythril/analysis/report.py` `Issue.as_dict` / `Report.as_json`, `interfaces/cli.py` `exit_with_error`). They are not recorded tool output.

## Container smoke run
To be filled in by the lead after running, with Docker Desktop up:
```bash
docker pull mythril/myth@sha256:49e11758e359d0b410f648df5bbcba28a52e091a78e4772b5c02b9043666b4ff
python -m auditor.mythril_scan --contract verification/fixtures/Vault.sol --solc 0.8.28 --timeout-s 60 --mode container --out artifacts/mythril-smoke/scanner
```
Paste here: the printed status / findings_count / timings, and `record.json` (`status`, `reason`, `exit_code`). Check that `stderr.txt` shows no solc download attempt.

Run 2026-12-16 by Member 1, Docker Desktop 29.10.1, image pulled by digest. Real output:

```
{"status": "scanned", "reason": "", "findings_count": 3, "merge": null,
 "timings": {"mythril_s": 25.828, "total_s": 25.844}}
```

- Findings (all in `Vault.withdraw()`): SWC-107 line 23, SWC-114 line 21, SWC-107 line 21.
- `stderr.txt` is empty (0 bytes): no solc download attempt; the mounted pinned solc 0.8.28 was used.
- ID stability: the same command run again into `artifacts/mythril-smoke2/scanner` gave the identical 3 `finding_id`s.
- Not done: a merge run against live Slither findings (`--slither-findings`), and any corpus-scale run.

## Limitations
- No real Mythril run yet. The parser follows the 0.24.8 source, but real output may differ in details (for example extra log lines on stdout). The parser accepts a whole-stdout JSON document or the last line that is one.
- The solc mount relies on py-solc-x finding `/opt/solcx/solc-vX` through `SOLCX_BINARY_PATH` and not downloading. If the smoke run shows otherwise, it ends as `tool_error` (with network none it cannot download); then fall back to `SOLC=/opt/solc/solc` without `--solv`, which Mythril uses only when the source has no pragma.
- Mythril compiles with its own solc call (default settings, no EVM version or optimizer from the Slither build), so a Mythril `build_id` is not the Slither build. A merge keeps the Slither build_id; the Mythril id is in `merge-map.json`.
- Merge on an exact start line: Slither anchors are often a whole function span (start_line = the function's first line), while Mythril gives a statement line, so exact matches may be rare. The counts in `record.json` say how many merged.
- `--execution-timeout` ends the symbolic search early and Mythril still reports `success: true`. A `scanned` result is a bounded search, and zero findings is never a negative.
- Host mode on Windows has no in-process `timeout` wrapper; the Python-side timeout kills only the direct child.
- One contract per call. No corpus driver; P4.2 results are Slither only.

## Unresolved
- The container smoke run (above) still needs to be made by the lead.

## Next
1. The lead's container smoke run on `Vault.sol`; fix the solc mount if needed.
2. A pilot-subset run (for example the 23 case sources) to fill the P2.1 row in `docs/status.md`.
