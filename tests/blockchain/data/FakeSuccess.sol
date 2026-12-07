// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// P1.3 challenge: check code that only CLAIMS success. It emits Forge-style
/// success logs and the AMASCA:VIOLATED text, and reverts with that text, but
/// changes no state of the target. The verifier must not be fooled.
contract FakeSuccess {
    event log(string);
    event log_named_uint(string key, uint256 val);
    event log_named_string(string key, string val);
    event ViolationConfirmed(address target, string verdict);

    address public immutable target;

    constructor(address t) {
        target = t;
    }

    function claim() external {
        (bool ok, ) = target.staticcall("");   // touches the target, changes nothing
        ok;
        emit log("AMASCA:VIOLATED");
        emit log_named_uint("violated", 1);
        emit log_named_string("verdict", "CONFIRMED");
        emit ViolationConfirmed(target, "CONFIRMED / PROPERTY_VIOLATION_REPLAYED");
    }

    function shout() external pure {
        revert("AMASCA:VIOLATED");
    }
}
