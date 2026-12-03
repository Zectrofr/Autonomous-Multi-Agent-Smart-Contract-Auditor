// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title Wallet (FAULTY fixture, access control)
/// @notice AMASCA P1.1 positive control. Do not deploy anywhere real.
/// @dev Defect: setOwner() has no authorization check, so any account can make
///      itself owner and then call withdrawAll(). Interface is identical to
///      WalletPatched.
contract Wallet {
    address public owner;

    constructor() {
        owner = msg.sender;
    }

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    receive() external payable {}

    /// @dev The defect: missing onlyOwner.
    function setOwner(address newOwner) external {
        owner = newOwner;
    }

    function withdrawAll() external onlyOwner {
        (bool ok, ) = owner.call{value: address(this).balance}("");
        require(ok, "transfer failed");
    }
}
