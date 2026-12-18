# AMASCA Console handoff (P8.1, 2026-12-17)

Owner: Member 1. Code in `app/` (API in `app/api/`, web frontend in `app/web/`), tests in `tests/app/`.
API reference: [app/API.md](../../app/API.md). Design system: [app/web/DESIGN.md](../../app/web/DESIGN.md).

## Summary

The AMASCA Console is a local web application over the real pipeline outputs. It lets a user pick or paste a
contract, start a pipeline run (scan -> rank -> check sequence -> verify -> registry), follow the stages live,
read the ranked findings with their verdict / reason, inspect attempts and evidence manifests, replay a recorded
run, and re-run registry verification and the independent manifest validation from the browser. Seven pages:
Overview, Audit, Dataset, Models, Verification, Runs and evidence (with a run detail and finding detail view), Help. Every figure on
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
  run. The run's recorded `report/verification.json` is restored byte for byte afterwards; the result of the
  check is saved to `report/registry-verify.json` (with `verified_at`) and shown on the run detail page.
- **Validate manifest.** `POST /api/runs/{run_id}/validate-manifest/{attempt_id}` runs the independent
  validation (`python -m evidence.validate <attempt_dir>`, read-only).
- **Web (`app/web`).** React + TypeScript + Vite, Tailwind, shadcn/ui, Recharts, Framer Motion, Shiki. Built to
  `app/web/dist` and served by the API with an SPA fallback.

## Page guide (final, 2026-12-18)

The console is frozen after the completion pass below. Screenshots are in [console-screens/](console-screens/) at
1920x1080 (`-1920`), 1366x768 (`-1366`), 1280x720 (`-1280`), 1024x768 (`-1024`) and Presentation mode at 1366x768
(`-1366-presentation`), each with a full-page version (`-full`); live shots 11-13 exist at 1920 only.

Verdicts use one label mapping everywhere (`app/web/src/lib/verdicts.ts`): CONFIRMED "Confirmed", UNCONFIRMED "No
violation established", VERIFIED_NEGATIVE_SCOPE "Verified negative (scoped)", no verdict "Not tested (unknown)". The
raw codes stay in the badge tooltip and in detail lines.

### Overview

KPIs (raw unique sources, scan set, scanned, findings, validated cases with how many meet the auto criteria now,
verifier positives, promoted C1 / C2 with curated test PR-AUC), "How the pipeline works" (Scan, Rank, Check sequence,
Verify, Registry, Learn, each with its figure) and the five newest runs. Buttons: Start an audit, Replay a recorded run.
Data: `/api/overview`.

![Overview](console-screens/01-overview-1920.png)

### Audit

Pick a validated case fixture (demo cards show the newest reference re-run, e.g. "faulty: Confirmed (3 of 3 targets) ·
Reference re-run auto-val-20261211b") or paste a `.sol` source; model and top-k; Run audit (disabled with the reason
when Ollama, Docker or foundry is missing; one run at a time; Cancel). Stages update live over the event stream
(reconnects and catches up after a drop); a failed scan marks every later stage "Not run: outcome unknown"; a run with
zero findings says nothing was tested, never safe. "Replay a recorded run" plays a recorded run under a "Replay of
<run_id>" banner (1x / 2x); the result card and "What this result means" follow. Data: `/api/demo-contracts`,
`/api/preflight`, `POST /api/audit`, `/api/audit/{id}/events`, `/cancel`, `/api/runs/{id}/replay`.

![Audit, idle](console-screens/02-audit-idle-1920.png)
![Audit, replay finished](console-screens/03-audit-replay-finished-1920.png)
![Audit, result meaning](console-screens/05-audit-result-meaning-1366.png)

### Runs and evidence

