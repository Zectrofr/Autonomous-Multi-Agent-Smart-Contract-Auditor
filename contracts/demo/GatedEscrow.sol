// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {AuditGate} from "../AuditGate.sol";

/// @title GatedEscrow (controlled X2 demo consumer)
/// @notice Holds ETH and releases it to a contract only while AuditGate admits that contract.
///         This is a demonstration of consuming a policy decision. An admission rests on an
///         attester's scoped policy attestation over a registry record; a registry record proves
///         provenance only, never safety. Do not use this contract to hold real funds.
contract GatedEscrow {
    AuditGate public immutable gate;
    address public immutable owner;

    event Released(address indexed to, uint256 amount, uint256 attestationId);

    error NotOwner();
    error Denied(AuditGate.Decision decision);
    error TransferFailed();

    constructor(AuditGate gate_) payable {
        gate = gate_;
        owner = msg.sender;
    }

    function release(address payable to, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        (AuditGate.Decision d, uint256 attestationId) = gate.decide(to);
        if (d != AuditGate.Decision.ADMIT) revert Denied(d);
        (bool ok,) = to.call{value: amount}("");
        if (!ok) revert TransferFailed();
        emit Released(to, amount, attestationId);
    }

    receive() external payable {}
}
