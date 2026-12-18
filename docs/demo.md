# AMASCA demo walkthrough

Runnable end-to-end demo of the pipeline (scan -> rank -> check -> verify -> learn) on three contracts:

- (a) a known case, **sb-multiowned faulty** -> expect **CONFIRMED**;
- (b) its **patched** version -> expect **no violation** (UNCONFIRMED / NO_VIOLATION_ESTABLISHED);
- (c) a **fresh contract not in the case set** -> the recipe generator fills a template, the pipeline runs it,
  and an **UNREVIEWED** generated recipe ends at "replays violated, pending review" at best. The v2 acceptance
  path (two agent seeds + a control replay) is what makes CONFIRMED possible.

Integrity note that applies to every table below: a finding that is **not tested** or **not testable** is
**unknown, not safe**. A model score is a ranking prediction, never a verdict. CONFIRMED comes only from the
verifier (independent oracle + two fresh replays) on an accepted, pinned recipe.

## Setup

```bash
cd C:/MajorProject/AMASCA              # or the worktree
export PATH="$HOME/.foundry/bin:/c/MajorProject/AMASCA/.venv/Scripts:$PATH"
export AMASCA_ISOLATION=auto           # Docker Desktop running: compile/verify in the pinned container
python -m verification.lock --check    # must print LOCK OK
```

The report for every run is `artifacts/<run-id>/report.md` (+ `report.json`). The findings table has a
**test status** column, one of:

- `tested: case recipe` / `tested: variant` / `tested: fixture` / `tested: generated recipe (<review status>)`
- `not tested: ranked below top-k (NOT_SCHEDULED)`
- `not testable: no template for category X` or `not testable: UNSUPPORTED_TARGET (<generator skip reason>)`

Only the `verdict / reason_code` column is a verifier result; for an untested/not-testable finding it is `-`.

---

## (a) Known case: sb-multiowned faulty -> CONFIRMED

The faulty source joins its AUTO_VALIDATED case recipe by source sha256 (`sha256:ee0df823...`, category
access-control, solc 0.4.23). The verifier can confirm because the recipe is accepted and pinned.

```bash
python -m pipeline.run \
    --contract verification/cases/sb-multiowned/faulty.sol \
    --run-id demo-multiowned-faulty \
    --provider ollama --model qwen2.5-coder:14b \
    --top-k 5 --max-tries 3 --time-s 180
```

Real report lines (`artifacts/demo-multiowned-faulty/report.md`, run 2026-12-17, qwen2.5-coder:14b
`sha256:9ec8897f...`, container mode, promoted C1 `p5-retrain-v3/unmatched_as_0`):

```
- Contract: `verification/cases/sb-multiowned/faulty.sol` (sha256:ee0df823e630dd8fc538222bfb82ad97fd563b9f1185e3eba3d02dfefd812fc6), solc 0.4.23 (recipe pin (sha256 join))
- Approved targets with this source sha256: sb-multiowned.faulty [AUTO_VALIDATED]
- Findings: 5; jobs: {"DONE": 1}

| stage | status | ms | note |
| scan | ok | 3046 | scanner findings; 5 findings |
| rank | ok | 1086 |  |
| warmup | ok | 16340 | qwen2.5-coder:14b loaded in 1 request(s) (200); unloaded []; 43%/57% CPU/GPU |
| agent | ok | 49364 | verifier 12341 ms, agent excl. verifier 37011 ms, 1 LLM calls, 1564 tokens |
| evidence | ok | 7138 | registry records 1, verify ok=True |

| rank | finding | scanner/check | category | model score | test status | verdict / reason_code |
|---|---|---|---|---|---|---|
| 1 | `case:access-control:sb-multiowned:faulty` | case-seed/- | access-control | 0.7412316799163818 | tested: case recipe | CONFIRMED / PROPERTY_VIOLATION_REPLAYED |
| 2 | `fd-1301f29d79107796` | slither/solc-version | solc-version | 0.009213217534124851 | not testable: no template for category solc-version | - |
| 3 | `fd-409f5ae5a7385fa0` | slither/solc-version | solc-version | 0.009213217534124851 | not testable: no template for category solc-version | - |
| 4 | `fd-81076f52853ac607` | slither/naming-convention | naming-convention | 0.005387500394135714 | not testable: no template for category naming-convention | - |
| 5 | `fd-f972ab58098f4888` | slither/naming-convention | naming-convention | 0.005387500394135714 | not testable: no template for category naming-convention | - |

AttemptResult schema check: 5 ok, 0 failed.
```

CONFIRMED on the first LLM call (1 call, 1,564 tokens).

