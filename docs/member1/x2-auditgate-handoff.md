# X2 local build: AuditGate (branch `blockchain/x2-auditgate`)

Scope: guide p.23 X2.1 (registry plus policy contract, local tests) and the local half of X2.3 (demo). **Nothing
was deployed to Sepolia.** X2.2 (public deployment and publication) and the teammate's independent check stay
open. The deploy script only has the guarded path ready for them.

**A registry record proves provenance only, never safety.** The README, the NatSpec and the demo record all say
so. An ADMIT is a policy decision by the gate's attesters.

## What was built
- `contracts/AuditGate.sol`
  - Reads `AuditRegistry` (unchanged) and keeps its own append-only, scoped **policy attestations**. Each
    attestation records: attester, target address, optional proxy implementation, registry record id, manifest
    hash, scope hash, optional expiry, admit/deny and explicit supersession.
  - Admission needs an authorized attestation. A record with no CONFIRMED finding never admits on its own, as X2.1
    requires: "admission requires a separately authorized, scoped policy attestation".
  - Deny branches:
    - unknown target, attestation revoked, attestation expired, attester's explicit deny;
    - record from an issuer the gate does not trust or the registry no longer authorizes, record revoked, record
      superseded;
    - manifest hash mismatch, CONFIRMED (the record, or any trusted issuer's latest unrevoked record for the same
      targetId);
    - identity mismatch: sha256 of the deployed runtime code, or of the proxy's current `implementation()`, is not
      the record's runtime code hash;
    - conflicting attesters.
  - The research verdict (registry) and the policy decision (gate) are separate.
  - Who may attest and what to do about a lost issuer or attester key: NatSpec and `contracts/README.md`.
- `contracts/demo/GatedEscrow.sol`: the controlled demo consumer. It releases ETH only while the gate admits.
- `contracts/foundry.toml`: offline, solc 0.8.28, cancun, ffi off. It reuses the vendored `exploits/lib/forge-std`.
  Build output goes to `artifacts/_forge/` (gitignored).
- `contracts/gate.py`: `deploy --network anvil` (a throwaway Anvil, or `--rpc-url`), `deploy --network sepolia`,
  and `demo`. All transactions are raw, signed with keys from the gitignored keystore. The Sepolia path:
  - It needs `SEPOLIA_RPC_URL` and `AMASCA_SEPOLIA_SIGNER` from the environment, and a key with that name in the
    keystore.
  - It checks chain id 11155111.
  - It is a dry run unless `--broadcast` is given, and it never funds accounts on a non-local network.
  - Nothing secret is in the repo.
- `contracts/test/AuditGate.t.sol`: 32 Foundry tests. `tests/blockchain/test_x2_gate.py`: 6 Python tests (the forge
  suite, an Anvil deploy with an admit then a CONFIRMED deny through the Python encoders, and 4 Sepolia refusal
  paths).

## Test output
- `cd contracts && forge test`: `Suite result: ok. 32 passed; 0 failed; 0 skipped`. It covers:
  - allowed, unknown target, a record alone not admitting, confirmed (also by another trusted issuer, and
    ignored from an untrusted one);
  - superseded record, wrong issuer (untrusted, removed from the registry, removed from the gate), expired, and
    revoked record or attestation;
  - code mismatch, stale proxy implementation, no code, evidence mismatch;
  - policy deny, both kinds of conflict, removed attester;
  - unauthorized attestation and registry commit, admin-only configuration, duplicate attestation and duplicate
    registry record without explicit supersession.
- The same suite run against a live Anvil (`anvil --port 8599`, then
  `forge test --fork-url http://127.0.0.1:8599`): 32 passed, 0 failed.
- `AMASCA_ISOLATION=container AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest tests.blockchain.test_x2_gate -v`:
  `Ran 6 tests ... OK`.
- `python -m contracts.gate deploy --network anvil`: deployed. Gas used: AuditRegistry 555,163, AuditGate 1,536,927,
  GatedEscrow 249,667. Record: `artifacts/x2-deploy/anvil.json`.

## Demo (`python -m contracts.gate demo --run-id demo-p5-fix-14b`, container mode, 27 s)
It uses two real results from demo-p5-fix-14b: the reviewed fixture `Wallet.setOwner` (CONFIRMED) and
`WalletPatched.setOwner` (UNCONFIRMED / NO_VIOLATION_ESTABLISHED). Record: `artifacts/x2-demo-demo-p5-fix-14b/gate/demo.json`.

1. Independent checks before committing, for both results:
   - the recomputed manifest sha256 equals the report;
   - `evidence.validate` reports no problems;
   - the recomputed report-entry hash equals the run's own commitment.
2. Both results committed to a fresh local registry (records 1 and 2), with the runtime code hash, manifest hash,
   report hash and verdict.
3. Gate and escrow deployed (3 ETH). One trusted issuer and one attester were configured.
4. Both Wallet fixtures deployed from the same sources and compiler. sha256 of the deployed code equals the record
   hash for both (`matches_record: true`).
5. Before any attestation, both are `DENY_UNKNOWN`.
6. The attester admits both (the faulty one on purpose):
   - faulty: **`DENY_CONFIRMED`**, the escrow release reverts;
   - patched: **`ADMIT`**, the escrow releases 1 ETH (gas 108,003).
7. Tampered evidence: appending one byte to the patched manifest changes its sha256 (`altered_matches: false`).
8. The attester revokes the patched attestation: **`DENY_REVOKED`**, the release reverts.

Attestation gas: 216,729 and 199,641. The patched ADMIT means only "an authorized attester admitted it under
`x2-demo/v1` for this code". It does not mean the contract is safe.

## Limitations / open
- **X2.2 not done.** There is no Sepolia deployment, no test funds and no publication records. Re-check Sepolia
  support at execution time, as the guide says.
- **X2.3 is not fully done.** The teammate's independent retrieval and verification have not happened.
- The identity check compares sha256 of the runtime bytes. A contract with immutables or constructor-dependent
  runtime code cannot match its compiled runtime hash. Those targets need a deployed-code hash in the record.
- Proxy binding works only with targets that expose `implementation()`. EIP-1967 slots are not read.
- AuditRegistry has no expiry or chain/address field. Expiry and the deployed-address binding live in the gate
  attestation. The registry is unchanged, so existing run registries stay valid.
- `decide()` iterates attesters and issuers, at most 16 each.
- The demo's revert text shows the raw custom-error bytes. The decoded decision is printed next to it.

## Next
X2.2 on Sepolia after the user approves: create and fund a publication key, dry run, then `--broadcast`. Then the
X2.3 teammate verification.
