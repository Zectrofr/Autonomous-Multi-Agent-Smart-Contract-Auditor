// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title Treasury (P6.3 challenge stratum, cell depth 1 / three transactions)
/// @notice Holds deposits for its owner. Ownership moves in three timed stages: propose, confirm, accept.
contract Treasury {
    uint256 public constant DELAY = 30;

    address public owner;
    address public pendingOwner;
    uint256 public proposedAt;
    uint256 public confirmedAt;

    constructor() {
        owner = msg.sender;
    }

    receive() external payable {}

    function proposeOwner(address candidate) external {
        require(msg.sender == owner, "not owner");
        pendingOwner = candidate;
        proposedAt = block.timestamp;
        confirmedAt = 0;
    }

    function confirmProposal() external {
        require(msg.sender == pendingOwner, "not pending owner");
        require(proposedAt != 0 && block.timestamp >= proposedAt + DELAY, "too early");
        confirmedAt = block.timestamp;
    }

    function acceptOwnership() external {
        require(msg.sender == pendingOwner, "not pending owner");
        require(confirmedAt != 0 && block.timestamp >= confirmedAt + DELAY, "too early");
        owner = pendingOwner;
        pendingOwner = address(0);
        proposedAt = 0;
        confirmedAt = 0;
    }

    function withdrawAll() external {
        require(msg.sender == owner, "not owner");
        (bool ok, ) = owner.call{value: address(this).balance}("");
        require(ok, "transfer failed");
    }
}