The Slither findings on this file (solc-version / naming-convention, no approved target) render as
`not testable: no template for category <cat>` with verdict `-` -- unknown, not safe.

---

## (b) Patched version -> no violation

The patch restores the missing access-control check, so the same accepted recipe can no longer be violated.

```bash
python -m pipeline.run \
    --contract verification/cases/sb-multiowned/patched.sol \
    --run-id demo-multiowned-patched \
    --provider ollama --model qwen2.5-coder:14b \
    --top-k 5 --max-tries 3 --time-s 180
```

Real report lines (`artifacts/demo-multiowned-patched/report.md`, run 2026-12-17, same model and mode):

```
- Contract: `verification/cases/sb-multiowned/patched.sol` (sha256:510606c17b8a3b5cbd2f921ac13405a3af800f01bed89abfe1d738c2d47aaf03), solc 0.4.23 (recipe pin (sha256 join))
- Approved targets with this source sha256: sb-multiowned.patched [AUTO_VALIDATED]

| stage | status | ms | note |
| scan | ok | 2177 | scanner findings; 5 findings |
| rank | ok | 980 |  |
| agent | ok | 109837 | verifier 34617 ms, agent excl. verifier 75191 ms, 3 LLM calls, 4668 tokens |
| evidence | ok | 6965 | registry records 1, verify ok=True |

| rank | finding | scanner/check | category | model score | test status | verdict / reason_code |
|---|---|---|---|---|---|---|
| 1 | `case:access-control:sb-multiowned:patched` | case-seed/- | access-control | 0.7412316799163818 | tested: case recipe | UNCONFIRMED / NO_VIOLATION_ESTABLISHED |
| 2 | `fd-13bac6fc5ee42569` | slither/solc-version | solc-version | 0.009213217534124851 | not testable: no template for category solc-version | - |
| 3 | `fd-f6f0b76e857d036b` | slither/solc-version | solc-version | 0.009213217534124851 | not testable: no template for category solc-version | - |
| 4 | `fd-4d0b82a3729259b2` | slither/naming-convention | naming-convention | 0.005387500394135714 | not testable: no template for category naming-convention | - |
| 5 | `fd-f7cb58a976741b0b` | slither/naming-convention | naming-convention | 0.005387500394135714 | not testable: no template for category naming-convention | - |

AttemptResult schema check: 5 ok, 0 failed.
```

All 3 tries ended without a violation (3 LLM calls).

UNCONFIRMED is an honest non-confirmation within the try budget; it is **not** a safety claim.

---

## (c) Fresh contract not in the case set: `docs/demo/RewardPool.sol`

`docs/demo/RewardPool.sol` is a small reward pool written for this demo (not from the corpus). `withdraw`
sends ether before it reduces the recorded balance, so the recorded-solvency oracle can be violated. It has no
hand-written case recipe, so the pipeline's generator fallback fills the reentrancy template from the scan.

### Step 1 -- build a generated recipe from the contract (real output)

```bash
python -m verification.generate from-file docs/demo/RewardPool.sol \
    --category reentrancy --function RewardPool.withdraw --contract RewardPool \
    --out artifacts/generated
```

Real output (exit 0 means: both sides compile, the control patch is 1..10 lines, and the legitimate-behaviour
check passes on **both** the original and the control):

```
{"gen_id": "gen-167d247b3072f3dd", "recipe": "artifacts\\generated\\gen-167d247b3072f3dd\\recipe.json", "changed_lines": 5}
```

The recipe starts `review.status = UNREVIEWED` (property HONEST-DEPOSITOR-SOLVENCY-02, solc 0.8.28). The control
patch adds a non-reentrant guard (`artifacts/generated/gen-167d247b3072f3dd/control.diff`):

```diff
 contract RewardPool {
+    bool private _genReentryLock;
+    modifier _genNonReentrant() { require(!_genReentryLock); _genReentryLock = true; _; _genReentryLock = false; }
+
     mapping(address => uint256) private _recorded;
...
-    function withdraw(uint256 amount) public {
+    function withdraw(uint256 amount) _genNonReentrant public {
```

### Step 2 -- run the pipeline (scan -> rank -> generate -> run) with a scripted provider (real output)

`pipeline.run` with `generate=True` scans the fresh contract, ranks the findings, builds the generated recipe
for the reentrancy finding (no case recipe matches), and runs it. The run below used a **scripted (mock)
provider** replaying a known violating sequence -- used only to exercise the report format without the GPU; a
real run uses `--provider ollama --model qwen2.5-coder:14b` (same stages).

```bash
python -m pipeline.run --contract docs/demo/RewardPool.sol \
    --run-id demo-rewardpool --provider ollama --model qwen2.5-coder:14b \
    --top-k 5 --max-tries 3 --time-s 180
```