Every recorded run, newest first, with outcome counts; search, filters and sort (Sort control or column headers) are
kept in the address. Run detail: run context, stages, ranked findings (on narrow screens lower-priority columns move
into the row detail), attempts with their check sequence ("3 steps: deploy Helper, call setOwner(address), call
withdrawAll()"; placeholders in words, raw on hover; one sender note "default actor (unprivileged_eoa)"; amounts in
ETH, raw wei on hover; the model's text under "Model's proposal text (as recorded)"), finding detail (source lines,
check sequence, both replay digests, manifest), evidence manifest with "Validate manifest", registry records with
"Verify registry" (the page scrolls to the result and a result chip appears next to the button), report.md, Download
evidence, Print (full hashes on paper). Data: `/api/runs`, `/api/runs/{id}` and its sub-resources.

![Runs](console-screens/09-runs-1920.png)
![Run detail](console-screens/10-run-detail-1920.png)
![Finding detail, check sequence](console-screens/14-finding-sequence-1920.png)
![Finding detail, replays](console-screens/15-finding-replays-1920.png)

### Verification

Reference cases (faulty / patched fixtures, reference trigger outcome from re-run `auto-val-20261211b`, automated
criteria with the reason per failed criterion, earlier case manifest run, pinned variants), label snapshots
(UNLABELED is unknown, not negative), generated-recipe selection and batch. Data: `/api/verification`.

![Verification](console-screens/08-verification-1920.png)

### Models

Curated test PR-AUC (seed mean, 95% interval) of C1 / C2 against the severity and random baselines on the same pool,
validation against test, label snapshot in use, promotion rules and history. Data: `/api/models`.

![Models](console-screens/07-models-1920.png)

### Dataset

Inventory, scan funnel, sources with a status record (scanned or not), split, compiler versions, scan statuses (not
compiled / not scanned is unknown, not negative), source provenance. Data: `/api/dataset`.

![Dataset](console-screens/06-dataset-1920.png)

### Help, Tour, command palette

Help: pipeline diagram, what the console shows and does not claim, data sources with live counts, shortcuts and the
glossary (also as dotted-underline terms, first use per page). Tour (top bar): 10 steps of the presenter path with
live figures. Ctrl+K: command palette. Other states: `16-run-report-dialog`, `18-tour-step4`, `19-command-palette`,
`20-run-detail-print`, `21-audit-service-down`.

![Help](console-screens/17-help-1920.png)

## Integrity

- Every figure is read through the API; a missing input shows "not available", never 0, "-" or a negative.
- Untested, not testable and failed (also timed-out) findings are shown as unknown in amber, never green, never
  safe. There is no green and no "safe" colour.
- UNCONFIRMED is shown as "No violation established", in a neutral style, never green; the reason (e.g.
  EVIDENCE_INCOMPLETE, "evidence incomplete") is in the badge tooltip (completion pass: one label per verdict).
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

## Polish pass (2026-12-18, branch `blockchain/console-polish`)

What changed:

- **Verification, outcome source (A).** The primary "Reference trigger: faulty / patched" column now reads the
  newest reference re-run, `artifacts/auto-val-20261211b/auto_validation/rerun.json` (run `auto-val-20261211b`,
  policy `automated-validation-v1`, file written 2026-12-10 22:31 UTC / 2026-12-11 04:01 local; attempts
  2026-12-10T22:24Z onward): 18 of 18 faulty targets CONFIRMED / PROPERTY_VIOLATION_REPLAYED, 18 of 18 patched
  targets UNCONFIRMED / NO_VIOLATION_ESTABLISHED (6 validated cases x base, v1, v2). The run id and date are in
  the column header. The earlier `p6-cases-20261208` outcomes stay in each row under a collapsible "Earlier run
  (before review)". The 17 cases not in the re-run show "Not in latest rerun". (`auto-val-20261211`, the run the
  14B handoff cites, has the same 18 / 18 result; `-b` is newer and is what docs/status.md cites.)
