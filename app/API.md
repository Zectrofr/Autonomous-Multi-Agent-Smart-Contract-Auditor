# AMASCA Console API

Start: `python -m app.serve [--port 8765] [--no-browser] [--rebuild]` (http://127.0.0.1:8765).
Dependencies: `uv pip install --python .venv\Scripts\python.exe -r app/requirements-app.txt`.
Tests: `.venv\Scripts\python -m unittest discover -s tests/app -v`.

All responses are JSON unless noted. Object responses carry `sources` (paths read) and `missing` (paths or
`path#key` that were absent). A value that is not in a file is `null` and its path is in `missing`; no number is
filled in. A finding or attempt without a verdict (not tested, not testable, unsupported, timed out, failed,
unknown) keeps `verdict: null`; it is never reported as a negative. UNCONFIRMED means no violation was
established within the budget, not that the code is safe. Model scores rank findings; they are not verdicts.

Environment overrides: `AMASCA_CONSOLE_REPO` (repo with verification/cases, docs/demo), `AMASCA_CONSOLE_ARTIFACTS`
(artifacts root), `AMASCA_CONSOLE_CORPUS` (corpus root, default `<repo>/../corpus`), `AMASCA_CONSOLE_STUB=1`
(stub pipeline in the run child, tests and `e2e/edge-cases.mjs` only), `AMASCA_CONSOLE_STUB_DELAY` (seconds per stub
stage), `AMASCA_ISOLATION` (passed through to the pipeline, default auto).

Stub pipeline (`app/api/stub_stages.py`, never a real result; runs carry `stub: true`): two fixed findings; a source
with unbalanced braces is reported like a compile failure (scan `scanner_status: failed`, no findings, every later
stage skipped and shown as unknown); a source without any `function` gives zero findings (scanner finished).

Active-run lock: `artifacts/console-active-run.json` `{run_id, pid, create_time, started_at, stub}` is written when a
non-stub run starts and removed by the run child when it ends (and after a cancel). On server start-up, and whenever
the guard is checked, a lock whose process is gone (or whose pid now belongs to another process) is cleared and the
run gets `artifacts/<run_id>/console-interrupted.json` `{run_id, pid, started_at, detected_at, unfinished[], message}`
(a new file; the run's recorded files are not changed). A live lock keeps the one-run guard (409) and Cancel working
after a server restart.

| Method | Path | Returns / source files |
|---|---|---|
| GET | `/api/health` | `{ok, version, repo_head, repo_ref, artifacts_root}` (HEAD read from `.git`) |
| GET | `/api/overview` | `kpis{inventory, scan_set, scanned, findings, validated_cases, cases_total, qualifies_now, verifier_positives, latest_snapshot, promoted{C1,C2:{model_id, curated_pr_auc{mean,ci95}}}}`, `case_status_counts`, `recent_runs` (5 newest), `latest_run{run_id, written_at, findings, attempts, tries, verdicts, registry{ok, records, checked_at, source}}` (newest run with a report not started with the stub pipeline; attempts / verdicts counted from report rows with a job; registry from `report/registry-verify.json`, else `report/verification.json`, else the evidence stage; null when there is no such run). inventory = `corpus/index_stats.json` unique_raw_sha256_total; scan_set / scanned / findings = `artifacts/p42a-funnel/funnel.json` total; validated_cases = case.json files with AUTO_VALIDATED or REVIEWED (counted); verifier_positives = POSITIVE of the highest `artifacts/labels/v*/manifest.json`; promoted = latest promoted entry per kind in `artifacts/models/registry.json`, curated = its `test_curated` pool |
| GET | `/api/dataset` | `funnel{raw_unique, inventory, scan_set, compiled, scanned, sources_with_findings, findings, scan_set_without_result, results}`, `by_split`, `by_solc`, `statuses`, `index_stats`, `sources_list[{name, repo, revision, url, licence, download_date, status, reason, count, raw_files_read, unique_raw}]` (corpus provenance.json) |
| GET | `/api/models` | `entries[]` (registry, `pr_auc` per pool), `promoted{C1,C2}`, `comparison[{arm, model_id, pool, mean, ci95, n_seeds, source}]` with arms C1 XGBoost / C2 GNN (registry) and severity / random baseline (models manifest of the promoted C1 run, same setting), pools curated_test / test / validation; `rules` |
| GET | `/api/models/available` | provider choices and default model from `pipeline.run`, models seen in past run reports; `availability: null` (not checked) |
| GET | `/api/verification` | `cases[{case_id, class, review_status, reviewer, faulty, patched (reference trigger outcome from verification/cases/manifest.json), auto_validation{qualifies, failed, failed_detail (reason per failed criterion copied from auto_validation.json: stale recipe hash, no job in the seed runs), policy, checked_at, seed_runs, case_manifest_run}, review_note, review_checked, rerun{faulty[], patched[]} (this case's attempts in the newest reference re-run, `{target, verdict, execution_status, reason_code, attempt_id}`; null when the case is not in it), variants{total, pinned}}]`, `kpis{validated_cases, cases_total, qualifies_now, variants_total, variants_pinned}` (one computation, also used by /api/overview), `reference_rerun{run_id, policy, path, written_at (file time), totals}` (newest `artifacts/auto-val-*/auto_validation/rerun.json` by modification time), `status_counts`, `case_manifest{run_id, written_at, path}` (the run that recorded the reference trigger outcomes, before review), `snapshots[{version, built_at, by_label_value, by_split, attempt_outcomes, current, latest}]`, `generated{selection, batch{status_counts, entries}}` (newest gen-sel-* / gen-batch-*) |
| GET | `/api/runs` | list, newest first: `{run_id, written_at, contract_path, contract_sha256, model, provider, verdict_counts{CONFIRMED, UNCONFIRMED, VERIFIED_NEGATIVE_SCOPE, no_verdict}, stage_ms_total, has_report, console, findings, stage_status, stub, interrupted}` (`stub`: from `console-request.json`; null for runs not started from the console; `interrupted`: `console-interrupted.json` exists) for every `artifacts/<run>/report.json` with rows, plus console runs still in progress |
| GET | `/api/runs/{run_id}` | `{run_id, report (report.json as is, null while absent), has_report, stub, stages[{stage, status, ms, started_at, offset_ms, note, error, detail}]}` |
| GET | `/api/runs/{run_id}/report.md` | `text/markdown`: the run's `report.md` as written; 404 when absent (not available) |
| GET | `/api/runs/{run_id}/evidence.zip` | `application/zip`: the run directory as written (report, jobs, agent tries, verifier evidence, registry); files over 20 MB are listed in `ZIP_SKIPPED.txt` instead |
| GET | `/api/runs/{run_id}/source` | `{path, text, solc, sha256, findings[{finding_id, category, check, scanner, function, contract, lines[start,end]}]}` (only .sol files inside the repo or artifacts root are read) |
| GET | `/api/runs/{run_id}/attempts` | `attempts[{job_id, try, attempt_id, verdict, execution_status, reason_code, label, feedback, ms, verifier_ms, tokens, oracle_id, manifest_sha256, has_manifest, property_id, proposal_steps[], replays{observation_digests[], digests_match, violated[], evidence_complete[], attribution_ok[]}}]` from jobs/, verification/ and agent/ (`replays` copied from `verification/<attempt>/replay_comparison.json`, null when not recorded) |
| GET | `/api/runs/{run_id}/manifest/{attempt_id}` | the evidence manifest JSON (`verification/<attempt_id>/manifest.json`) |
| GET | `/api/runs/{run_id}/registry` | `records[{record_id, finding_id, block, report_hash, manifest_sha256, target_id, tx, ok, bundle_valid, revoked, superseded_by}]`, raw `commitments`, `verification` (the run's recorded `report/verification.json`), `console_verify` (the last check started from the console, `report/registry-verify.json`, or null) |
| POST | `/api/runs/{run_id}/verify-registry` | runs `python -m agent.report verify --run-id <id> --registry-dir <run>/registry` (foundry on PATH); `{ok, records, problems, output, exit_code, status, command, verified_at, written_to}`. The result is saved to `report/registry-verify.json`; the run's recorded `report/verification.json` (which the command rewrites) is restored byte for byte. `ok: null` when the command produced no result (unknown) |
| POST | `/api/runs/{run_id}/validate-manifest/{attempt_id}` | runs `python -m evidence.validate <attempt_dir>` (read-only); `{ok, problems, output, exit_code, status, command}` |
| GET | `/api/runs/{run_id}/replay` | `{run_id, timing_source, events[]}`; console runs: their recorded console-events.jsonl (plus `interrupted` and `done` from `console-interrupted.json` when the file has no done event); other runs: rebuilt from report.json (stage start = started_at offset, at least the previous stage end; end = start + ms; attempts at their attempt_result.json file time, clamped into the agent stage) |
| GET | `/api/demo-contracts` | `[{id, label, case_id, side, class, review_status, path, sha256, bytes, description, reference_rerun{run_id, in_rerun, targets, counts, target_names} (this fixture in the newest reference re-run, same file as /api/verification; null when no re-run exists), earlier_run{run_id, verdict, execution_status, reason_code} (case manifest run, before review), expected_note}]`: faulty and patched fixture of every AUTO_VALIDATED / REVIEWED case, plus `docs/demo/*.sol` |
| POST | `/api/audit` | body `{contract_id \| source_text, filename?, top_k (1-50, default 5), model?, provider (default ollama)}` -> `{run_id, pid, contract_path, stub}`. 409 `{error, active_run_id}` while a non-stub run is still running (started by this server, or recorded in the active-run lock with a live process) (one run at a time; stub runs do not block). contract_id must come from `/api/demo-contracts`; pasted source must be a `.sol` name and at most 200 KB, it is written to `artifacts/<run_id>/input/<name>.sol`. Starts `python -m app.api.run_child` in the background (stdout/stderr in `console-child.log`). 400 `{error}` on bad input. Before starting, a real run checks its services: Ollama answers at `OLLAMA_HOST` (default http://localhost:11434) and lists the model (provider ollama), and the Docker engine answers (unless `AMASCA_ISOLATION=host`); if not, 503 `{error, missing[{component, detail}], replay_run_id}` and nothing is started (`replay_run_id`: newest recorded run with a CONFIRMED row, for "Replay a recorded run"). Stub runs skip the check |
| GET | `/api/stage-estimates[?model=]` | `{model, n, runs[], stages{stage:{median_ms, n}}}`: median recorded ms per stage (status ok) over finished console runs with that model, stub runs excluded. An estimate from n past runs, never a measurement; the UI hides it when n < 2 |
| GET | `/api/preflight[?model=]` | `{ollama{ok, detail, model, host}, docker{ok, detail}, foundry{ok, detail}, checked_at, stub, active_run_id}`: the same checks as `POST /api/audit` (Ollama answers and lists the model, default the pipeline default; Docker engine answers unless `AMASCA_ISOLATION=host`) plus foundry (forge and anvil on the PATH the run child gets). `ok: null` = not checked (unknown, shown neutral). `active_run_id`: a non-stub run that is still running (this server's, or a live one from the active-run lock) |
| POST | `/api/audit/{run_id}/cancel` | stops the run child's process tree (`taskkill /T /F` on Windows, process group kill elsewhere), then appends `{type:"cancelled", message, unfinished[]}` and `{type:"done", exit_code:null, cancelled:true}` to `console-events.jsonl`. Stages that had not finished get no status (unknown, never failed or negative). `{run_id, cancelled, unfinished_stages, exit_code}`; `{cancelled:false, reason}` when the run had already ended; 404 when the run is neither this server's nor in the active-run lock. Also stops a run started before a server restart (pid from the lock) |
| GET | `/api/audit/{run_id}/events` | `text/event-stream`; tails `console-events.jsonl` and `verification/*/attempt_result.json` (deduplicated), `: keepalive` comments every 10 s, ends after `done` |
| GET | `/*` | `app/web/dist` (SPA fallback to index.html); a short notice when the frontend is not built |

Run ids: `console-YYYYMMDD-HHMMSS-<slug>`.

## Event schema (live stream and replay)

Every event has `t` (UTC ISO time) and `offset_ms` (from the run start).

- `{type:"stage", stage, status:"running"|"ok"|"skipped"|"failed"|"timeout", ms?, note?, error?, detail?, started_at?}`.
  A skipped stage has no running event. An event with `update: true` repeats a finished stage with the detail the
  runner added after it (e.g. scan finding count, registry verify result).
- `{type:"attempt", job_id, attempt_id, try, verdict, execution_status, reason_code}`; `verdict: null` = no verdict.
- `{type:"error", message}`: the run process failed; the outcome is unknown.
- `{type:"cancelled", message, unfinished[]}`: the run was stopped from the console; the listed stages have no outcome.
- `{type:"interrupted", message, unfinished[]}`: the run process was gone without a done event (for example the server
  restarted); synthesised from `console-interrupted.json`, the listed stages have no outcome (unknown).
- `{type:"done", run_id, exit_code, cancelled?, interrupted?}`: last event (0 = every stage ok or skipped; null after a
  cancel or an interruption).
- Stage `detail` may carry `scanner_status` and `scanner_error` for the scan stage (`failed` / `timeout`: the scanner
  did not finish, its findings are unknown).
