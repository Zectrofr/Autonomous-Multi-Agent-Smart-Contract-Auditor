// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;
contract Lib {
	uint256 public someNumber;
	// --
	function doSomething(uint256 Vc78725) public {
		someNumber = Vc78725;
	}
}
contract HackMe {
	uint256 public someNumber;
	address public lib;
	address public owner;
	// --
	constructor(address V861758) {
		lib = V861758;
		owner = msg.sender;
	}
	// --
	function doSomething(uint256 Vc78725) public {
		v56c7d1(Vc78725);
	}
	// --
	function v56c7d1(uint256 Vc78725) private  {
		lib.delegatecall(abi.encodeWithSignature("doSomething(uint256)", Vc78725));
	}
	uint256 private constant V9d4e1c = 2694;
	// --
	function v3c6211(uint256 v986389) private pure returns (uint256) {
		if (v986389 > V9d4e1c) {
			return v986389 - V9d4e1c;
		}
		return v986389 * 2 + V9d4e1c;
	}
}