- **Review status vs auto criteria (B).** case.json does not hold why `qualifies` is now false (it has the
  reviewer, date 2026-12-09 and a note), so the page shows "Validated 2026-12-09 by automated-validation-v1;
  current criteria not met (checked 2026-12-10):" and the failed criteria, each with its reason copied from
  `verification/cases/auto_validation.json`. For sb-multiowned and sb-unprotected0: faulty_replays_violated and
  patched_no_violation fail because the recipe's sha256 changed after run p6-cases-20261208 (stale hash); all_seeds
  fails because there is no job for these cases in seed runs av14b2-s1..s3 (they were validated on
  demo-p5-*-14b runs). No case.json was changed.
- **Overview (C).** Step 2 reads "C1 XGBoost (promoted)" with the full model id on a subline that wraps only at
  separators (`WrapId`). Steps 3 and 5 show the newest non-stub run with a report (`latest_run` in
  `/api/overview`): `console-20261217-222336-sb-multiowned-fa`, 1 attempt, CONFIRMED 1, 1 try; registry verified:
  yes, 1 record. The Audit outcome card's ranker id and other long ids no longer break mid-word.
- **Readability (D).** Explanatory text is at least 15px and capped at 75ch (about 90 characters); longer
  explanations moved behind "About this" disclosures. Colours unchanged: fg-muted #A0ACBE and fg-subtle #8693A7
  on the #111723 / #161D2B surfaces are above 4.5:1. A "Presentation" toggle in the header (localStorage key
  `amasca.console.presentation`, try/catch) adds 2px to every type size and hides `help-text` elements; default
  off. Below 1200 CSS px (e.g. 1366 at 125% zoom) the sidebar collapses to icons; `body` min-width is 1024px.
  The Verification cases table merges Case and Review into one column; the Dataset sources table merges licence
  and download date and links the source name.
- **Logged defects (E).** Source view: a selected finding without a line range highlights nothing and shows
  "No line range recorded for this finding". Verify registry no longer rewrites `report/verification.json` (see
  Architecture). `tools/check_requirements.py` now scans `app/` and reads `app/requirements-app.txt` (fastapi,
  uvicorn, httpx).
- **Live session robustness (F).** `POST /api/audit` checks Ollama (server and model) and Docker (unless
  `AMASCA_ISOLATION=host`) before starting; if one is missing it returns 503 with what is missing and starts
  nothing. The Audit page shows a blocking message naming the missing service and a "Replay a recorded run"
  button (opens the replay, under the "Replay of <run_id>" banner).

Verification of this pass:

```
.venv\Scripts\python -m unittest discover -s tests/app
Ran 31 tests
OK
.venv\Scripts\python -m unittest tests/pipeline/test_requirements.py
Ran 2 tests
OK
npm run typecheck   -> no errors
npm run build       -> built
```

New API tests (7): reference re-run is the primary source (newest by mtime, cases not in it are null), criteria
reason per failed criterion, latest real run skips stub runs, no run -> null, verify-registry keeps the recorded
file and writes registry-verify.json, preflight 503 for missing Ollama / Docker with nothing started, unknown
contract stays a 400.

Screenshots: `node e2e/screens.mjs --run console-20261217-222336-sb-multiowned-fa --report <file>` (now also
1280x720, Presentation at 1366, 125% zoom on 1366, and a horizontal overflow check per shot). Final set: 90
files in [console-screens/](console-screens/) (86 from the script, the new `14-run-detail-registry-verified-1920`
from a real "Verify registry" click: passed, status completed, exit code 0, 1 record, checked 2026-12-18 01:03
local; plus 11-13 kept). Overflow report of the final run: no shot with page-level horizontal overflow. Review
loop: 2 fix rounds (mid-word id breaks, Overview pipeline at 1280, Verification table width, Dataset sources
table, disclaimer and report-dialog line length, KPI label clipping in Presentation mode).

### Unresolved after the polish pass (closed)

All closed in the finish pass below except the overflow-check gap (fixed: the screenshot script now also
reports tables and other containers scrolling inside the page).

