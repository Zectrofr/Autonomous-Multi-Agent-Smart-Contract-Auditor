# P6 case growth: handoff (branch `blockchain/p6-case-growth`)

From `main` at `6c0926e`. Scope: grow the case set toward P6.1's 30 independent base cases, prioritising new
families, newer compilers (0.5.x/0.6.x/0.8.x) and the re-entrancy class, and retry the time-lock family with the
per-step timestamp policy (backlog B4-1). Pushed for review, **not merged**. No recipe was set to REVIEWED; the
lock pins no case file.

## Result

| | before (P4/P5) | after P6 growth |
|---|---|---|
| cases built (pending_review) | 16 | **23** (+7) |
| independent base families | 14 | **21** (12 access-control, 9 re-entrancy) |
| cases on 0.8.x | 0 | **5** |
| accepted (CONFIRMED) | 0 | 0 — every case recipe stays UNREVIEWED by design |

7 new independent families were built, verified and accepted into `pending_review`. None was forced: a case enters
`pending_review` only if **every** faulty + reference replay violates (route A and both fresh route B replays) and
patched + reference gives UNCONFIRMED / NO_VIOLATION_ESTABLISHED. 0 accepted is by design — an UNREVIEWED recipe
can never confirm (your review decision is still pending; sheet `docs/member1/case-review-sheet.md`).

## The 7 new cases (all pending_review)

| case | class | family | solc | source (licence) |
|---|---|---|---|---|
| sb-x-wallet | reentrancy | honeypot-put-collect-timelock | 0.4.25 | SmartBugs Curated (Apache-2.0) |
| sbe-etherstore | reentrancy | sbe:etherstore | 0.8.28 | Solidity by Example hacks (MIT) |
| sbe-delegatecall-1 | access-control | sbe:delegatecall-forward | 0.8.28 | Solidity by Example hacks (MIT) |
| sbe-delegatecall-2 | access-control | sbe:delegatecall-layout | 0.8.28 | Solidity by Example hacks (MIT) |
| eth-fallback | access-control | ethernaut:fallback | 0.8.28 | Ethernaut levels (MIT header) |
| eth-telephone | access-control | ethernaut:telephone | 0.8.28 | Ethernaut levels (MIT header) |
| swc-simple-ether-drain | access-control | swc:simple-ether-drain | 0.4.22 | SWC Registry test_cases (MIT) |

- **sb-x-wallet** is the time-lock family that P4 excluded (B4-1). It now uses the recipe time policy
  `time: {step_delay_s: 60}` and a new evaluator-only `SplitReentrancyDriver.sol` that deposits and withdraws in
  **separate** actor steps, so the deposit's lock (`now > unlockTime`) expires before the re-entrant Collect. A new
  test (`test_p6_cases.TimeLockNeedsThePolicy`) shows the case violates with the policy on both routes, and that
  with the policy removed the routes disagree (route A one timestamp holds the lock; route B's 1 s blocks unlock
  it) — which is exactly the EVIDENCE_CONTRADICTION the shared policy removes. B4-1 is resolved.
- **Three 0.8.x re-entrancy / delegatecall cases** (sbe-*) are the first modern-compiler cases to reach
  pending_review, addressing B4-7. The two delegatecall cases are new defect shapes (unprotected delegating
  fallback; storage-layout collision) with new evaluator-only helpers (`CallForwarder.sol`, `LayoutHijacker.sol`).
- Each new case: faulty source unchanged (only CRLF→LF, recorded `copy_sha256`), a minimal patch, legitimate
  checks, an evaluator-only reference trigger in `verification/reference/cases/`, `family_id`, recipe UNREVIEWED.

## Funnel (run `p6-cases-20261208`, container mode)

| stage | reentrancy | access-control | total |
|---|---|---|---|
| picked | 19 | 25 | 44 |
| compiled | 19 | 24 | 43 |
| recipe_built | 9 | 14 | 23 |
| faulty_confirmed | 0 | 0 | 0 |
| accepted | 0 | 0 | 0 |

status: 23 pending_review, 21 excluded, 0 accepted. Pending by solc major: access-control {0.4: 10, 0.8: 4},
reentrancy {0.4: 8, 0.8: 1}.

New exclusions this round (honest, each with a reason in `verification/cases/manifest.json`):
- `swc-visibility-not-set`: HashForEther has no payable path, so no valid ether-holding initial state and no honest
  legitimate check (the only path needs a winner address ending in 8 zero hex digits).
