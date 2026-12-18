# Backlog (deferred, not blocking the pipeline)

Logged instead of done, per the build-first rule. Integrity rules are never deferred; nothing here weakens a verdict.

## Member 1 (verification)

| id | item | from |
|---|---|---|
| B1-1 | **Done in P4** (`verification/sandbox.py`): solc, forge and Anvil run in pinned-digest containers with memory/CPU/pids/time limits, read-only rootfs, no network for solc/forge, and Anvil reachable only through an allowlisting RPC proxy. Host processes remain as the labelled fallback. Open: disk quota (tmpfs size only) and a warm worker pool (B4-5). | P1.1, P1.2, P1.3 |
| B1-2 | Send window transactions as raw transactions signed by a verifier-held key instead of Anvil's unlocked dev account. | P1.1 |
| B1-3 | Sign the evidence manifest (and later commit it to the registry); today it proves internal consistency only. | P1.2 |
| B1-4 | Record the lock's own sha256 in each manifest, so a bundle can be validated against the lock it was produced under after a deliberate lock regeneration (today validation uses the current lock, so old bundles turn INVALID). | P1.3 |
| B1-5 | Unpinned recipes (recipe copies outside the lock) can run but never confirm. Consider requiring an explicit opt-in flag for them. | P1.3 |
| B1-6 | `verification.redecide` re-derives each replay from its files but does not re-run the oracle's `evaluate()` on `observations.json`; add that. | P1.3 |
| B1-7 | Independent validation runs in a separate process from a fresh copy, but from the same checkout. Run it from a clean clone or a second machine. | P1.3 |
| B1-8 | Window budget is checked after each step; a single hung RPC is bounded only by the client's 60 s HTTP timeout. Add a per-call deadline. | P1.3 |
| B1-9 | On a forge timeout only the forge process is killed; child solc processes may outlive it briefly on Windows. Kill the process tree. | P1.3 |
| B1-10 | ABI encoder supports `address`, `uint256`, `bool` and (P4) dynamic `bytes`. Still missing: `string`, arrays, fixed `bytesN`, other int widths. | P1.1 |
| B1-11 | P1.3 suite takes about 2.5 min (full blockchain suite about 3.8 min); share Anvil-free cases or parallelise if it slows the loop. | P1.3 |

## Member 1 (P3 pipeline)

| id | item | from |
|---|---|---|
| B3-1 | `agent/app.py` is a standard-library placeholder page. Replace it with the planned TypeScript frontend over a small API (joint decision with Member 2). | P3.3 |
| B3-2 | The registry signs with Anvil's unlocked dev accounts (same as B1-2) and persists through `anvil_dumpState` / `anvil_loadState`. Use a verifier-held issuer key and signed raw transactions. | P3.3 |
| B3-3 | Agent workers are host processes (B1-1 now covers solc/forge/Anvil; the agent process itself is not containerised). Model output only reaches the verifier as data-only proposals plus Solidity that the P1 policy compiles and checks, but solc and forge still run unsandboxed. | P3.2 |
| B3-4 | A resumed try that adopts a finished attempt does not re-add that try's token counts to the job totals (they stay in the AttemptResult and completion.json). | P3.2 |
| B3-5 | Every try copies the whole trusted set and runs route A plus two replays (about 20-30 s). Fine for fixtures; profile before scaling. | P3.2 |
| B3-6 | Fixture-seed findings get a constant heuristic score (0.5). Replace the heuristic with the trained ranker once reviewed labels exist (P4). | P3.1 |
| B3-7 | Uploads in the minimal view are scanned only; testing an arbitrary contract needs a recipe (setup, actor model, property) for it. | P3.3 |

## Member 1 (P4 case scaling)

| id | item | from |
|---|---|---|
| B4-1 | **Done (P3 real-cases + P6 growth).** Per-step timestamp policy shared by route A (audited vm.warp) and route B (block interval) landed in P3; proposals cannot set time. P6 built the first time-lock case on it: `sb-x-wallet` with `time: {step_delay_s: 60}` and a split deposit/withdraw evaluator trigger, now pending_review. | P4 |
| B4-2 | All 16 case recipes are UNREVIEWED, so the batch accepts none. Review them with `docs/member1/case-review-sheet.md`, then `cases review`, `lock --write`, `cases run`. A second reviewer before the set is frozen for P6 is recommended. | P4 |
| B4-3 | Excluded picks were compile-checked once while authoring; their sources are not in the repository. Re-run those checks from a pinned dataset fetch inside `verification.cases run`. | P4 |
| B4-4 | The case set is not wired into the agent pipeline yet (`agent/targets.py` reads only `verification/recipes/`). Add case recipes as approved targets once the scanner integration lands. | P4 |
| B4-5 | Container mode starts three containers per Anvil replay (node, proxy, network) and one per solc/forge call; about 2-4 s overhead each. Reuse a warm worker pool if the batch grows. | P4 |
| B4-6 | SolidiFI host contracts have an ambiguous licence ("retain their original licenses"); their sources are referenced by path and sha256 only, never copied. | P4 |
| B4-7 | **Partly done (P6 growth):** 5 cases on 0.8.x now pending_review (sbe-etherstore re-entrancy; sbe-delegatecall-1/2, eth-fallback, eth-telephone access-control). 0.5.x still compile-tested only — no 0.5.x corpus file offered an honest single-actor deposit path. | P4 |

