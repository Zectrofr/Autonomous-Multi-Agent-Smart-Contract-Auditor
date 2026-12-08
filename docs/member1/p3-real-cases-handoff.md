# P3 real cases — handoff (branch `agents/p3-real-cases`)

Wires the 16 curated case recipes into the agent pipeline, adds a per-step timestamp policy,
signs every registry and actor transaction with verifier-held keys, exports a run's execution
evidence for the data side, and proves the whole path end to end with a real local-LLM run in
container isolation.

All verifier runs that produce evidence used `AMASCA_ISOLATION=container` (pinned-digest
images, no network for solc/forge, Anvil behind the RPC allowlist proxy).

## Steps done

### Step 0 — repo setup
- PR #6 merged into `main` with a merge commit.
- `main` branch protection: `require_last_push_approval=true`, `enforce_admins=false`, all other
  settings unchanged (set via `gh api`, JSON printed to the run log).
- `docs/CONTRIBUTING-member2.md` added (Member 2 works on `member2/*` branches, opens a PR, merges
  only after code-owner approval; shared-interface changes need both members). Shared root doc,
  created in this PR.
- Branch `agents/p3-real-cases` cut from the new `main`.

### Step 1 — case recipes as approved targets (B4-4)
- `agent/targets.py`: approved targets = the four P1 fixtures **plus** every
  `verification/cases/*/recipe.*.json`. Findings join to targets by **source sha256 + category
  only** — never by filename or contract name.
- `agent/scan.py`: each case's `faulty.sol` and `patched.sol` is scanned with Slither on that
  case's pinned solc, in container mode (`amasca/slither:0.11.6`, pinned digest) with a per-file
  status (`failed` / `zero_findings` / `findings`).
- The agent prompt carries no reference triggers, no dataset label comments, and no case review /
  why-fix text: `agent/bounded.py` strips all comments (keeping line numbers) and the leakage test
  in `tests/agents/test_p31_jobs.py` was extended to assert this.
- An UNREVIEWED recipe still cannot CONFIRM: when its replays are violated the report shows
  **"replays violated, pending review"**, never CONFIRMED.

### Step 2 — per-step timestamp policy (B4-1)
- One policy shared by route A and route B. Route A emits audited `vm.warp` steps; route B sets a
  fixed block-time interval (`anvil_setBlockTimestampInterval`) or a recipe-declared `step_delay_s`.
  Proposals cannot set time (rejected). Both routes advance identically and stay deterministic
  (`tests/blockchain/test_p3_timestamp.py`).
- **Unresolved:** the time-lock *case recipes* themselves were not built — see below.

### Step 3 — signed registry and actor transactions (B1-2, B3-2)
- New `verification/keystore.py`: verifier-held signing keys in a gitignored `.keystore/`. A
  private key never leaves it — not logged, not in `repr`, not in any artifact.
- The registry admin and issuer (`contracts/registry.py`) and the verifier's actor
  (`verification/chain.py`) now submit `eth_sendRawTransaction` signed by those keys. **No unlocked
  dev account signs.** The window policy recovers the raw sender and still requires it to be the
  actor; attribution, the setup audit and two-replay determinism are unchanged.
- `tests/blockchain/test_p3_signing.py` covers it; the window uses `eth_sendRawTransaction` only
  (no `eth_sendTransaction`). Groundwork for the Sepolia registry (X2).

### Step 4 — evidence export
- `python -m evidence.export --run-id <id>` writes `artifacts/<run_id>/export/attempts.jsonl` (one
  AttemptResult per line, exactly the ten shared fields, read from each attempt's canonical
  `attempt_result.json`) and `index.json`, a sidecar with `case_id`, `family_id`, the recipe review
  status, and the manifest path and validity.
- It emits **no labels** and passes UNCONFIRMED / TIMEOUT / REJECTED / NOT_TESTED through verbatim:
  none is turned into a negative. This is the input for Member 2's ReviewedLabel pipeline. Nothing
  is written under Member 2's folders.

### Step 5 — real end-to-end run (container isolation, local Ollama)
`python -m agent.demo --run-id demo-p3b --provider ollama --model qwen2.5-coder:7b --max-jobs 40
--max-tries 3 --time-s 180 --registry-dir .registry-demo-p3b`, over all 20 approved targets
(4 fixtures + 16 cases), at the branch head.

Why `demo-p3b`: the first run (`demo-p3`) was made before a docstring-only edit to
`verification/keystore.py`, which changed that trusted file's pinned hash. Its manifests therefore
no longer validate against this branch's lock, so the run was repeated at the head. The outcomes
and token counts came out identical; the numbers below are from `demo-p3b`. Bounded budget:
**3 tries per job**; total wall time is bounded by max-jobs × (per-job time-s + verify), i.e. the
run is capped, not open-ended.

Honest results (exit 0 = evidence verifies against the registry; it says nothing about how many
findings were confirmed):

- Model `qwen2.5-coder:7b`; 108 LLM calls / 108 tries; 104,500 prompt + 25,866 completion tokens.
- Wall time 1,543,917 ms (~25.7 min; 1,612 s including report and registry); verifier
  780,355 ms (~13.0 min).
