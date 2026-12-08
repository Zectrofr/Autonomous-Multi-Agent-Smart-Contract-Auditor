# contracts/: AuditRegistry and AuditGate (Member 1)

**A registry record proves provenance only, never safety.** A record says that an authorized issuer committed
these evidence bytes (sha256) for this scoped target. It does not show that the audit was correct or complete,
that the evidence is still available, or that the target is safe now. An `ADMIT` from AuditGate is a policy
decision by the gate's attesters. It is not a safety guarantee.

| file | what |
|---|---|
| `AuditRegistry.sol` | Append-only commitments: issuer, scoped `targetId`, runtime code sha256, manifest sha256, report-entry sha256 and the research verdict. Supersession must be explicit and revocation is by the issuer. |
| `AuditGate.sol` | X2.1 policy contract. It reads the registry plus its own scoped policy attestations and returns a `Decision` for a deployed address. |
| `demo/GatedEscrow.sol` | Controlled demo consumer: it releases ETH to a contract only while the gate admits it. |
| `registry.py` | The local registry used by the pipeline (persisted Anvil, keystore-signed). |
| `gate.py` | Build, deploy (Anvil now, Sepolia later) and the demo. |
| `test/AuditGate.t.sol` | Foundry tests for every policy branch. |

## Policy (guide X2.1)
The research verdict and the policy decision stay distinct. Admission needs a separate, scoped attestation from
an authorized attester, and that attestation names one registry record. A record without a CONFIRMED finding
never admits on its own.

For each active attester's latest attestation for the target, these checks run in order:

| condition | decision |
|---|---|
| attestation revoked | `DENY_REVOKED` |
| attestation expired (`expiresAt`, optional) | `DENY_EXPIRED` |
| attester decided "deny" | `DENY_POLICY` |
| named record does not exist | `DENY_UNKNOWN` |
| record issuer is not trusted by the gate, or no longer a registry issuer | `DENY_UNAUTHORIZED_ISSUER` |
| record revoked | `DENY_REVOKED` |
| record superseded (not the issuer's latest) | `DENY_SUPERSEDED` |
| attested manifest hash differs from the record | `DENY_EVIDENCE_MISMATCH` |
| record CONFIRMED, or any trusted issuer's latest unrevoked record for the same `targetId` is CONFIRMED | `DENY_CONFIRMED` |
| sha256 of the deployed runtime code (for a proxy: of its current `implementation()`, which must be the attested one) differs from the record's runtime code hash | `DENY_IDENTITY_MISMATCH` |
| otherwise | `ADMIT` |

Across attesters:
- No attestation gives `DENY_UNKNOWN`.
- Any deny gives that deny.
- An admit together with an attester's explicit deny, or admits that name different records, gives
  `DENY_CONFLICTING`.

**Who may attest.** The gate admin sets the trusted research issuers (a subset of the registry's issuers) and the
policy attesters. Each attester supplies the trust for its admissions. The chain checks hashes, identities and
signatures. It does not check audit correctness.

**Key loss.**
- Attester key lost or leaked: the admin calls `setAttester(key, false)`, and that key's attestations stop
  counting at once.
- Issuer key lost or leaked: the admin calls `setTrustedIssuer(key, false)` on the gate and `setIssuer(key, false)`
  on the registry. Every record from that issuer then denies with `DENY_UNAUTHORIZED_ISSUER`.
- Admin key lost: the configuration is frozen as it is. Deploy a new gate.

**Identity.** The scoped `targetId` (sha256 of source, runtime code, property, environment and actor model) is
the research identity. The gate binds a deployed address on its own chain to that record by recomputing sha256
of the code at the address. The research target identity, the publication chain and the demo target stay
distinct.

## Commands
```
cd contracts && forge test                                  # policy branches (Foundry, offline, solc 0.8.28)
python -m contracts.gate deploy --network anvil             # throwaway local Anvil: registry + gate + escrow
python -m contracts.gate deploy --network anvil --rpc-url http://127.0.0.1:8545
python -m contracts.gate demo --run-id demo-p5-fix-14b      # commit real results, show admit / deny
```

Sepolia (X2.2, not done yet):
```
export SEPOLIA_RPC_URL=...            # never committed
export AMASCA_SEPOLIA_SIGNER=x2-publisher   # a key name in the gitignored .keystore/, funded with test ETH
python -m contracts.gate deploy --network sepolia               # dry run: plan + gas estimate, sends nothing
python -m contracts.gate deploy --network sepolia --broadcast   # only after review
```
The script refuses to run if either variable is missing, if the key is not in the keystore, or if the chain id
is not 11155111. It never funds accounts on a non-local network.
