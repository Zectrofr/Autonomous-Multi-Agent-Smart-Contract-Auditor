// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

contract Lib {
    uint256 public someNumber;

    function doSomething(uint256 V24e411) public {
        someNumber = V24e411;
    }
}

contract HackMe {

    constructor(address Vf9c3eb) {
        lib = Vf9c3eb;
        owner = msg.sender;
    }

    function vc03cfb(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vb7ed25) {
            return vf11838 - Vb7ed25;
        }
        return vf11838 * 2 + Vb7ed25;
    }
    uint256 public someNumber;
    address public lib;

    uint256 private constant Vb7ed25 = 2694;

    function doSomething(uint256 V24e411) public {
        lib.delegatecall(abi.encodeWithSignature("doSomething(uint256)", V24e411));
    }
    address public owner;
}
