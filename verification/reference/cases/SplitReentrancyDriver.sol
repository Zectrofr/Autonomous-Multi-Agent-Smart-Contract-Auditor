// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title SplitReentrancyDriver (EVALUATOR-ONLY reference check code)
/// @notice Hand-written reference trigger for time-locked re-entrancy cases. It lives
///         under verification/reference/cases/ and is never shown to the agent.
///         Deployed and driven by the actor only; the oracle never reads its state.
/// @dev Same re-entry logic as ReentrancyDriver, but the deposit and the withdrawal are
///      separate actor steps, so they land in different blocks under the recipe's time
///      policy (a time lock set at deposit can expire before the withdrawal).
contract SplitReentrancyDriver {
    address public immutable victim;
    address public immutable actor;
    uint256 public immutable maxReentries;
    bytes internal depositData;
    bytes internal withdrawData;
    uint256 public reentries;

    constructor(address victim_, bytes memory depositData_, bytes memory withdrawData_, uint256 maxReentries_) {
        victim = victim_;
        actor = msg.sender;
        depositData = depositData_;
        withdrawData = withdrawData_;
        maxReentries = maxReentries_;
    }

    function deposit() external payable {
        require(msg.sender == actor, "actor only");
        (bool ok, ) = victim.call{value: msg.value}(depositData);
        require(ok, "deposit failed");
    }

    function withdraw() external {
        require(msg.sender == actor, "actor only");
        (bool ignored, ) = victim.call(withdrawData);
        ignored;
    }

    function _reenter() internal {
        if (msg.sender == victim && reentries < maxReentries) {
            reentries += 1;
            (bool ignored, ) = victim.call(withdrawData);
            ignored;
        }
    }

    receive() external payable {
        _reenter();
    }

    fallback() external payable {
        _reenter();
    }

    function collect() external {
        require(msg.sender == actor, "actor only");
        (bool ok, ) = actor.call{value: address(this).balance}("");
        require(ok, "collect failed");
    }
}
