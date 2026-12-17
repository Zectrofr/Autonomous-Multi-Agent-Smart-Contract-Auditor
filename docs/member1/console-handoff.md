# AMASCA Console handoff (P8.1, 2026-12-17)

Owner: Member 1. Code in `app/` (API in `app/api/`, web frontend in `app/web/`), tests in `tests/app/`.
API reference: [app/API.md](../../app/API.md). Design system: [app/web/DESIGN.md](../../app/web/DESIGN.md).

## Summary

The AMASCA Console is a local web application over the real pipeline outputs. It lets a user pick or paste a
contract, start a pipeline run (scan -> rank -> check sequence -> verify -> registry), follow the stages live,
read the ranked findings with their verdict / reason, inspect attempts and evidence manifests, replay a recorded
run, and re-run registry verification and the independent manifest validation from the browser. Six pages:
Overview, Audit, Dataset, Models, Verification, Runs and evidence (with a run detail view). Every figure on
every page is read through the API from files under `artifacts/`, the corpus and `verification/cases`; nothing
is hard-coded.

## How to start

```
python -m app.serve
```

- Builds `app/web` when `app/web/dist` is missing or older than `app/web/src`, then serves the API and the
  frontend on http://127.0.0.1:8765 and opens the browser.
- Flags: `--port <n>` (default 8765), `--no-browser`, `--rebuild` (force a frontend build).
- Without Node.js the API still starts and `/` shows a short notice.

Prerequisites:

- `.venv` (Python 3.11) with `app/requirements-app.txt`:
  `uv pip install --python .venv\Scripts\python.exe -r app/requirements-app.txt`.
- Node LTS for the frontend build (tested with Node 24.18.0 / npm 11.16.0).
- For real runs from the Audit page: Docker Desktop running, Ollama with `qwen2.5-coder:14b`, foundry on PATH
  (`~/.foundry/bin`), and `python -m verification.lock --check` printing `LOCK OK`.
- Fully offline: fonts are bundled (`@fontsource-variable/inter`, `@fontsource/jetbrains-mono`), Shiki runs
  locally; the page makes no external requests.

## Architecture

- **API (`app/api`, FastAPI).** Read-only endpoints over real outputs (`/api/overview`, `/api/dataset`,
  `/api/models`, `/api/verification`, `/api/runs`, `/api/runs/{run_id}/...`). Each object response carries
  `sources` (paths read) and `missing` (paths absent); a value not in a file is `null`, never a filled-in number.
- **Live runs.** `POST /api/audit` starts a separate child process `python -m app.api.run_child`, which runs the
  pipeline and writes `artifacts/<run_id>/console-events.jsonl` (run ids `console-YYYYMMDD-HHMMSS-<slug>`).
  `GET /api/audit/{run_id}/events` tails that file (and `verification/*/attempt_result.json`) and streams it over
  SSE. The server process never runs the pipeline itself.
- **Replay.** `GET /api/runs/{run_id}/replay` returns the recorded `console-events.jsonl` for console runs; for
  other runs it reconstructs the events from the recorded stage start times and durations in `report.json`.
- **Verify registry.** `POST /api/runs/{run_id}/verify-registry` runs `python -m agent.report verify` for that
  run and rewrites `report/verification.json` in that run directory.
- **Validate manifest.** `POST /api/runs/{run_id}/validate-manifest/{attempt_id}` runs the independent
  validation (`python -m evidence.validate <attempt_dir>`, read-only).
- **Web (`app/web`).** React + TypeScript + Vite, Tailwind, shadcn/ui, Recharts, Framer Motion, Shiki. Built to
  `app/web/dist` and served by the API with an SPA fallback.

## Page guide

Screenshots below are 1920x1080 viewport shots. Each page also exists at 1366x768, and both sizes have a
full-page version (`-full`), in [console-screens/](console-screens/).

### Overview

Pipeline status from the recorded artifacts: KPIs (raw unique sources, scan set, scanned, findings, validated
cases, verifier positives with snapshot, promoted C1 / C2 with curated test PR-AUC), a "How the pipeline works"
diagram (Scan, Rank, Check sequence, Verify, Registry, Learn) with the figure under each step, and the five
newest runs. Data: `/api/overview` (corpus `index_stats.json`, `artifacts/p42a-funnel/funnel.json`, case.json
files, the highest `artifacts/labels/v*/manifest.json`, `artifacts/models/registry.json`, run reports).