## Finish pass (2026-12-18, branch `blockchain/console-finish`)

- **Tables.** `DataTable` has an expandable row detail (`renderDetail`, chevron button with `aria-expanded`).
  Dataset sources: revision, licence, download date and URL moved into the row detail (Source, Status, Files read,
  Unique raw stay as columns; same figures). Audit ranked findings: test status text, scanner / check and reason
  code moved into the row detail (the verdict badge stays). Run detail: recipe / case and note, and the registry
  report hash / manifest sha256 / transaction, moved into row details.
- **Run ids on Overview.** `RunIdChip`: short id (`<contract> · MM-DD HH:MM` for console runs), full id in a
  tooltip, copy button; never wraps.
- **Models.** "Promotion rules" shows the promoted C1 / C2 with model id and curated test PR-AUC; the rule
  text is behind "About this".
- **Default replay.** The Audit page (and the Overview "Replay a recorded run" button) defaults to the newest
  console run, not a stub run, with a CONFIRMED row (`defaultReplayRun`, read from `/api/runs`).
- **Live shots 11-13 re-shot** with `node e2e/live.mjs` (new script: one real audit from the Audit page, never
  retried). Run `console-20261218-011557-sb-multiowned-fa`: sb-multiowned faulty, ollama `qwen2.5-coder:14b`,
  top-k 5. Rank 1 `case:access-control:sb-multiowned:faulty` (model score 0.741) CONFIRMED /
  PROPERTY_VIOLATION_REPLAYED; ranks 2-5 not testable (UNSUPPORTED_TARGET, no verdict). Stage ms: source 25,
  scan 12,857, features 3, rank 3,162, select 5, warmup 20,027, agent 53,019, evidence 7,322, export 50, report 6
  (total 96,476 ms). 1 LLM call, 1,308 prompt + 256 completion tokens, 1 try, verifier 15,129 ms; registry ok,
  1 record. The first attempt of the script stopped at the model menu before any run was started (selector
  fix, then the single run above).
- **Presenter path:** [console-demo-path.md](console-demo-path.md) (10 clicks, figures as on screen, fallback
  when Ollama / Docker is down).
- **Cold start:** server stopped, `python -m app.serve` started fresh; `node e2e/smoke.mjs` loaded all eight
  views (Overview, Audit, Audit replay, Dataset, Models, Verification, Runs, run detail): no console errors, no
  failed requests; default replay banner "Replay of console-20261218-011557-sb-multiowned-fa".

Checks: `tests/app` 31 OK; typecheck clean; build OK. Re-shot pages 01, 03, 04, 05, 06, 09, 10 at 1920 / 1366 /
1280 / Presentation 1366 / 125% zoom, plus 11-13 (90 files in the folder; shots 04 and 09 now show the new
run). Overflow report (page level and inside tables): none, except the run report dialog at Presentation 1366,
where the markdown table of `report.md` scrolls inside its own scroll box (by design; code viewers and that
box may scroll).

### Unresolved after the finish pass (closed in the UX pass)

- Run report dialog, Presentation mode at 1366: the report.md findings table scrolls sideways inside its box.
- The demo-contract note on the Audit page still quotes the reference trigger outcome of the earlier case
  manifest run `p6-cases-20261208` (UNCONFIRMED / EVIDENCE_INCOMPLETE for sb-multiowned faulty), not the re-run.
- Pages 02, 07 and 08 were not re-shot in this pass (no change on them); they still show the 2026-12-18 polish
  version.

## UX pass (2026-12-18, PRs #62, #63 and the console-ux-3 PR)

