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

Expected report lines (lead fills from the real 14B run; the e2e handoff recorded CONFIRMED on t1 for this
case under 14B, container mode):

```
- Approved targets with this source sha256: sb-multiowned.faulty [AUTO_VALIDATED]
| rank | finding | scanner/check | category | model score | test status | verdict / reason_code |
| <r>  | `case:access-control:...` | case-seed/- | access-control | <score> | tested: case recipe | CONFIRMED / PROPERTY_VIOLATION_REPLAYED |
```

<!-- LEAD: paste the real findings table + stage timings from artifacts/demo-multiowned-faulty/report.md (14B run). -->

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

Expected report lines (lead fills from the real 14B run; the e2e handoff recorded UNCONFIRMED /
NO_VIOLATION_ESTABLISHED across 3 tries for the patched case):

```
- Approved targets with this source sha256: sb-multiowned.patched [AUTO_VALIDATED]
| <r> | `case:access-control:...` | case-seed/- | access-control | <score> | tested: case recipe | UNCONFIRMED / NO_VIOLATION_ESTABLISHED |
```

<!-- LEAD: paste the real findings table + stage timings from artifacts/demo-multiowned-patched/report.md (14B run). -->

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
# real 14B command (lead fills the report lines from the real run):
python -m pipeline.run --contract docs/demo/RewardPool.sol \
    --run-id demo-rewardpool --provider ollama --model qwen2.5-coder:14b \
    --top-k 5 --max-tries 3 --time-s 180
```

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
python -m evidence.labels verify
```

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

| contract | join | recipe kind | expected outcome |
|---|---|---|---|
| sb-multiowned faulty | source sha256 + access-control | case recipe (AUTO_VALIDATED) | CONFIRMED |
| sb-multiowned patched | source sha256 + access-control | case recipe (AUTO_VALIDATED) | UNCONFIRMED / NO_VIOLATION_ESTABLISHED |
| RewardPool (fresh) | generator fallback (no case recipe) | generated recipe (UNREVIEWED) | replays violated, pending review -> CONFIRMED only after v2 accept |