![Overview](console-screens/01-overview-1920.png)

### Audit

Choose a contract (validated case fixtures and `docs/demo/*.sol` from `/api/demo-contracts`, or pasted source),
pick model and top-k, and start a run. The stage timeline and the agent attempts update live over SSE; the
finished run shows the ranked findings and outcome card. A recorded run can be replayed with its original
timings, under a "Replay of <run_id>" banner. Data: `/api/demo-contracts`, `/api/models/available`,
`POST /api/audit`, `/api/audit/{run_id}/events`, `/api/runs/{run_id}/replay`.

![Audit, idle](console-screens/02-audit-idle-1920.png)

Replay of a recorded run, finished:

![Audit, replay finished](console-screens/03-audit-replay-finished-1920.png)

Real run, finished:

![Audit, real run finished](console-screens/04-audit-real-run-finished-1920.png)

Live run (1920 only): scan running, agent running, finished.

![Audit, live scan running](console-screens/11-audit-live-scan-running-1920.png)
![Audit, live agent running](console-screens/12-audit-live-agent-running-1920.png)
![Audit, live finished](console-screens/13-audit-live-finished-1920.png)

### Dataset

Corpus inventory, scan funnel, train / validation / test split, compiler versions (solc major.minor, unknown
shown separately, not excluded), scan statuses (sources that did not compile or scan are unknown, not negative)
and source provenance. Data: `/api/dataset` (`artifacts/p42a-funnel/funnel.json`, corpus `index_stats.json` and
`provenance.json`).

![Dataset](console-screens/05-dataset-1920.png)

### Models

Curated test pool PR-AUC (seed mean, 95% interval) for C1 XGBoost and C2 GNN against the severity and random
baselines in the same setting, validation against test per arm, the label snapshot in use against the newest
built, promotion rules and promotion history. Data: `/api/models` (`artifacts/models/registry.json` and the
models manifest of the promoted C1 run).

![Models](console-screens/06-models-1920.png)

### Verification

Reference cases with their faulty / patched fixtures, review status, reference-trigger outcomes, automated
validation criteria and pinned paired variants; label snapshots (UNLABELED is unknown, not negative); the newest
generated-recipe selection and batch. Data: `/api/verification` (`verification/cases/*/case.json`,
`verification/cases/manifest.json`, `auto_validation.json`, `artifacts/labels/v*/manifest.json`, newest
`gen-sel-*` / `gen-batch-*`).

![Verification](console-screens/07-verification-1920.png)

### Runs and evidence

Every `artifacts/<run_id>/report.json` with rows, newest first, with outcome counts per verdict (unknown covers
not tested, not testable, failed and timed-out findings). The run detail view shows run context, stages, ranked
findings and outcomes (model score labelled as a ranking prediction), source with highlighted finding lines,
attempts with the proposed check sequence and evidence manifest (with "Validate manifest"), registry records
(with "Verify registry"), the run's `report.md` in a dialog, and "Download evidence" (a zip of the run directory). Data: `/api/runs`, `/api/runs/{run_id}`,
`/source`, `/attempts`, `/manifest/{attempt_id}`, `/registry`, `/report.md`, `/evidence.zip`, and the two POST endpoints.

![Runs](console-screens/08-runs-1920.png)

![Run detail](console-screens/09-run-detail-1920.png)

![Run report dialog](console-screens/10-run-report-dialog-1920.png)

Registry verified from the UI (real run below):

![Run detail, registry verified](console-screens/14-run-detail-registry-verified-1920.png)

## Integrity

- Every figure is read through the API; a missing input shows "not available", never 0, "-" or a negative.
- Untested, not testable and failed (also timed-out) findings are shown as unknown in amber, never green, never
  safe. There is no green and no "safe" colour.
- UNCONFIRMED is shown as "No violation established", in a neutral style, never green; UNCONFIRMED /
  EVIDENCE_INCOMPLETE is shown as "Unconfirmed: evidence incomplete".
