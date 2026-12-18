# AMASCA Console: presenter path

Ten clicks through the console for a live presentation. The same path is built into the console: press **Tour**
(top bar) for a callout per step with the figures read live from the API (Next / Back, arrow keys, Esc exits; it
ends on the Help page). `node e2e/demo-path.mjs` (in `app/web`) clicks the path and fails on any console error,
failed request or overflow. Every figure named below is shown on the screen at
that step (values as of 2026-12-18, after run `console-20261218-061226-sb-multiowned-fa`, read from the recorded artifacts; if the files change, read the screen,
not this page). Start the console with `python -m app.serve` (http://127.0.0.1:8765). For a projector, turn on
**Presentation** (top right): larger text, help text hidden, all figures kept.

## Path

1. **Overview** (sidebar). The KPI cards show 811,713 raw unique sources, a scan set of 100,000, 94,875
   scanned and 4,054,554 scanner findings; 6 of 23 cases validated; 15 verifier positives (snapshot v5).
2. **Overview, "How the pipeline works".** Step 2 reads "C1 XGBoost (promoted)" with its model id; step 3 shows
   the latest real run: 1 attempt, Confirmed 1, 1 try; step 5: verified: yes, 1 record (run
   `sb-multiowned-fa · 12-18 06:12`, full id on hover).
3. **"Replay a recorded run"** (Overview hero). The Audit page opens in replay mode on the newest CONFIRMED
   console run, under the banner "Replay of console-20261218-061226-sb-multiowned-fa". It is a replay, not a
   live run.
4. **2x** (replay banner; the Tour asks you to press it). The stage timeline plays at double speed: scan, rank, warm-up, check sequences,
   evidence; the outcome card ends with rank 1 `case:access-control:sb-multiowned:faulty` "Confirmed" (recorded
   as CONFIRMED / PROPERTY_VIOLATION_REPLAYED, in the badge tooltip), model score 0.741 (a ranking prediction, not
   a verdict); ranks 2-5 read "Not tested (unknown)" (no verdict, UNSUPPORTED_TARGET in the tooltip).
5. **Run details** (Ranked findings panel). The run page shows the stages with their times, the ranked findings
   and outcomes, and the attempt `job-001-sb-multiowned.faulty.t1` with its check sequence and evidence manifest.
   The check sequence opens with the summary "3 steps: deploy Helper, call setOwner(address), call withdrawAll()"
   and "Sender: default actor (unprivileged_eoa) for every step"; placeholders read "target contract" and
   "deployed contract 0" (raw `$victim` / `$deployed:0` on hover); the actor was funded 10 ETH (raw wei on hover).
   The model's own text is under "Model's proposal text (as recorded)".
6. **Download evidence** (page header). Downloads the run directory as a zip (report, jobs, agent tries,
   verifier evidence, registry).
7. **Verify registry** (page header). Re-derives the hashes and re-reads the local registry (about 20 s). The
   page scrolls to "Registry records", where the result box shows "Registry verification passed" with the record
   count if it passes; a short result line also appears next to the button. Read the result as
   shown; it is saved to `report/registry-verify.json`, the run's recorded verification stays unchanged.
8. **Verification** (sidebar). 23 reference cases, 6 validated, 4 meet the auto criteria now, 12 of 46 variants
   pinned. The "Reference trigger: faulty / patched" column is from re-run `auto-val-20261211b`: each validated
   case shows "Confirmed" on its faulty targets and "No violation established" on its patched targets (3 of 3:
   base, v1, v2). On the Audit page the demo cards read the same re-run, e.g. "faulty: Confirmed (3 of 3 targets)"
   and "patched: No violation established (3 of 3 targets)", each followed by "· Reference re-run
   auto-val-20261211b". Other cases read "Not in latest re-run".
9. **Models** (sidebar). Curated test PR-AUC: C1 XGBoost 0.720 (0.566 to 0.880), C2 GNN 0.742 (0.640 to
   0.841), severity baseline 0.281, random baseline 0.060, all on the same pool. The promoted models are
   listed under "Promotion rules"; the rule text is under "About this".
10. **Dataset** (sidebar). The scan funnel from 811,713 raw unique sources down to 94,875 scanned; scan statuses
    (compile failed, compile blocked, scan failed, scan timed out in amber: unknown, not negative); 7 of 9 listed
    corpora obtained (expand a row for revision, licence and download date).

## Fallback: Ollama or Docker is down

- The top bar shows a chip per service (Ollama with its model, Docker, foundry), refreshed every 30 s and on
  click: teal dot = available, amber dashed = not available, neutral = not checked. Check them before you start.
- Rehearsed 2026-12-18 with `OLLAMA_HOST=http://127.0.0.1:1 python -m app.serve --port 8766`: the Ollama chip
  read "not available", the Run button was disabled with "Ollama is not reachable at http://127.0.0.1:1
  (URLError); start Ollama", and "Replay a recorded run" played the recorded run to the end.

- Pressing **Run audit** on the Audit page does not start anything when Ollama (or its model) or Docker is not
  available. A blocking message names what is missing (for example "Ollama: Ollama is not reachable at
  http://localhost:11434 ...") and says that no run was started.
- Click **Replay a recorded run** in that message (or the "Replay a recorded run" tab). The recorded run plays
  under the "Replay of <run_id>" banner; say out loud that it is a replay of a recorded run, not a live one.
  Continue with step 4 of the path.
- Steps 5, 6, 8, 9 and 10 read recorded files and work without Ollama or Docker. Step 7 (Verify registry)
  needs foundry on PATH; if it cannot produce a result, the page shows "No verification result (unknown)",
  which is not a failed verification.