- 36 agent jobs: 34 DONE, 2 FAILED (both `sb-proxy`).
- Outcomes over 316 findings: **1 CONFIRMED** (the reviewed access-control fixture),
  **2 "replays violated, pending review"** (UNREVIEWED cases `sb-multiowned.faulty`,
  `sb-unprotected0.faulty` — a violation was replayed but an unreviewed recipe cannot CONFIRM),
  24 other UNCONFIRMED, 4 COMPILATION_FAILED, 4 POLICY_REJECTED, 1 ENVIRONMENT_FAILURE,
  8 NOT_SCHEDULED, 272 UNSUPPORTED_TARGET (scanner checks with no property oracle).
- Registry: 36 records committed by the signed issuer; `python -m agent.report --run-id demo-p3b
  --registry-dir .registry-demo-p3b verify` → `"ok": true`, no problems.
- Evidence check: `evidence.validate` over all 116 attempt manifests of `demo-p3b`. VALID: 56,
  covering every attempt whose evidence is complete (the 1 CONFIRMED, 47 NO_VIOLATION_ESTABLISHED,
  4 EVIDENCE_CONTRADICTION, and 4 EVIDENCE_INCOMPLETE). INVALID: 60, every one an attempt that
  never produced complete evidence (20 COMPILATION_FAILED, 23 POLICY_REJECTED, 8 NOT_SCHEDULED,
  6 ENVIRONMENT_FAILURE, and 3 EVIDENCE_INCOMPLETE with no route-B replay). None of those is
  counted as a confirmation or as a negative.
- Export: `python -m evidence.export --run-id demo-p3b` → 316 AttemptResults in
  `attempts.jsonl` plus `index.json`.

What this shows: the container scanner surfaced real reentrancy / access-control findings on the
case sources; the ranker ordered them; the bounded local agent proposed exploits; the independent
verifier replayed them twice and the oracle judged. The one CONFIRMED is a reviewed fixture; the
two pending-review cases are exactly the designed gate — a real violation held back from CONFIRMED
because the recipe is UNREVIEWED. A 7B local model confirmed none of the unreviewed cases on its
own, which is an honest negative, not a safety claim.

## Unresolved
- **Time-lock case recipes (B4-1).** The timestamp infrastructure landed and is tested, but the
  new time-lock cases themselves were not built: authoring the separated deposit/withdraw reference
  trigger was blocked, so no recipe/patch/evaluator-only trigger was added for the time-lock
  exclusions (`sb-x-wallet`, the Put/Collect honeypots). Per the time-box this was not retried.
  Nothing was added to the review sheet because no new case was produced.
- **`sb-proxy` FAILED (2 jobs).** `sb-proxy.faulty` exhausted retries on an EVIDENCE_CONTRADICTION
  and `sb-proxy.patched` hit an ENVIRONMENT_FAILURE under container load. Both are honest
  non-results (never negatives). Worth a single clean re-run in isolation before review.
- **Four COMPILATION_FAILED / four POLICY_REJECTED** among the case jobs are the local 7B model's
  own invalid or disallowed proposals, not verifier faults.

## Commands
```
# scan + rank + bounded agent + verifier + registry, container isolation
AMASCA_ISOLATION=container python -m agent.demo --run-id <id> --provider ollama \
    --model qwen2.5-coder:7b --max-jobs 40 --max-tries 3 --time-s 180
# export the evidence for the data side
python -m evidence.export --run-id <id>
# suites
python -m unittest discover -s tests/blockchain -v
python -m unittest discover -s tests/agents -v
python -m verification.lock --check
```

## Tests

Real output, 2026-12-08, at the branch head, Python 3.11 (`.venv`), Docker engine up,
`AMASCA_REQUIRE_TOOLCHAIN=1` (plus `AMASCA_REQUIRE_CONTAINER=1` for container blockchain):

| suite | host mode | container mode |
|---|---|---|
| `tests/blockchain` | Ran 118 tests in 490.0s, OK | Ran 118 tests in 445.5s, OK |
| `tests/agents` | Ran 44 tests in 197.5s, OK | Ran 44 tests in 207.5s, OK (skipped=1: the host-only prerelease-solc scan test) |
| `python -m verification.lock --check` | LOCK OK | |
| evidence check on `demo-p3b` | 116 manifests: all 56 with complete evidence VALID; 60 incomplete attempts INVALID as expected (see Step 5) | |

Note: the system `python` here is 3.10 and has no `eth_account` (needed by the signing code since
Step 3); run the suites with the project's `.venv` Python 3.11.

## Next steps for Member 1 (from the guide)
- Review the 16 case recipes with `docs/member1/case-review-sheet.md` (your decision), then
  `python -m verification.cases review <case_id> --reviewer NAME`, `python -m verification.lock
  --write`, and re-run; a reviewed faulty case whose replays violate will then CONFIRM.
- Build the time-lock case recipes (B4-1) once the reference trigger can be authored, and add the
  0.5 / 0.8 cases (B4-7).
- Integrate Member 2's scanner (`auditor/`) and ranker (`triage/`) through Finding /
  RankedCandidate, and retire `agent/scan.py` + `agent/heuristic.py`.
- X2: point the signed registry at Sepolia using the same verifier-held keys (fund via a faucet,
  not `anvil_setBalance`).
- Re-run `sb-proxy` in isolation and fold its result into the next review pass.
