# X1 preparation: handoff (branch `blockchain/x1-prep`)

Scope: the X1.1 groundwork the guide (p.22) allows **without an archive RPC** — an eligibility shortlist, a
per-incident recipe schema that reuses the P1 trusted oracle, and a fork-replay harness skeleton that refuses
cleanly until an archive endpoint is provided. No incident was replayed; no network call was made. X1 results, when
they exist, are kept **separate from the frozen headline results** (every record carries `stratum: "x1"`).

## What was built
- `verification/x1/incidents.json` — 10 DeFiHackLabs incidents in the two supported classes (4 access-control,
  6 re-entrancy), ranked by how self-contained the on-chain reproduction is. Each has chain, pinned fork block,
  victim address, loss (where the PoC states it), attack tx (where the PoC records it), the PoC repo path and its
  sha256, a property sketch, and a self-contained note. Source pinned to revision
  `def3b01fd63d10013dcb24da03d7ed64b19d199a` (Apache-2.0). No exploit source is copied into this repo; PoCs are
  referenced by path + sha256 only.
- `verification/x1/schema.py` — offline validation for the shortlist and for an `amasca.x1-recipe/v1` recipe
  (class → trusted oracle, evaluator-only reference, unprivileged actor model, `stratum: x1`).
- `verification/x1/run.py` + `__main__.py` — `python -m verification.x1 list` and
  `python -m verification.x1 run --incident <id> [--fork-url URL]`.
  - Without `--fork-url` or `$ARCHIVE_RPC_URL`: **refuses cleanly, exit 2**, no node started.
  - With a URL: requires container isolation, opens the pinned fork through the read-only RPC proxy, and confirms
    the victim has code at the block (X1.1 archive-read check). The reference replay (X1.2) and blind run (X1.3)
    are **not implemented**; the harness exits 3 ("prepared, not implemented") so no run is ever mistaken for a
    CONFIRMED result. The fork URL is read only by the trusted harness; generated code never receives it.
- `tests/blockchain/test_x1_prep.py` — 16 tests: shortlist schema, class→oracle mapping, provenance, rejection of
  malformed incidents, recipe validation (wrong property, unknown oracle, non-evaluator reference, impersonation),
  and the clean refusal / unknown-incident / offline-list paths. **No network, no containers.**

## Verified, not invented
Every `poc_sha256` in `incidents.json` was recomputed against the checked-out PoC at the pinned revision and
matches; every `victim` address appears in its PoC file; every `fork_block` matches the PoC's `createSelectFork`.
Two PoCs (Visor, Bacon) record no attack-tx in-file, so `attack_tx` is `null` with a note — not guessed.

## Shortlist (rank = most self-contained first)
| rank | id | class | chain | block | victim |
|---|---|---|---|---|---|
| 1 | x1-stead-20250629 | access-control | arbitrum | 352509407 | 0xf9FF…7596 |
| 2 | x1-gax-20240711 | access-control | bsc | 40375924 | 0xdb4b…822b |
| 3 | x1-erc20transfer-20241022 | access-control | mainnet | 21019771 | 0x43Dc…8fAa |
| 4 | x1-gfox-20240510 | access-control | mainnet | 19835924 | 0x11A4…86B6 |
| 5 | x1-smoofsstaking-20240228 | reentrancy | polygon | 54056707 | 0x757C…1A3C |
| 6 | x1-game-20240211 | reentrancy | mainnet | 19213946 | 0x52d6…DBD6 |
| 7 | x1-starsarena-20231007 | reentrancy | avalanche | 36136405 | 0xA481…8CeC |
| 8 | x1-visor-20211221 | reentrancy | mainnet | 13849006 | 0xC9f2…14ef |
| 9 | x1-bacon-20220305 | reentrancy | mainnet | 14326931 | 0xb891…1F62 |
| 10 | x1-n00d-20221026 | reentrancy | mainnet | 15826379 | 0x3561…2E08 |

Ranks 1–4 (access-control) are the cleanest: a single victim, one pinned block, no flash loan or AMM swap.
Re-entrancy ranks 5–7 are ETH/NFT-denominated and nearly as clean; ranks 8–10 add ERC777/ERC1820 hooks or AMM
pricing. SMOOFSStaking (5) and SuperRare-style PoCs use `vm.prank`/`deal`/`etch` shortcuts that X1.1 must replace
with reconstructed pre-state rather than granted privileges.

## What I need from you (repo owner) to run X1.2/X1.3
1. **An archive RPC provider and plan.** The harness needs historical archive reads (`eth_getProof`,
   historical `eth_call`/`eth_getStorageAt`) at the pinned block for each chain used. The shortlist spans
   mainnet, bsc, polygon, avalanche, arbitrum, base, optimism — pick which chains to support first (ranks 1–4
   need arbitrum, bsc and mainnet only). Options to decide between: a paid archive endpoint (Alchemy/Infura/
   QuickNode archive tier), a self-hosted archive node, or scoping X1 to mainnet-only for one incident.
2. **How the endpoint is passed.** Plan is `$ARCHIVE_RPC_URL` read by the trusted harness only, forwarded to the
   forked node through the existing read-only proxy; credentials never reach generated code. Confirm this is
   acceptable, or name a different secret path (e.g. a per-chain var).
3. **Which incident(s) to commit to.** The guide's minimum is one incident replayed twice; target three. I
   recommend starting with ranks 1–3 (all access-control, cheapest to fork) to clear X1.1/X1.2, then one
   re-entrancy case (rank 5 or 6) for class coverage.
4. **Contamination decision.** These 10 incidents must stay out of training/retrieval/generation context for the
   blind X1.3 run. None is a case recipe family today, but confirm before any model work consumes DeFiHackLabs.

## Commands
```bash
python -m verification.x1 list
python -m verification.x1 run --incident x1-stead-20250629            # refuses: no ARCHIVE_RPC_URL
ARCHIVE_RPC_URL=https://… AMASCA_ISOLATION=container python -m verification.x1 run --incident x1-stead-20250629
python -m unittest tests.blockchain.test_x1_prep -v                   # 16 tests, offline
```

## Limitations / unresolved
- X1.2 (reference replay with two fresh runs) and X1.3 (blind pipeline run) are **not implemented** — they need
  the archive RPC. The harness stops at the X1.1 archive-read check.
- `attack_tx` is null for Visor and Bacon (not in their PoC files); confirm from an explorer before use.
- Loss figures and dates are the DeFiHackLabs records, treated as data.
- Only Member 1 folders (`verification/`, `tests/blockchain/`, `docs/member1/`) were touched.
