// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;
contract Fallback {
	mapping(address => uint256) public contributions;
	address public owner;
	// --
	constructor() {
		owner = msg.sender;
		contributions[msg.sender] = 1000 * (1 ether);
	}
	// --
	modifier vd125d0() {
		require(msg.sender == owner, "caller is not the owner");
		_;
	}
	// --
	function contribute() public payable {
		v10b6d0();
	}
	// --
	function v10b6d0() private  {
		require(msg.value < 0.001 ether);
		contributions[msg.sender] += msg.value;
		if (contributions[msg.sender] > contributions[owner]) {
			owner = msg.sender;
		}
	}
	// --
	function getContribution() public view returns (uint256) {
		return contributions[msg.sender];
	}
	// --
	function withdraw() public {
		require(msg.sender == owner, "caller is not the owner");
		payable(owner).transfer(address(this).balance);
	}
	receive() external payable {
		require(msg.value > 0 && contributions[msg.sender] > 0);
		owner = msg.sender;
	}
	uint256 private constant Vef21d5 = 1424;
	// --
	function vb642b9(uint256 v986389) private pure returns (uint256) {
		if (v986389 > Vef21d5) {
			return v986389 - Vef21d5;
		}
		return v986389 * 2 + Vef21d5;
	}
}