- The model score is a ranking prediction, never a verdict, and is never rendered as a verdict badge.
- A replay shows a "Replay of <run_id>" banner, so a replay is never mistaken for a live run. Runs started with
  the stub pipeline (`AMASCA_CONSOLE_STUB=1`, tests only) carry a notice that their outcomes are not real results.

## Verification of this work (real outputs)

API tests (stubbed pipeline, no Docker):

```
.venv\Scripts\python -m unittest discover -s tests/app
Ran 24 tests
OK
```

Frontend:

```
npm run typecheck   -> no errors
npm run build       -> ✓ built in 1.25s
```

Real run from the Audit page (driven by the screenshot script at 1920x1080):

- Run id `console-20261217-222336-sb-multiowned-fa`, sb-multiowned faulty fixture, ollama
  `qwen2.5-coder:14b`, top-k 5.
- Rank 1 `case:access-control:sb-multiowned:faulty` (model score 0.741): CONFIRMED /
  PROPERTY_VIOLATION_REPLAYED, attempt `job-001-sb-multiowned.faulty.t1`. Ranks 2-5: not testable
  (UNSUPPORTED_TARGET, no verdict).
- Stage ms: source 47, scan 12,108, features 3, rank 3,214, select 7, warmup 18,272, agent 52,532, evidence
  8,128, export 62, report 9 (total 94,382 ms).
- 1 LLM call, 1,308 prompt + 256 completion tokens, 1 try, verifier 15,555 ms.
- Registry verify from the UI: ok true, exit 0, 1 record, bundle_valid true, revoked false.

Real-data values shown on Overview (smoke check):

- Raw unique sources 811,713 (776,201 after normalisation); scan set 100,000; scanned 94,875; findings 4,054,554.
- 6 of 23 cases AUTO_VALIDATED; 15 verifier positives (snapshot v5).
- Promoted C1 `p5-retrain-v3/unmatched_as_0` curated test PR-AUC 0.720 (95% CI 0.566 to 0.880); C2 0.742
  (0.640 to 0.841); severity baseline 0.281, random 0.060 on the same pool.

Screenshots: 42 files in [console-screens/](console-screens/). Regenerate with the console running:

```
cd app/web && node e2e/screens.mjs --run <run_id>
```

- Pages 01-09 at 1920 and 1366, each as viewport shot and `-full`:
  `01-overview`, `02-audit-idle`, `03-audit-replay-finished`, `04-audit-real-run-finished`, `05-dataset`,
  `06-models`, `07-verification`, `08-runs`, `09-run-detail` (`<name>-1920.png`, `<name>-1920-full.png`,
  `<name>-1366.png`, `<name>-1366-full.png`).
- `10-run-report-dialog-1920.png`, `10-run-report-dialog-1366.png`.
- From the real run, 1920 only: `11-audit-live-scan-running-1920.png`, `12-audit-live-agent-running-1920.png`,
  `13-audit-live-finished-1920.png`, `14-run-detail-registry-verified-1920.png`.

Review loop: 3 rounds over the screenshots. Defects fixed: clipped pipeline values, table overflow at 1366,
inconsistent PR-AUC decimals, mislabelled UNCONFIRMED / EVIDENCE_INCOMPLETE (now "Unconfirmed: evidence
incomplete"), replay of console runs without attempts, plural "1 records".

PRs: #57 (API), #58 (web), and this docs / QA PR.

## Limitations

- At 1366 the long ranker id breaks mid-word in the outcome card.
- When the selected finding has no line range (case-seed row), the source view still highlights other findings'
  lines.
- Provenance URLs are shortened on the Dataset page (full URL on hover).
- Live-run shots 11-13 exist at 1920 only.
- "Verify registry" rewrites `report/verification.json` in the run directory.
- fastapi / uvicorn / httpx are only in `app/requirements-app.txt`; `tools/check_requirements.py` does not scan
  `app/`, and the root `requirements.txt` is a shared file.
- The case reference-trigger outcomes shown on the Verification page come from manifest run `p6-cases-20261208`,
  recorded before review.

## Next step

- Member 2 review of the console.
- Add `app/requirements-app.txt` to the requirement check (shared file, joint decision).
- Joint review of the console by Member 2.
- Four-arm results page once P6.2 / P7.2 exist.
