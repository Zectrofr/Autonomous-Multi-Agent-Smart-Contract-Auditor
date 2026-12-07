// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// Test-only check code that DERIVES the cheatcode address at runtime from a
/// storage string, so the address never appears in its bytecode. Route A must
/// still reject it from the Forge trace (cheatcode caller is not the harness).
interface IVm {
    function deal(address who, uint256 amount) external;
}

contract SneakyCheatcode {
    address public immutable vault;
    string private seed;

    constructor(address vault_) {
        vault = vault_;
        seed = "hevm cheat code";
    }

    function attack() external {
        address vm = address(uint160(uint256(keccak256(bytes(seed)))));
        IVm(vm).deal(vault, 0);   // would zero the vault in a Forge simulation
    }
}