Real report lines from the **14B** run (`artifacts/demo-rewardpool/report.md`, run 2026-12-17):

```
- Contract: `docs/demo/RewardPool.sol` (sha256:167d247b3072f3dd04d930986ce85a0a91774b69aeaed7db0cab63795516038c), solc 0.8.28 (default)
- Approved targets with this source sha256: none

| stage | status | ms | note |
| scan | ok | 2937 | scanner findings; 3 findings |
| rank | ok | 1644 |  |
| agent | ok | 149913 | verifier 35203 ms, agent excl. verifier 114695 ms, 3 LLM calls, 4827 tokens |
| evidence | ok | 7303 | registry records 1, verify ok=True |

## Generated recipes
- reentrancy: `gen-167d247b3072f3dd` (UNREVIEWED), 5 control lines

| rank | finding | scanner/check | category | model score | test status | verdict / reason_code |
|---|---|---|---|---|---|---|
| 1 | `fd-01301defdf3209a3` | slither/reentrancy-eth | reentrancy | 0.9593454599380493 | tested: generated recipe (UNREVIEWED) | UNCONFIRMED / NO_VIOLATION_ESTABLISHED |
| 2 | `fd-61de57d36a7a25da` | slither/low-level-calls | low-level-call | 0.03040158934891224 | not testable: no template for category low-level-call | - |
| 3 | `fd-056be048a2d1125e` | slither/solc-version | solc-version | 0.009213217534124851 | not testable: no template for category solc-version | - |

AttemptResult schema check: 3 ok, 0 failed.
```

With 14B, none of the 3 tries produced a violating sequence for the generated recipe. That is an honest
non-confirmation within the try budget, not a safety claim, and the recipe stays UNREVIEWED.

The scripted-provider run below exercises the "violation found" path of the same report.

Real output from the scripted-provider run (`artifacts/demo-rewardpool-mock/report.md`):

```
- Contract: `docs/demo/RewardPool.sol` (sha256:167d247b3072f3dd04d930986ce85a0a91774b69aeaed7db0cab63795516038c), solc 0.8.28 (default)
- Approved targets with this source sha256: none

## Generated recipes
- reentrancy: `gen-167d247b3072f3dd` (UNREVIEWED), 5 control lines

| rank | finding | scanner/check | category | model score | test status | verdict / reason_code |
|---|---|---|---|---|---|---|
| 1 | `fd-01301defdf3209a3` | slither/reentrancy-eth | reentrancy | 31.0 | tested: generated recipe (UNREVIEWED) | replays violated, pending review |
| 2 | `fd-056be048a2d1125e` | slither/solc-version | solc-version | 2.0 | not testable: no template for category solc-version | - |
| 3 | `fd-61de57d36a7a25da` | slither/low-level-calls | low-level-call | 2.0 | not testable: no template for category low-level-call | - |
```

An **UNREVIEWED** generated recipe can never be CONFIRMED: the strongest outcome is
**"replays violated, pending review"**. The two other findings have no template and render as not testable
(unknown, not safe).

### Step 3 -- the v2 acceptance path (what makes CONFIRMED possible)

A generated recipe becomes CONFIRMED only after policy `automated-validation-v2`: two independent agent seeds
both produce a violating sequence on the original, each sequence replayed on the **control** returns no
violation, the patch is 1..10 lines, and the join is by recipe/source sha256. Acceptance marks the recipe
AUTO_VALIDATED, pins it in the trusted lock, and the confirm step replays on the pinned original for CONFIRMED.

```bash
python -m pipeline.batch_generated --run-id demo-rewardpool-batch \
    --gen-dirs artifacts/generated/gen-167d247b3072f3dd \
    --provider ollama --model qwen2.5-coder:14b --seeds 7 2
python -m verification.lock --check
python -m evidence.labels show
```

The 14B batch for this recipe was not run (the 14B pipeline run above found no violation in 3 tries).
Real result from the scripted-provider accept/confirm run (two seeds 7, 2):

```json
{"accept": {"qualifies": true, "failed": [], "marked": true, "confirm": true},
 "labels": {"counts": {"by_label_value": {"POSITIVE": 1, "NEGATIVE_SCOPE": 0, "UNLABELED": 3}}},
 "status_counts": {"accepted": 1}}
```

