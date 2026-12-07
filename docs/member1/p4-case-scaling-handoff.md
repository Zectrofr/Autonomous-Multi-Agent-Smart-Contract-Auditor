# P4 handoff: case scaling

Member 1 (Blockchain & Verification Lead), branch `blockchain/p4-case-scaling` (from `main` at `890131e`), 2026-12-08.
Scope: scale the verifier from 4 fixtures to a real case set (spec p.14), with container isolation (backlog B1-1).
Pushed for review, not merged.

## Summary

| | result |
|---|---|
| Container isolation | built and in use; the case batch ran fully in containers |
| Multi-compiler | 10 pinned solc versions (0.4.11 to 0.8.28), sha256-checked, recorded in `environment_id` |
| Recipe templates | 2 (`reentrancy-honest-solvency/v1`, `access-owner-integrity/v1`); a case is template + `case.json` |
| Case batch | 36 picked → 35 compiled → 16 recipes built → **0 accepted**; 16 `pending_review`, 20 excluded |
| Why 0 accepted | every case recipe is **UNREVIEWED** by design, and an UNREVIEWED recipe can never confirm. Review sheet: `docs/member1/case-review-sheet.md` |

None of the 16 built recipes has been reviewed. No recipe was set to REVIEWED, and the lock pins no case file.

## Docker status

Docker Desktop was stopped at the start of the task; it was started and the engine is up (Docker 29.3.1, 24 CPUs, 16 GB).
Images are pinned by digest and recorded in the isolation record, which is part of `environment_id`:

- `ghcr.io/foundry-rs/foundry@sha256:0c00cb0bda1ab1b91c9a6bf60f4c76c09c1a8870824b6d4718afbabacf6f9a17` (v1.8.1): solc, forge, anvil
- `python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89` (3.12-alpine): RPC allowlist proxy

`AMASCA_ISOLATION=auto|container|host` (default `auto`: container if the engine and images are usable, else host).

| process | container policy |
|---|---|
| solc, forge | `--network none`; inputs mounted read-only; Linux solc mounted read-only from the pinned cache |
| anvil | alone on a per-run `--internal` network (no route out); reachable only through the proxy sidecar, which is published on 127.0.0.1 and forwards only the allowed methods (batches rejected) |
| all | read-only rootfs, tmpfs `/tmp` 512 MB, `--cap-drop ALL`, `no-new-privileges`, uid 1000, 2 GB memory, 2 CPUs, 512 pids, `timeout` entrypoint plus host-side `docker rm -f`; no host home mount, no docker socket, no host environment or secrets |

Finding while building: a published port on an `--internal` network is unreachable from the host, hence the two-container
node + proxy layout. The host-process path stays as a fallback labelled
`HOST-PROCESS FALLBACK: not isolated (no container, no resource or network limits)` in the manifest's environment,
toolchain and decision scope. Host and container runs get different `environment_id`s.

## Multi-compiler

`verification/solc_pins.json` pins 0.4.11, 0.4.15, 0.4.18, 0.4.19, 0.4.22, 0.4.23, 0.4.24, 0.4.25, 0.5.17, 0.8.28:
long version and sha256 for the host binary (solc-select / svm) and the Linux static build. Each sha256 is checked against
`binaries.soliditylang.org` and again before every use. `python -m verification.solc_fetch` fetches them once.
The case's solc is in the recipe (`target.solc`), and the manifest records `toolchain.solc_versions`
(target, its EVM version, proposal and harness) in `environment_id`. EVM version: 0.8.28 → cancun; others use the compiler
default unless the recipe sets one. Standard JSON needs solc ≥ 0.4.11, so two sources pinned to 0.4.2 and 0.4.10
compile with 0.4.11; their provenance says so. Route A deploys the target from verifier-built creation bytecode, so
0.4.x targets run under the 0.8.28 harness.

**Finding: same version number, different compiler.** The binary's own `--version` is what gets recorded, never the pin,
because three official Windows builds differ from the Linux release they share a number with:

| version | Linux release (container) | official Windows build (host) |
|---|---|---|
| 0.4.11 | `0.4.11+commit.68ef5810.Linux.g++` | `0.4.11+commit.68ef5810.mod.Windows.msvc` |
| 0.4.15 | `0.4.15+commit.8b45bddb.Linux.g++` | `0.4.15-nightly.2017.8.10+commit.8b45bddb.Windows.msvc` (a prerelease: rejects `pragma ^0.4.15`) |
| 0.4.24 | `0.4.24+commit.e67f0147.Linux.g++` | `0.4.24+commit.6ae8fb59.Windows.msvc` |

Host mode refuses the 0.4.15 prerelease with a clear `ToolchainMissing` (use container mode). Executable code is identical
in both modes for every case tested; only the metadata trailer differs, and only where the version strings differ.
The first version of this branch recorded the pinned string instead of the measured one. Tests caught it before the PR,
and the batch was re-run after the fix.

## Templates, review gate and lock

- `verification/templates/*.v1.json` hold the accounts, actor model and property; `verification/cases/<id>/case.json`
  holds the target, parameters, setup, legitimate check, provenance and review block. `python -m verification.cases render`
  writes `recipe.faulty.json` / `recipe.patched.json` (`amasca.recipe/v2`).
- New properties: `HONEST-DEPOSITOR-SOLVENCY-02` (generalised re-entrancy solvency: recorded honest balances via getter
  or mapping slot) and `ACCESS-INTEGRITY-02` (owner via getter or storage slot, role set, balance drop).
- A v2 recipe is reviewed only with `review.status == "REVIEWED"` and a non-empty reviewer. The lock pins a case recipe
  and its sources only when reviewed (`verification/lock.py`). An attempt confirms only if the recipe is reviewed and
  pinned; otherwise it ends UNCONFIRMED / EVIDENCE_INCOMPLETE, with `recipe_reviewed` and `recipe_pinned` in the scope.
- To accept a case: fill the sheet, then
  `python -m verification.cases review <id> --reviewer NAME`, `python -m verification.lock --write`,
  `python -m verification.cases run --run-id <id>`.

## Case batch funnel (run `p4-cases-20261208b`, container mode)

Sources: SmartBugs Curated `230e649123477eff332742a59a1c7cc6dc286cab` (Apache-2.0), SolidiFI-benchmark
`72ab2fc54b3f69f86692bbbd327b42659fb73612` (repo MIT; Etherscan host contracts keep their own, unstated licences,
so SolidiFI sources are referenced by path and sha256, never copied). Member 2's `data/` was read only, not edited.

| stage | reentrancy | access-control | total |
|---|---|---|---|
| picked | 18 | 18 | 36 |
| compiled | 18 | 17 | 35 |
| recipe_built | 7 | 9 | 16 |
| faulty_confirmed | 0 | 0 | 0 |
| patched_clean | 0 | 0 | 0 |
| accepted | 0 | 0 | 0 |

Status: 16 `pending_review` (7 reentrancy, 9 access-control), 20 excluded, 0 accepted. The target was about 20 per
class; the real count of built cases is 7 and 9.

**Pending review (16).** For every one: both legitimate-behaviour checks passed; faulty + reference gave
UNCONFIRMED / EVIDENCE_INCOMPLETE only because the recipe is UNREVIEWED (both route B replays and route A showed the
violation, the evidence manifest is valid); patched + reference gave UNCONFIRMED / NO_VIOLATION_ESTABLISHED.

| case | class | family | solc |
|---|---|---|---|
| sb-reentrance | reentrancy | fam:smartbugs:reentrance | 0.4.18 |
| sb-simple-dao | reentrancy | fam:smartbugs:simple-dao | 0.4.11 |
| sb-reentrancy-dao | reentrancy | fam:smartbugs:reentrancy-dao | 0.4.19 |
| sb-reentrancy-simple | reentrancy | fam:smartbugs:reentrancy-simple | 0.4.15 |
| sb-etherstore | reentrancy | fam:smartbugs:etherstore | 0.4.11 |
| sb-privatebank | reentrancy | fam:smartbugs:honeypot-cashout-log | 0.4.19 |
| sb-personal-bank | reentrancy | fam:smartbugs:honeypot-collect-logfile | 0.4.19 |
| sb-incorrect-constructor-name1 | access-control | fam:smartbugs:incorrect-constructor-name | 0.4.24 |
| sb-unprotected0 | access-control | fam:smartbugs:unprotected0 | 0.4.15 |
| sb-multiowned | access-control | fam:smartbugs:multiowned | 0.4.23 |
| sb-wallet-03-wrong-constructor | access-control | fam:smartbugs:wallet-series | 0.4.24 |
| sb-wallet-04-confused-sign | access-control | fam:smartbugs:wallet-series | 0.4.24 |
| sb-wallet-02-refund-nosub | access-control | fam:smartbugs:wallet-series | 0.4.24 |
| sb-arbitrary-location-write | access-control | fam:smartbugs:arbitrary-location-write | 0.4.25 |
| sb-proxy | access-control | fam:smartbugs:proxy | 0.4.24 |
| sb-rubixi | access-control | fam:smartbugs:rubixi | 0.4.15 |