Part 1, correctness and trust (PR #62):

- **Demo cards** read the newest reference re-run (`reference_rerun` in `/api/demo-contracts`, the same rerun.json
  as Verification). sb-multiowned faulty: "Reference re-run auto-val-20261211b: faulty CONFIRMED (3 of 3
  targets)"; patched: "Reference re-run auto-val-20261211b: patched UNCONFIRMED (3 of 3 targets)" (the card shows
  the outcome first, then the re-run id, so the outcome is never cut off; the full sentence is the accessible name
  and is in the selected-contract card). Cases not in the re-run read "Not in latest rerun"; p6-cases-20261208 is
  a small "earlier run" chip with its outcome in the tooltip.
- **Report dialog:** report.md table cells wrap; no sideways scroll at Presentation 1366.
- **One source of truth (1.3).** Differences found: (a) the Verification page counted validated cases in the
  browser from `status_counts` (with a `?? 0` that would have shown 0 for missing data) while Overview read
  `kpis.validated_cases`; (b) "meet auto criteria now" and "variants pinned" were also counted in the browser. Now
  `/api/verification.kpis` and `/api/overview.kpis` both come from `readers.case_kpis`. Checked and already
  single-sourced: verifier positives (latest snapshot), curated PR-AUC (registry promoted entry, same values on
  Overview and Models), re-run totals (one rerun.json for Verification and the demo cards).
- **Service chips** in the top bar from `GET /api/preflight` (Ollama + model, Docker, foundry; null = not checked,
  neutral), every 30 s and on click.
- **One run at a time:** `POST /api/audit` returns 409 `{error, active_run_id}`; the Audit page shows "A run is in
  progress" with a link.
- **Cancel:** `POST /api/audit/{run_id}/cancel` stops the child process tree and records `cancelled` + `done`
  (exit_code null); unfinished stages stay unknown ("Stopped: outcome unknown" / "Not run: outcome unknown").