So the generated recipe qualifies under the five v2 criteria, is marked AUTO_VALIDATED, confirms on the pinned
original, and contributes exactly one POSITIVE training label (in the recipe's corpus split). The trusted lock
is written by `accept`; on a fresh clone `lock --check` reports a pinned generated file it does not have as
"absent data", not a failure.

Note: `accept` rewrites `verification/trusted_set.lock.json` (adds the recipe to its `generated` section) and
marks `artifacts/generated/gen-167d247b3072f3dd/recipe.json` AUTO_VALIDATED. For the scripted run above the lock was
backed up and restored, and the accepted recipe was then replaced by a fresh UNREVIEWED copy. While an accepted
generated recipe sits in `artifacts/generated/` and the committed lock does not list it,
`tests/blockchain/test_p13_integrity.py` (lock vs `build_lock()`) fails. That is local data, not a code fault.
Commit a lock change only when you mean to.

---

## What each demo shows

| contract | join | recipe kind | expected outcome | 14B run 2026-12-17 |
|---|---|---|---|---|
| sb-multiowned faulty | source sha256 + access-control | case recipe (AUTO_VALIDATED) | CONFIRMED | CONFIRMED / PROPERTY_VIOLATION_REPLAYED (1 LLM call) |
| sb-multiowned patched | source sha256 + access-control | case recipe (AUTO_VALIDATED) | UNCONFIRMED / NO_VIOLATION_ESTABLISHED | UNCONFIRMED / NO_VIOLATION_ESTABLISHED (3 tries) |
| RewardPool (fresh) | generator fallback (no case recipe) | generated recipe (UNREVIEWED) | replays violated, pending review -> CONFIRMED only after v2 accept | UNCONFIRMED / NO_VIOLATION_ESTABLISHED (3 tries; no violating sequence found) |

## Console

The same demo runs in the AMASCA Console, a local web application over the pipeline outputs:

```bash
python -m app.serve        # builds app/web if needed, serves http://127.0.0.1:8765, opens the browser
```

Prerequisites as in Setup above (lock OK, foundry on PATH, Docker Desktop for container mode), plus Ollama with
`qwen2.5-coder:14b`, the packages in `app/requirements-app.txt` and Node LTS for the frontend build.

Four flows:

1. **Audit a contract.** Audit -> Demo contract -> sb-multiowned faulty -> Run with `qwen2.5-coder:14b`. The stage
   timeline (with "estimate from N past runs" per stage) and attempts update live; a run can be cancelled (its
   unfinished stages stay unknown, also after a server restart). Expect "Confirmed" on rank 1 (recorded as CONFIRMED /
   PROPERTY_VIOLATION_REPLAYED, in the badge tooltip). The Run button is disabled with the reason while Ollama or
   Docker is not available (header chips), and one real run runs at a time. A pasted contract that does not compile
   or has no findings shows an unknown outcome, never "safe".
2. **Replay a recorded run.** Audit -> Replay a recorded run -> pick a run. The recorded events play with their
   original timings under a "Replay of <run_id>" banner; nothing is re-executed.
3. **Check the evidence.** Runs -> open a run -> a finding (check sequence summarised as "3 steps: deploy Helper,
   call setOwner(address), call withdrawAll()", sent by the default actor; amounts in ETH; both replay digests,
   oracle, manifest hash) -> Verify registry (runs `python -m agent.report verify` for that run) / Validate manifest (independent
   manifest validation, read-only). Print gives an A4 copy of the run detail.
4. **Guided tour.** Tour (top bar) walks the presenter path ([member1/console-demo-path.md](member1/console-demo-path.md))
   with live figures; Ctrl+K opens the command palette; Help explains what the console shows and does not claim.

Real run from the console (2026-12-18, run `console-20261218-061226-sb-multiowned-fa`, started from the Audit page):

```
contract: sb-multiowned faulty fixture; ollama qwen2.5-coder:14b; top-k 5
rank 1  case:access-control:sb-multiowned:faulty  model score 0.741  CONFIRMED / PROPERTY_VIOLATION_REPLAYED
        1 LLM call (1,308 prompt + 256 completion tokens), 1 try, verifier 14,699 ms
ranks 2-5  not testable (UNSUPPORTED_TARGET, no verdict)
stages total 84,509 ms (scan 3,129, rank 2,363, warmup 19,562, agent 52,027, evidence 7,374)
registry verify from the UI: ok true, exit 0, 1 record, bundle_valid true, revoked false
```

Earlier console runs: `console-20261217-222336-sb-multiowned-fa` (94,382 ms) and
`console-20261218-011557-sb-multiowned-fa` (96,476 ms), both CONFIRMED on rank 1.

Details, page guide and screenshots: [member1/console-handoff.md](member1/console-handoff.md).

Integrity note: the console shows a not-tested, not-testable or failed finding as **unknown** (amber), never as
safe or negative; UNCONFIRMED is shown as "No violation established", and a model score is never a verdict.
