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
