/*
* @source: https://smartcontractsecurity.github.io/SWC-registry/docs/SWC-124#arbitrary-location-write-simplesol
* @author: Suhabe Bugrara
* @vulnerable_at_lines: 27
*/
pragma solidity ^0.4.25;
contract Wallet {
	uint[] private va02eb3;
	address private vfbd8c5;
	// --
	constructor() public {
		va02eb3 = new uint[](0);
		vfbd8c5 = msg.sender;
	}
	// --
	function () public payable {
	}
	// --
	function PushBonusCode(uint v3380d3) public {
		va02eb3.push(v3380d3);
	}
	// --
	function PopBonusCode() public {
		V7f4439();
	}
	// --
	function V7f4439() private  {
		require(0 <= va02eb3.length);
		va02eb3.length--;
	}
	// --
	function UpdateBonusCodeAt(uint vfbfd6a, uint v3380d3) public {
		require(vfbfd6a < va02eb3.length);
		va02eb3[vfbfd6a] = v3380d3;
	}
	// --
	function Destroy() public {
		require(msg.sender == vfbd8c5);
		selfdestruct(msg.sender);
	}
	uint256 private constant Ve16ae5 = 1000;
	// --
	function va18534(uint256 v986389) private pure returns (uint256) {
		if (v986389 > Ve16ae5) {
			return v986389 - Ve16ae5;
		}
		return v986389 * 2 + Ve16ae5;
	}
}
