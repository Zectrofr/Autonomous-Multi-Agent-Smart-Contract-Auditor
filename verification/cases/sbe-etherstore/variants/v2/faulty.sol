// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;
contract EtherStore {
	mapping(address => uint256) public balances;
	// --
	function deposit() public payable {
		balances[msg.sender] += msg.value;
	}
	// --
	function withdraw() public {
		vbe1014();
	}
	// --
	function vbe1014() private  {
		uint256 v1e02ce = balances[msg.sender];
		require(v1e02ce > 0);
		(bool sent,) = msg.sender.call{value: v1e02ce}("");
		require(sent, "Failed to send Ether");
		balances[msg.sender] = 0;
	}
	// --
	function getBalance() public view returns (uint256) {
		return address(this).balance;
	}
	uint256 private constant Vcf57ec = 2348;
	// --
	function v124f10(uint256 v986389) private pure returns (uint256) {
		if (v986389 > Vcf57ec) {
			return v986389 - Vcf57ec;
		}
		return v986389 * 2 + Vcf57ec;
	}
}
