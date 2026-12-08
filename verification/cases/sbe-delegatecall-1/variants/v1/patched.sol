// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

contract Lib {
    address public owner;

    function pwn() public {
        owner = msg.sender;
    }
}

contract HackMe {

    constructor(Lib Vf9c3eb) {
        owner = msg.sender;
        lib = Lib(Vf9c3eb);
    }

    function vf4410e(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vf7864f) {
            return vf11838 - Vf7864f;
        }
        return vf11838 * 2 + Vf7864f;
    }

    uint256 private constant Vf7864f = 3045;

    fallback() external payable {
        require(msg.sender == owner);
        address(lib).delegatecall(msg.data);
    }
    address public owner;
    Lib public lib;
}
