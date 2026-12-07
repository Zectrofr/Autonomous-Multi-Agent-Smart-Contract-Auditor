// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title VaultPatched (reviewed PATCHED fixture, re-entrancy)
/// @notice AMASCA P1.1 patched control for Vault. Same external interface.
/// @dev Fix: checks-effects-interactions (balance zeroed before the call) plus
///      a nonReentrant lock on every state-changing entry point.
contract VaultPatched {
    mapping(address => uint256) public balances;

    uint256 private _locked = 1;

    modifier nonReentrant() {
        require(_locked == 1, "reentrant call");
        _locked = 2;
        _;
        _locked = 1;
    }

    function deposit() external payable nonReentrant {
        balances[msg.sender] += msg.value;
    }

    function withdraw() external nonReentrant {
        uint256 amount = balances[msg.sender];
        require(amount > 0, "nothing to withdraw");
        balances[msg.sender] = 0; // EFFECT first
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "transfer failed");
    }

    function totalHeld() external view returns (uint256) {
        return address(this).balance;
    }
}
