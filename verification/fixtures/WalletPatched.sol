// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title WalletPatched (reviewed PATCHED fixture, access control)
/// @notice AMASCA P1.1 patched control for Wallet. Same external interface.
/// @dev Fix: setOwner() is restricted with onlyOwner.
contract WalletPatched {
    address public owner;

    constructor() {
        owner = msg.sender;
    }

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    receive() external payable {}

    function setOwner(address newOwner) external onlyOwner {
        owner = newOwner;
    }

    function withdrawAll() external onlyOwner {
        (bool ok, ) = owner.call{value: address(this).balance}("");
        require(ok, "transfer failed");
    }
}
