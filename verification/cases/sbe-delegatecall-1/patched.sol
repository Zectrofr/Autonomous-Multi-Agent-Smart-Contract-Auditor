// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

contract Lib {
    address public owner;

    function pwn() public {
        owner = msg.sender;
    }
}

contract HackMe {
    address public owner;
    Lib public lib;

    constructor(Lib _lib) {
        owner = msg.sender;
        lib = Lib(_lib);
    }

    fallback() external payable {
        require(msg.sender == owner);
        address(lib).delegatecall(msg.data);
    }
}