- `swc-suicide-multitx-feasible`: no owner, roles or payable path; an unprotected selfdestruct of an empty contract
  changes nothing the access-control property observes (no template for pure code destruction).

Both were compile-checked with solc 0.4.24 while authoring (recorded in `picked.json`).

## Sources (public, licence recorded per case)

- SmartBugs Curated `230e649…` (Apache-2.0); SWC Registry `3b6a677…` test_cases (MIT; last revision carrying
  `test_cases/`, removed upstream in 5203160); Solidity by Example hacks `5bcdca0…` (MIT); Ethernaut `d05643a…`
  (MIT file headers; repo LICENSE AGPL-3.0, so only the MIT-headed level files are used); crytic/not-so-smart-
  contracts `020dbdb…` (Apache-2.0) was read but every candidate was the source of a family already represented.
  SmartBugs source files are copied (CRLF→LF) with sha256 recorded; the sbe/ethernaut victims are extracted
  verbatim with the walkthrough comment and the `Attack` contract removed (those are exploit material) — a test
  asserts no `contract Attack` reaches the committed source.

## Leakage

The extended leakage test (`tests/agents/test_p31_jobs.py::PromptHygiene`) now covers all 46 case recipes (23
cases × faulty/patched) and every reference trigger, including the 3 new helper contracts and the 7 new
evaluator-only proposals: no reference name, proposal id, calldata, `evaluator_only` marker or benchmark label
reaches the agent prompt. **Passes.**

## Lock

`verification.lock --check`: LOCK OK. No trusted-set file changed, so the lock was not regenerated. Case files stay
unpinned (unreviewed), as required.

## Tests (container mode, `AMASCA_REQUIRE_TOOLCHAIN=1`, `.venv` Python 3.11)

| suite | result |
|---|---|
| `tests/blockchain` (incl. new `test_p6_cases.py`) | Ran 129 tests in 584.0s, OK |
| `tests/agents` (extended leakage test) | Ran 56 tests in 282.4s, OK (skipped=1, host-only prerelease-solc test) |

(A stale assertion in `tests/agents/test_p3_cases.py` that required every case target to be 0.4.x was updated to
accept the pinned majors 0.4/0.5/0.6/0.8, since P6 added 0.8.x cases.)

## Commands
```bash
python -m verification.cases render
AMASCA_ISOLATION=container python -m verification.cases run --run-id p6-cases-20261208
python -m verification.cases sheet
python -m verification.lock --check
AMASCA_ISOLATION=container AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/blockchain
AMASCA_ISOLATION=container AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/agents
```

## Files
```
verification/cases/{sb-x-wallet,sbe-etherstore,sbe-delegatecall-1,sbe-delegatecall-2,eth-fallback,
                    eth-telephone,swc-simple-ether-drain}/  faulty.sol patched.sol case.json recipe.{faulty,patched}.json   new
verification/reference/cases/{sb-x-wallet,sbe-etherstore,sbe-delegatecall-1,sbe-delegatecall-2,
                    eth-fallback,eth-telephone,swc-simple-ether-drain}.json                                      new
verification/reference/cases/{SplitReentrancyDriver,CallForwarder,LayoutHijacker}.sol                           new
verification/cases/picked.json                                                                                  +7 picked, +2 excluded, p6 sources/selection
verification/cases/manifest.json                                                                                run p6-cases-20261208
tests/blockchain/test_p6_cases.py                                                                               new
tests/agents/test_p31_jobs.py                                                                                   leakage recipe count 32 -> 46
docs/member1/case-review-sheet.md docs/backlog.md                                                               regenerated / B4-1,B4-7
```
Only Member 1 folders were edited.

## Limitations / next
- Still short of P6.1's 30 independent base cases (21 built). Remaining honest families need multi-contract or
  non-single-actor models (DAO, SpankChain, parity wallet library, tx.origin) that the current two templates do
  not cover; a third template (multi-contract / proxy indirection) is the way to add more without near-clones.
- No 0.5.x/0.6.x case reached pending_review (the 0.8.x sbe/ethernaut cases cover the modern-compiler goal;
  0.5.x remains compile-tested only). B4-7 partly addressed.
- **Your decision needed:** review the 23 cases with the sheet, then `cases review <id>`, `lock --write`,
  `cases run`. A case becomes CONFIRMED-capable only once REVIEWED and pinned. Never set REVIEWED without your
  decision.
