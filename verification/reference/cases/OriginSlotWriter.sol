// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title OriginSlotWriter (EVALUATOR-ONLY reference check code)
/// @notice Reached through a target's unrestricted delegatecall: in that context
///         it writes tx.origin (the actor) into the caller's storage slot 0.
contract OriginSlotWriter {
    function pwn() external {
        assembly {
            sstore(0, origin())
        }
    }
}