## Member 1 (P5 model comparison)

| id | item | from |
|---|---|---|
| B5-1 | **Done (p5-fix-losses):** fixed actor gas price + recorded gas allowance; spendable = funding_wei on both routes. Route A (forge) and route B (signed raw txs on Anvil) disagree on funds: a proposal that spends the actor's whole `funding_wei` runs in route A but route B is refused ("Insufficient funds for gas * price + value") and the attempt becomes ENVIRONMENT_FAILURE. Either run route B at zero gas price or reserve gas in the policy and reject over-budget value in both routes. | P5 |
| B5-2 | **Done (p5-fix-losses):** prompt v2 + worked example; only integer value_wei is normalised. Rejections 41 → 7 in the 14B re-run. Over a third of agent attempts are POLICY_REJECTED for proposal format (`value_wei` as a number, `'1 ether'` literals, `uint` vs `uint256`, non-JSON replies). Add a worked example to the prompt and feed the rejection reason into the next try. | P5 |
| B5-3 | **Done (p5-fix-losses):** no violation + only window_trace_touches_target failed → NO_VIOLATION_ESTABLISHED, checks kept. A route B replay whose window never touches the target (`window_trace_touches_target` false) is reported as EVIDENCE_CONTRADICTION / EVIDENCE_INCOMPLETE, lumping "proposal missed the target" with real contradictions. Consider a distinct explanation in the manifest. | P5 |
| B5-4 | Ollama "token repeat limit reached" aborts (7B on sb-proxy) are recorded as ENVIRONMENT_FAILURE. Record the provider abort distinctly in the manifest; optionally tune sampling (repeat penalty) with a fresh baseline. | P5 |
| B5-5 | **Done** (agents/p5-job-outcome): Job outcome (`agent/bounded._pick_outcome`) reports the last try's verdict, so a replay-violated try on an unreviewed recipe is hidden by a later no-violation try (demo-p5-fix-14b: 6 jobs with a replay-violated try, 2 by job outcome). Keep the strongest evidence or stop the job after replays violate; then update `agent.compare`. | P5 fix |
| B5-6 | 6 remaining POLICY_REJECTED are `"1 ether"` in value_wei (14B). Feed the exact rejection back with the allowed form; never guess units. | P5 fix |

## Member 1 (P6 paired variants)

| id | item | from |
|---|---|---|
| B6-1 | Variants never rename public ABI names (functions, events, public state), since recipe signatures, property getters and reference calldata depend on them. A selector-aware rewrite of recipe + reference would allow ABI-level renaming. | P6.1 |
| B6-2 | Inlining covers parameterless modifiers only (where last in the list); private-function inlining is not implemented. | P6.1 |
| B6-3 | Variant recipes are not in the lock, so a variant can never confirm even after its base case is reviewed. Decide whether reviewing a base case also pins its accepted variants before P6.2. **Done** on `blockchain/p6-variant-pinning`: `verification.cases review` pins accepted variants whose evidence still matches (see `docs/member1/p6-variant-pinning-handoff.md`). | P6.1 |
| B6-4 | The generator takes a fresh solc AST after each rewrite (several container solc calls per source); fine at 46 variants, batch it if the set grows. | P6.1 |
| B6-5 | Route B attribution `target_runtime_code_matches_build` compares the deployed runtime code with the build's runtime code, so a target with `immutable` variables fails it (EVIDENCE_CONTRADICTION). Found by the P6.3 challenge cells (worked around by keeping the helper address in storage). Masking immutable references from the build's immutableReferences would allow such targets; trusted-file change, needs review and a lock rewrite. | P6.3 |
| B8-1 | Console (2026-12-18 UX pass): DataTable controlled sort (Runs header sort via URL); full hashes in print for HashChip / JsonViewer / SourcesFootnote outside the run pages; actor funding shown in ether as well as wei; sticky replay bar over the result-meaning card top border at 1366. Closed 2026-12-18 in the console completion pass (header sort via the URL, full hashes in print, amounts in ETH with raw wei on hover, sticky bar scroll offset). | P8.1 |
