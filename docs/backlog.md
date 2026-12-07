# Backlog (deferred, not blocking the pipeline)

Logged instead of done, per the build-first rule. Integrity rules are never deferred; nothing here weakens a verdict.

## Member 1 (verification)

| id | item | from |
|---|---|---|
| B1-1 | Run Anvil / forge in isolated workers with process, memory, disk and network limits and a restricted RPC proxy (spec p.4). Today they are host processes; the method policy lives in the Python client. | P1.1, P1.2, P1.3 |
| B1-2 | Send window transactions as raw transactions signed by a verifier-held key instead of Anvil's unlocked dev account. | P1.1 |
| B1-3 | Sign the evidence manifest (and later commit it to the registry); today it proves internal consistency only. | P1.2 |
| B1-4 | Record the lock's own sha256 in each manifest, so a bundle can be validated against the lock it was produced under after a deliberate lock regeneration (today validation uses the current lock, so old bundles turn INVALID). | P1.3 |
| B1-5 | Unpinned recipes (recipe copies outside the lock) can run but never confirm. Consider requiring an explicit opt-in flag for them. | P1.3 |
| B1-6 | `verification.redecide` re-derives each replay from its files but does not re-run the oracle's `evaluate()` on `observations.json`; add that. | P1.3 |
| B1-7 | Independent validation runs in a separate process from a fresh copy, but from the same checkout. Run it from a clean clone or a second machine. | P1.3 |
| B1-8 | Window budget is checked after each step; a single hung RPC is bounded only by the client's 60 s HTTP timeout. Add a per-call deadline. | P1.3 |
| B1-9 | On a forge timeout only the forge process is killed; child solc processes may outlive it briefly on Windows. Kill the process tree. | P1.3 |
| B1-10 | ABI encoder supports only `address`, `uint256` and `bool`. | P1.1 |
| B1-11 | P1.3 suite takes about 2.5 min (full blockchain suite about 3.8 min); share Anvil-free cases or parallelise if it slows the loop. | P1.3 |

## Member 1 (P3 pipeline)

| id | item | from |
|---|---|---|
| B3-1 | `agent/app.py` is a standard-library placeholder page. Replace it with the planned TypeScript frontend over a small API (joint decision with Member 2). | P3.3 |
| B3-2 | The registry signs with Anvil's unlocked dev accounts (same as B1-2) and persists through `anvil_dumpState` / `anvil_loadState`. Use a verifier-held issuer key and signed raw transactions. | P3.3 |
| B3-3 | Agent workers are host processes (B1-1 still open). Model output only reaches the verifier as data-only proposals plus Solidity that the P1 policy compiles and checks, but solc and forge still run unsandboxed. | P3.2 |
| B3-4 | A resumed try that adopts a finished attempt does not re-add that try's token counts to the job totals (they stay in the AttemptResult and completion.json). | P3.2 |
| B3-5 | Every try copies the whole trusted set and runs route A plus two replays (about 20-30 s). Fine for fixtures; profile before scaling. | P3.2 |
| B3-6 | Fixture-seed findings get a constant heuristic score (0.5). Replace the heuristic with the trained ranker once reviewed labels exist (P4). | P3.1 |
| B3-7 | Uploads in the minimal view are scanned only; testing an arbitrary contract needs a recipe (setup, actor model, property) for it. | P3.3 |