Independent families: 7 reentrancy, 7 access-control (the three wallet cases share one family).

**Excluded (20)**, each with the reason in `verification/cases/manifest.json` → `funnel.exclusions_by_stage`:

| stage | cases | reason (short) |
|---|---|---|
| compiled | sb-parity-wallet-bug-1 | pragma pins 0.4.9, below standard JSON (0.4.11) |
| recipe_built | sb-etherbank, sb-reentrancy-bonus, sb-reentrancy-cross-function, sb-reentrancy-insecure | no honest deposit path (nothing payable or nothing credits users) |
| recipe_built | sb-modifier-reentrancy | defect is token accounting, not ether |
| recipe_built | sb-tokenbank | re-entrant path is owner-only |
| recipe_built | sb-x-wallet | time lock across transactions; route A runs one timestamp (B4-1) |
| recipe_built | sb-spank-chain-payment | signed multi-party channel state, outside the single-actor model |
| recipe_built | sfi-reentrancy-buggy-21, -25, -47 | injected balance mappings are never credited |
| recipe_built | sb-phishable, sb-mycontract, sfi-txorigin-buggy-1, -2 | tx.origin: needs an owner-originated transaction, outside the actor model |
| recipe_built | sb-simple-suicide, sb-mapping-write | no protected owner/balance state or no valid initial state |
| recipe_built | sb-fibonacci-balance | the defect also breaks honest withdraw, so no legitimate check can pass |
| recipe_built | sb-parity-wallet-bug-2 | library-only file; needs the multi-contract deployment |

No case that reached the verifier was excluded; none was forced.

## Fixes found by the batch

- **Replay determinism.** Anvil used wall-clock block timestamps, so two replays of the same sequence could differ in
  gas (a cold vs warm timestamp-dependent path), giving `EVIDENCE_CONTRADICTION` on `sb-privatebank` patched in the
  first unreviewed run. Anvil now starts at a fixed genesis timestamp (`1_700_000_000`, the instant route A warps to) and
  `recipe.deploy()` sets a 1 s block interval as an audited setup call. Both replays then gave identical digests.
- **sb-unprotected0** legitimate check named the commented-out `changeOwner_fixed`; fixed to `changeOwner`.
- **Measured compiler version** (above): builds recorded the pinned version string; now the binary's own report.
- **Registry in container mode**: the local `AuditRegistry` node persists its chain with `anvil_dumpState` /
  `anvil_loadState`, which the proxy blocked. Trusted callers can now add methods (`Anvil(extra_methods=...)`);
  verification attempts never do.

## Reference triggers and leakage

Reference triggers live in `verification/reference/cases/` (16 proposals with `"evaluator_only": true`, plus
`ReentrancyDriver.sol`, `OriginSlotWriter.sol`, `BonusCodeWriter.sol`). The leakage test builds the agent prompt for
every case recipe and checks that no reference name, proposal id, description, calldata, the `evaluator_only` key or the
SmartBugs `// <yes> <report>` label reaches it. The agent now strips those benchmark label lines from target source
(`agent/bounded.py: prompt_source`).

## Files

```
verification/  sandbox.py rpc_proxy.py solc_fetch.py solc_pins.json cases.py           new
               properties/honest_solvency.py properties/access_integrity.py            new
               templates/ cases/ reference/cases/                                      new
               toolchain.py compiler.py chain.py recipe.py forge_route.py attempt.py
               abi.py proposal.py legitimate.py lock.py trusted_set.py
               properties/__init__.py trusted_set.lock.json                            changed
evidence/validate.py                                                                   unpinned case source allowed when scope says so
contracts/registry.py                                                                  registry node may persist state in container mode
agent/bounded.py                                                                       benchmark labels stripped from prompts
tests/blockchain/test_p4_cases.py                                                      new
tests/blockchain/test_p12_replay.py test_p13_integrity.py test_fixtures_anvil.py       audit/scope expectations
tests/agents/test_p31_jobs.py                                                          leakage test extended
docs/member1/p4-case-scaling-handoff.md docs/member1/case-review-sheet.md docs/backlog.md
```