Part 2, experience (PR #63): submission checks (.sol, 200 KB, pragma, size) and a selected-contract card; Run
disabled with the reason when Ollama or Docker is not available; SSE reconnect with de-duplication; per-stage
"estimate from N past runs" (`GET /api/stage-estimates`, hidden when N < 2); "What this result means" card and next
actions; generated-recipe note for fresh contracts; finding detail (source lines, numbered check sequence,
property, oracle, both replay digests from `replays` in `/attempts`, manifest hash); collapsible manifest tree with
copyable hashes and inline validation; Runs search / filters / sort in the URL; print stylesheet (A4, light);
glossary terms; scan funnel chart; inflated-pool note on Models (the `test` pool includes SolidiFI); Help page;
command palette (Ctrl+K); API-offline banner.

Part 3, presentation and QA (this branch): **Tour** button (10 steps of the presenter path, figures read live from
the API, arrow keys / Esc, ends on Help; works in Presentation mode); accessibility; `e2e/demo-path.mjs`,
`e2e/axe.mjs`, `e2e/screens.mjs` (now with the new states and a service-down shot).

Measured:

- API tests: `tests/app` 40 OK (24 at the first console PR, 31 after polish).
- axe (WCAG 2.1 A/AA, serious + critical, 10 views at 1366): 57 nodes before (21 label-content-name-mismatch,
  24 color-contrast on pending stages, 3 aria-valid-attr-value on tab triggers without panels, 9 definition-list /
  dlitem), 0 after. Tab through Overview, Audit, run detail and Help: every focused element shows a ring.
- Bundles (gzip): index 119.9 kB, shared components 131.8 kB, highlighter core 39.3 kB + engine 23.7 kB, CSS
  30.9 kB; pages are separate chunks (Overview 4.4 kB, Audit 19.8 kB, run detail 15.1 kB, Help 5.0 kB).
  Overview cold load to KPIs rendered: 321 to 373 ms over 5 loads (DOMContentLoaded 53 to 66 ms).
- Demo path (`node e2e/demo-path.mjs`): 10 steps clean (evidence zip 161,183 bytes; registry verification passed
  in 16.5 s); again in Presentation mode, clean.
- Fallback (`OLLAMA_HOST=http://127.0.0.1:1`, port 8766): Ollama chip "not available", Run disabled with
  "Ollama is not reachable at http://127.0.0.1:1 (URLError); start Ollama", replay plays to the end, no console errors.
- Real audit from the Audit page (`node e2e/live.mjs`, once): `console-20261218-061226-sb-multiowned-fa`,
  sb-multiowned faulty, `qwen2.5-coder:14b`, top-k 5: rank 1 CONFIRMED / PROPERTY_VIOLATION_REPLAYED (model score
  0.741), ranks 2-5 not testable (UNSUPPORTED_TARGET, no verdict). Stage ms: source 11, scan 3,129, features 1,
  rank 2,363, select 4, warmup 19,562, agent 52,027, evidence 7,374, export 33, report 5 (total 84,509). 1 LLM call,
  1,308 + 256 tokens, 1 try, verifier 14,699 ms. Registry verify: ok, exit 0, 1 record, bundle_valid true.
- Screenshots: 149 files in [console-screens/](console-screens/) (146 from `node e2e/screens.mjs --clean --run
  console-20261218-061226-sb-multiowned-fa`, plus live shots 11-13 from the real run): 18 states at 1920, 1366,
  1280, Presentation 1366 and 125% zoom 1366, with `-full` versions. Overflow: 0 of 90 checked shots, before and
  after; 4 clipped-text defects fixed (oracle id over the manifest column, demo card titles, recorded-run contract
  path in Presentation, snapshot label column).

### Unresolved after the UX pass (closed in the completion pass below)

- Shot 05 at 1366: the sticky replay bar covers the top border of the result-meaning card (heading visible).
- Actor funding in the check sequence is shown in raw wei (correct, hard to read).
- Clipped on purpose, with the full text on hover: top-bar subtitle, run ids in the palette and picker, the
  re-run id on demo cards, the RewardPool description.
- The single-run guard (409) and cancel only know runs started by the current server process; a run left over
  from a restarted server is not detected.
- Shared-component requests from the run-detail work kept for later (backlog): controlled sort in DataTable,
  full hashes in print for HashChip / JsonViewer / SourcesFootnote outside the run pages.

## Completion pass (2026-12-18, PR #65 and the console-complete-2 PR): console frozen

Part 1 (PR #65), display only:

- **One verdict label mapping** (`lib/verdicts.ts`) on badges, demo cards, run headline, Tour, Help, filters, counts
  and print. sb-multiowned demo cards: "faulty: Confirmed (3 of 3 targets) · Reference re-run auto-val-20261211b" and
  "patched: No violation established (3 of 3 targets) · Reference re-run auto-val-20261211b".
- **Check sequence:** summary line built from the steps ("3 steps: deploy Helper, call setOwner(address), call
  withdrawAll()"); `$victim` "target contract", `$deployed:N` "deployed contract N", `$actor` "actor" (raw on hover); the
  model's text verbatim under "Model's proposal text (as recorded)".
- **Sender:** one note per sequence, "default actor (unprivileged_eoa)". The rule is in the pipeline code:
  `verification/proposal.py` (module docstring; `validate_proposal` rejects any sender field; `execute` sends every
  step with `chain.send(actor, ...)`) and `verification/forge_route.py` (each proposal step under
  `vm.prank(ACTOR, ACTOR)`). The actor id is the manifest's `actor_privileges.privilege`.
- **Amounts:** wei as ETH (at most 4 significant decimals, "≈" when cut), raw wei on hover; actor funding 10 ETH.
- **Sticky replay bar:** publishes its height as `scroll-padding-top`; the result card lands below it.

Part 2 and 3 (console-complete-2):

- **Runs header sort** with the same URL state as the Sort control; **print** shows full hashes (HashChip, expanded
  JSON viewers, source lists).
- **Active-run lock** (`artifacts/console-active-run.json`, see [app/API.md](../../app/API.md)): the one-run guard and
  Cancel survive a server restart; a lock whose process is gone is cleared at start-up and the run gets
  `console-interrupted.json`; its unfinished stages are shown as unknown ("Run interrupted"). 5 new API tests.
- **Edge cases** (`node e2e/edge-cases.mjs`, own stub server on port 8767 and a temp artifacts root, labelled
  "Stub run"): pasted unseen contract; compile failure (scan "Scanner failed: outcome unknown", every later stage "Not
  run: outcome unknown", card "Scan did not finish: outcome unknown"; the report stage really runs and stays "Done");
  zero findings ("No findings from the scanner", not safe); event stream cut mid-run (reconnect note, catch-up, no
  duplicate attempts, every stage as in console-events.jsonl).
- **1024x768:** icon sidebar; lower-priority columns move into the row detail below 1280 px (Verification "Pinned", run
  detail "Test status"); no page or panel overflow.
- **Copy pass:** glossary terms via `Term` on first use per page (4 new entries: actor, independent oracle, evidence
  manifest, top-k), abbreviations spelled out, help sentences at most about 25 words.
- **First-time-user review** (1366 Presentation and 1920, no docs): 2 blocking, 11 minor. Fixed: both blocking (Dataset
  "recorded result" wording that read as 100% scanned; Verify registry result 4,300 px below the button: the page now
  scrolls there and a result chip appears next to the button) and 8 minor (Tour 2x wording, Overview "meet the auto
  criteria now", compiler line wording, filter chip labels, top-bar subtitle and palette icon, Help promoted label,
  criteria / earlier-run wording, Overview "no verdict" repeat). Re-check: 0 blocking.
- **README** Console section; `docs/status.md` P8.1 complete; backlog B8-1 closed.

Measured (after a cold start of `python -m app.serve`):

- `tests/app`: 45 OK (40 before; 5 new for the active-run lock, plus the Overview / Verification `qualifies_now` check).
- `npm run typecheck` clean; `npm run build` OK.
- `node e2e/smoke.mjs`: no console errors, no failed requests. `node e2e/demo-path.mjs`: clean, and clean with
  `--presentation` (registry verification included). `node e2e/axe.mjs`: 0 serious / critical nodes.
- `node e2e/edge-cases.mjs`: flows a-d ok, "edge cases clean".
- Screenshots: 163 files in [console-screens/](console-screens/) (160 from `node e2e/screens.mjs --clean --run
  console-20261218-061226-sb-multiowned-fa` at 1920, 1366, 1280, 1024 and Presentation 1366, plus live shots 11-13).
  Overflow (page and inside panels): 0 of 90 checked shots. The 125% zoom shots of earlier passes were replaced by
  1024.

### Unresolved (final)

- Verification, unreviewed cases: the criteria column lists only "all seeds" as the failed criterion; that is all
  `auto_validation.json` records for them (no reason text), so nothing more can be shown without inventing one.
- Verification, generated recipes: the selection count and the batch rows differ (150 selected, 28 batch rows); the
  batch file lists only the recipes it built, and the console does not explain the rest beyond the counts shown.
- Finding detail: a finding without a recorded line range highlights nothing (shown as "not recorded by the scanner");
  the defect line is not guessed from comments.
- Raw codes (COMPLETED, unprivileged_eoa, case-seed) stay in detail lines next to the plain labels, as specified.
- Clipped on purpose with the full text on hover: run ids, the re-run id on demo cards, the RewardPool description.
- Presentation mode at 1024x768 is not a supported size (Verification tables scroll inside their box there).

## Limitations

- Provenance URLs are shortened on the Dataset page (full URL on hover).
- Live-run shots 11-13 exist at 1920 only.
- `app/requirements-app.txt` is still a separate file from the root `requirements.txt` (the check now reads both).

## Next step

- Joint review of the console by Member 2 (not blocking; the console is frozen).
- Four-arm results page once P6.2 / P7.2 exist.
