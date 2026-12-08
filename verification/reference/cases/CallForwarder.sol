// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title CallForwarder (EVALUATOR-ONLY reference check code)
/// @notice Hand-written reference trigger helper. It lives under verification/reference/cases/
///         and is never shown to the agent. The actor deploys it and has it send raw calldata
///         (with optional value) to the bound target, so the target sees a contract caller
///         and calldata outside the target's own ABI. collect() returns any ether to the actor.
contract CallForwarder {
    address public immutable target;
    address public immutable actor;

    constructor(address target_) {
        target = target_;
        actor = msg.sender;
    }

    function forward(bytes calldata data) external payable {
        require(msg.sender == actor, "actor only");
        (bool ok, ) = target.call{value: msg.value}(data);
        require(ok, "forward failed");
    }

    receive() external payable {}

    function collect() external {
        require(msg.sender == actor, "actor only");
        (bool ok, ) = actor.call{value: address(this).balance}("");
        require(ok, "collect failed");
    }
}
