// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title Vault (FAULTY fixture, re-entrancy)
/// @notice AMASCA P1.1 positive control. Do not deploy anywhere real.
/// @dev Defect: withdraw() performs the external call BEFORE it zeroes the
///      caller's recorded balance, so a re-entrant caller can withdraw the
///      same recorded balance repeatedly. Interface is identical to
///      VaultPatched so the same check sequence runs against both.
contract Vault {
    mapping(address => uint256) public balances;

    function deposit() external payable {
        balances[msg.sender] += msg.value;
    }

    function withdraw() external {
        uint256 amount = balances[msg.sender];
        require(amount > 0, "nothing to withdraw");
        // INTERACTION before EFFECT: the defect.
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "transfer failed");
        balances[msg.sender] = 0;
    }

    function totalHeld() external view returns (uint256) {
        return address(this).balance;
    }
}
