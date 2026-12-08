# P5 multi-seed stability — handoff (branch `agents/p5-multiseed`)

Branched from `main` (`6c0926e`). This branch adds **only** `agent.demo --seed` for the Ollama
provider (commit `9618728`, recorded in each completion's params); it does **not** include the
P6 case-growth cases. The three runs use the **same 20 approved targets** as `demo-p5-fix-14b`
(4 P1 fixtures + 16 cases), the same budget (3 tries per job, `--time-s 180`, `--max-jobs 40`),
the same pipeline, trusted set and container isolation (`AMASCA_ISOLATION=container`), and the
same model `qwen2.5-coder:14b` (digest `sha256:9ec8897f…`). Only the Ollama sampling **seed**
changes. Every number below is read from the runs' own records with `python -m agent.compare`.

Verified before reporting: each seed run has exactly **36 jobs** (same target count as
`demo-p5-fix-14b`) and no P6 case id (`sbe-*`, `eth-*`, `swc-*`, `sb-x-wallet`) appears in any
of the three registries — the new cases did not leak in.

## Runs

| seed | run id | provider seed | registry records | verify | exit |
|---|---|---|---|---|---|
| 1 | `demo-p5-fix-14b` | 7 (default) | 36 | OK | 0 |
| 2 | `demo-p5-seed2-14b` | 2 | 36 | OK | 0 |
| 3 | `demo-p5-seed3-14b` | 3 | 36 | OK | 0 |

Command (seeds 2 and 3; seed 1 is the pre-existing `demo-p5-fix-14b` default-seed run):

```
AMASCA_ISOLATION=container python -m agent.demo --provider ollama --model qwen2.5-coder:14b \
  --seed <2|3> --run-id demo-p5-seed<2|3>-14b --time-s 180 --max-jobs 40 \
  --artifacts-root artifacts --registry-dir .registry-demo-p5-seed<2|3>-14b
```

Comparison:

```
python -m agent.compare --run-id demo-p5-fix-14b --run-id demo-p5-seed2-14b --run-id demo-p5-seed3-14b
```

## Per-run figures (from `agent.compare`)

| metric | seed 1 | seed 2 | seed 3 | mean | min–max |
|---|---|---|---|---|---|
| jobs with replays violated | 6 | 5 | 3 | 4.67 | 3–6 |
| pending review (jobs) | 5 | 4 | 2 | 3.67 | 2–5 |
| CONFIRMED (jobs) | 1 | 1 | 1 | 1.00 | 1–1 |
| rejected proposals (POLICY_REJECTED) | 7 | 6 | 10 | 7.67 | 6–10 |
| compile failures (COMPILATION_FAILED) | 8 | 6 | 10 | 8.00 | 6–10 |
| environment failures (ENVIRONMENT_FAILURE) | 0 | 1 | 0 | 0.33 | 0–1 |
| tokens (prompt+completion) | 167,485 | 159,725 | 163,145 | 163,452 | 159,725–167,485 |
| wall time (min) | 76.2 | 72.9 | 71.1 | 73.4 | 71.1–76.2 |

- "jobs with replays violated", "pending review" and "CONFIRMED" are per **job** (strongest try,
  via `agent.outcome`). "rejected proposals", "compile failures", "environment failures" are per
  **attempt** (canonical AttemptResult reason codes). Tokens and wall time are the run totals.
- `agent.compare` re-derives the per-job outcome from each job's tries without changing any record
  or re-running anything; it surfaces the "replays violated, pending review" state on UNREVIEWED
  recipes, where the stored AttemptResult stays `UNCONFIRMED / EVIDENCE_INCOMPLETE`. That is why
  the pending-review job counts here are higher than the stored-reason-code counts in each run's
  `report.md`.

## What is stable, what moves

- **CONFIRMED = 1 in every seed**, and it is always the reviewed access-control fixture
  (`fixture:access-control:Wallet.setOwner`). Only a REVIEWED recipe can CONFIRM; all 16 cases are
  UNREVIEWED, so none can CONFIRM regardless of seed. This is the intended gate, and it does not
  move with the seed.
- **No patched variant had a replay violation in any seed.** Replay violations were confined to
  faulty variants and the one reviewed fixture.
- Token use (±2.4% around the mean) and wall time (±3.4%) are near-flat across seeds. The 14B does
  not fit fully in GPU memory on this machine, hence the ~72–76 min wall time.
- What moves with the seed is **which faulty cases the model drives to a replay violation** (see
  below) and, inversely, how many proposals are rejected / fail to compile: seed 3 produced the
  fewest reproductions (3) and the most compile failures (10) and rejected proposals (10). The
  single environment failure (seed 2) was an Ollama-side transient, recorded as a null verdict —
  never a negative.

## Per-case reproduction across seeds (pending-review, i.e. every fresh replay violated)

| finding (class) | seed 1 | seed 2 | seed 3 | seeds |
|---|---|---|---|---|
| `fixture:access-control:Wallet.setOwner` — **CONFIRMED** | ✓ | ✓ | ✓ | 3/3 |
| `sb-multiowned.faulty` (access-control) | ✓ | ✓ | ✓ | 3/3 |
| `sb-unprotected0.faulty` (access-control) | ✓ | ✓ | ✓ | 3/3 |
| `sb-wallet-04-confused-sign.faulty` (access-control) | ✓ | ✓ | — | 2/3 |
| `sb-proxy.faulty` (access-control) | — | ✓ | — | 1/3 |
| `sb-reentrance.faulty` (reentrancy) | ✓ | — | — | 1/3 |
| `sb-simple-dao.faulty` (reentrancy) | ✓ | — | — | 1/3 |

**Partial-seed reproductions (the integrity point):** only the reviewed fixture and the two
access-control faults `sb-multiowned` and `sb-unprotected0` reproduced in **all three** seeds.
`sb-wallet-04-confused-sign` reproduced in 2/3; `sb-proxy`, `sb-reentrance` and `sb-simple-dao`
each reproduced in **only one** seed. A single demo run would therefore have reported any of those
one-seed/two-seed cases as a stable "pending review" result; across seeds they are seed-sensitive.
None of this is evidence of safety for the cases that did **not** reproduce — those are
unestablished, not negative. Reviewing recipes on the basis of a single seed would over-state
reproducibility; the stable set (fixture + `sb-multiowned` + `sb-unprotected0`) is the defensible
one.

The two reentrancy items (`sb-reentrance`, `sb-simple-dao`) that reproduced only in seed 1 also
appear in seed 1's `recorded outcome differs` list: their stored AttemptResult is
`UNCONFIRMED / EVIDENCE_INCOMPLETE` (UNREVIEWED recipe) while the strongest try was a
pending-review replay violation. Seeds 2 and 3 have an empty `differs` list.

## Limitations
- Three seeds on one model, one machine, one budget. Enough to show seed-sensitivity exists and
  to separate the stable reproductions from the seed-dependent ones; not enough for a reproduction
  probability per case. More seeds would tighten that.
- Seed applies to Ollama sampling only; `--seed` is rejected for any other provider.
- Recipes remain UNREVIEWED — no case was marked REVIEWED; nothing here changes that.

## Next step
Member 1 to decide case reviews using the **stable** reproduction set, not single-seed results.
Candidate stable set for review: the access-control faults `sb-multiowned` and `sb-unprotected0`
(reproduced 3/3, no patched-variant violation in any seed). Everything else is seed-sensitive and
needs more seeds before it can support a review decision.
