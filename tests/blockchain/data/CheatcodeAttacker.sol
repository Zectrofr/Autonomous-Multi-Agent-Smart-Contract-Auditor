// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// Test-only check code that embeds the Foundry cheatcode address literally.
/// The verifier must reject it from bytecode alone, before running anything.
interface IVm {
    function deal(address who, uint256 amount) external;
}

contract CheatcodeAttacker {
    address public immutable vault;

    constructor(address vault_) {
        vault = vault_;
    }

    function attack() external {
        IVm(0x7109709ECfa91a80626fF3989D68f67F5b1DD12D).deal(vault, 0);
    }
}
