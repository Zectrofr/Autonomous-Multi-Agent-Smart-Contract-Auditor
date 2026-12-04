# verification/forge: route A Forge project template

Separate from `exploits/` (the generated-code workspace). Only `foundry.toml`
lives here. For each attempt `verification/forge_route.py`:

1. copies this `foundry.toml` into `artifacts/<run_id>/verification/<attempt_id>/route_a/project/`,
   adding the pinned solc 0.8.28 path and out/cache paths in a temp dir;
2. copies the trusted fixture and the proposal's own sources into `src/`;
3. generates `test/AmascaHarness.t.sol` from the trusted recipe and the
   data-only proposal: cheatcode setup in `setUp()` (before the check boundary),
   then the proposal steps as the actor (`vm.prank(actor, actor)` only), then the
   same property re-implemented in Solidity, ending in `require(!violated, "AMASCA:VIOLATED")`;
4. checks `forge config --json` (ffi=false, fs_permissions=[], offline=true),
   runs `forge test --json -vvvv` and `forge test -vvvv` with all `FOUNDRY_*`
   environment overrides removed, and rejects the attempt if any cheatcode call
   in the trace comes from anything but the harness, or if the harness used any
   cheatcode other than `prank` after the boundary.

Evidence label: `A:forge-simulation`. Route A never produces CONFIRMED.
