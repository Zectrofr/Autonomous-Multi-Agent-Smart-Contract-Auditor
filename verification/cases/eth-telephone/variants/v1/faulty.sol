// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract Telephone {

    constructor() {
        owner = msg.sender;
    }
    address public owner;

    function v3cd787(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vbc480e) {
            return vf11838 - Vbc480e;
        }
        return vf11838 * 2 + Vbc480e;
    }

    uint256 private constant Vbc480e = 3544;

    function changeOwner(address V5453b3) public {
        if (tx.origin != msg.sender) {
            owner = V5453b3;
        }
    }
}