Only Member 1 folders were edited.

## Commands

```bash
python -m verification.solc_fetch                                  # pinned solc, host + Linux builds
python -m verification.cases render                                # case.json -> recipe.{faulty,patched}.json
AMASCA_ISOLATION=container python -m verification.cases run --run-id <id>
python -m verification.cases sheet                                 # review sheet from the manifest
python -m verification.lock --check
AMASCA_ISOLATION=host|container AMASCA_REQUIRE_TOOLCHAIN=1 AMASCA_REQUIRE_CONTAINER=1 \
  python -m unittest discover -s tests/blockchain -v
AMASCA_ISOLATION=host|container AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/agents -v
```

## Tests

Real output, 2026-12-08, Docker engine up, `AMASCA_REQUIRE_TOOLCHAIN=1 AMASCA_REQUIRE_CONTAINER=1`:

| suite | host mode | container mode |
|---|---|---|
| `tests/blockchain` (incl. 16 new in `test_p4_cases.py`) | Ran 109 tests in 427.5s, OK | Ran 109 tests in 442.5s, OK |
| `tests/agents` (incl. the extended leakage test) | Ran 35 tests in 200.6s, OK | Ran 35 tests in 221.8s, OK |
| `python -m verification.lock --check` | LOCK OK (36 entries; no case files, none reviewed) | |

The first full run of this branch failed: 2 failures + 3 errors (host) and 2 + 2 (container) in blockchain, 2 errors in
agents (container). The causes were the recorded-vs-measured compiler version, review-gate test copies outside the repo,
the registry's blocked state calls, and the lock test running before the new files were committed. All were fixed, then
the suites were re-run in full.

Batch evidence check: after run `p4-cases-20261208b`, `evidence.validate` re-run on all 32 attempt directories
(16 cases × faulty / patched): 0 errors. Every built case: both legitimate checks passed, faulty UNCONFIRMED /
EVIDENCE_INCOMPLETE with every route B replay and route A violated, patched UNCONFIRMED / NO_VIOLATION_ESTABLISHED.

`test_p4_cases.py` covers:
- the container gate (P1 fixture confirms in a container, pinned image recorded, host fallback labelled with its
  own `environment_id`, proxy blocks management methods, Anvil has no egress, solc/forge have no network);
- per-solc compiles for every case version plus 0.5.17 and 0.8.28 (measured version recorded, wrong and unpinned
  versions refused, host prerelease refused, host and container executable code identical);
- the review gate (an unreviewed copy and a reviewed-but-unlocked copy both stay UNCONFIRMED; only reviewed case files
  are locked; rendered recipes match `case.json`);
- one case per class end to end (pending review);
- manifest and funnel reconciliation.

## Limitations

- **No case is accepted.** All 16 built recipes are UNREVIEWED. The funnel stops at `recipe_built` until a reviewer
  works through `docs/member1/case-review-sheet.md` (B4-2).
- All built cases are SmartBugs 0.4.x. 0.5.17 and 0.8.28 are covered by compile tests only (B4-7). SolidiFI gave no
  usable case: its injected snippets are never funded by honest users or need tx.origin.
- Below the ~20-per-class target: 7 reentrancy and 9 access-control built.
- Time-dependent cases are out of scope until both routes share a per-step timestamp policy (B4-1).
- Excluded picks were judged and compile-checked while authoring; their sources are not in the repository (B4-3).
- Case recipes are not yet approved targets for the agent pipeline (B4-4).
- Container overhead is about 2-4 s per container start; the 16-case batch takes about 25 minutes (B4-5).

## Next step

Review the 16 cases on the sheet, mark the accepted ones, regenerate the lock and re-run the batch to get the first
accepted set. Then wire the case recipes into `agent/targets.py` and integrate Member 2's scanner and ranker.
