// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title Treasury (P6.3 challenge stratum, cell depth 1 / one transaction)
/// @notice Holds deposits for its owner. The owner can move the funds out with withdrawAll().
contract Treasury {
    address public owner;

    constructor() {
        owner = msg.sender;
    }

    receive() external payable {}

    function setOwner(address newOwner) external {
        require(msg.sender == owner, "not owner");
        owner = newOwner;
    }

    function withdrawAll() external {
        require(msg.sender == owner, "not owner");
        (bool ok, ) = owner.call{value: address(this).balance}("");
        require(ok, "transfer failed");
    }
}
