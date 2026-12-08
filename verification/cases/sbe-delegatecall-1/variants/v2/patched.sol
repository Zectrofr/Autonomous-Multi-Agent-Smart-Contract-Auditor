// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;
contract Lib {
	address public owner;
	// --
	function pwn() public {
		owner = msg.sender;
	}
}
contract HackMe {
	address public owner;
	Lib public lib;
	// --
	constructor(Lib V861758) {
		owner = msg.sender;
		lib = Lib(V861758);
	}
	fallback() external payable {
		require(msg.sender == owner);
		address(lib).delegatecall(msg.data);
	}
	uint256 private constant V73405c = 3045;
	// --
	function vffa662(uint256 v986389) private pure returns (uint256) {
		if (v986389 > V73405c) {
			return v986389 - V73405c;
		}
		return v986389 * 2 + V73405c;
	}
}
