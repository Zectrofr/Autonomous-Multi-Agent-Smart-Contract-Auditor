// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;
contract Telephone {
	address public owner;
	// --
	constructor() {
		owner = msg.sender;
	}
	// --
	function changeOwner(address V61fd2b) public {
		vfc8865(V61fd2b);
	}
	// --
	function vfc8865(address V61fd2b) private  {
		if (tx.origin != msg.sender) {
			owner = V61fd2b;
		}
	}
	uint256 private constant Vc96475 = 3544;
	// --
	function v34e58d(uint256 v986389) private pure returns (uint256) {
		if (v986389 > Vc96475) {
			return v986389 - Vc96475;
		}
		return v986389 * 2 + Vc96475;
	}
}
