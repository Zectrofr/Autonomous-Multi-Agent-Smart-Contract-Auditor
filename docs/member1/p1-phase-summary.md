# P1 phase summary: trustworthy blockchain verification

Member 1, 2026-12-07. Spec p.11. P1.1 and P1.2 are merged to `main` (`d3dfe1b`); P1.3 is on `blockchain/p1.3-integrity`, pushed and pending review.
Details: `p1.1-handoff.md`, `p1.2-handoff.md`, `p1.3-handoff.md`. Test command: `AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/blockchain -v` (93 tests OK on 2026-12-07, 229.9 s).

| step | gate item | status | tests |
|---|---|---|---|
| P1.1 | Legitimate behaviour passes on all 4 fixtures | met | `test_fixtures_anvil.LegitimateBehaviour` (4) |
| P1.1 | Positive controls violate the intended property | met | `ReferenceSequence.test_faulty_vault_violates_solvency`, `test_faulty_wallet_violates_owner_integrity` |
| P1.1 | Patched controls resist the reference sequence | met | `ReferenceSequence.test_patched_vault_resists_sequence`, `test_patched_wallet_resists_sequence` |
| P1.1 | Oracles separate from check code; oracle id content-addressed | met | `test_oracles` (14), `test_boundary` (10) |
| P1.2 | Both classes produce replayable violations (two fresh Anvil replays, valid manifest) | met | `test_p12_replay.Verdicts.test_faulty_vault_confirmed`, `test_faulty_wallet_confirmed`, `test_two_fresh_anvil_processes` |
| P1.2 | Patched controls → UNCONFIRMED / NO_VIOLATION_ESTABLISHED | met | `Verdicts.test_patched_vault_no_violation`, `test_patched_wallet_no_violation` |
| P1.2 | No test-time impersonation or storage / funding shortcuts | met | `NoPrivilegedCallInWindow` (3) |
| P1.2 | Evidence labelled by route; route A never confirms alone | met | `RouteAAlone`, `Verdicts.test_manifest_contents`, `test_decide` (9) |
| P1.2 | Manifest tamper detection | met | `ManifestTamper` (5) |
| P1.3 | Fake success logs | met | `test_p13_integrity.FakeSuccessLogs`, `FakeEvidenceFile` (2) |
| P1.3 | Changed assertion (proposal keys; edited oracle / recipe / harness → lock mismatch) | met | `ChangedAssertion` (2), `TrustedSetLock` (2) |
| P1.3 | Setup-only profit | met | `SetupOnlyProfit` |
| P1.3 | Reverted attempts | met | `RevertedAttempts` |
| P1.3 | Timeouts (forge, Anvil window) | met | `Timeouts` (2) |
| P1.3 | Missing evidence | met | `MissingEvidence` (2) |
| P1.3 | Unauthorized cheatcode / API access | met | `UnauthorizedAccess` (2), `test_p12_replay.CheatcodePolicy` (2) |
| P1.3 | Scoped verdict reasons, unsupported and not-scheduled paths | met | `ScopedVerdicts` (3) |
| P1.3 | Independent manifest validation | met | `IndependentValidation` (2) |
| P1.3 | Nothing but the positive controls is CONFIRMED; oracle unchanged | met | `ZzzGate` (2) |

**P1 acceptance (spec p.11):** two independently replayed positive cases, patched controls, legitimate-behaviour tests, evidence manifests and verifier-integrity checks — all present. No historical fork (not required in P1).

**Open (not blocking P1, see `docs/backlog.md`):** sandboxed workers and RPC proxy (B1-1), signed transactions (B1-2), signed manifests (B1-3), lock version in manifests (B1-4), validation from a clean clone (B1-7). Joint approval of the `0.1.0-proposal` records with Member 2 is still pending.
