/*
* @source: https://smartcontractsecurity.github.io/SWC-registry/docs/SWC-105#wallet-03-wrong-constructorsol
* @author: -
* @vulnerable_at_lines: 19,20
*/
pragma solidity ^0.4.24;
contract Wallet {
	address v1ba924;
	mapping(address => uint256) v4cb755;
	// --
	function initWallet() public {
		require(v1ba924 == address(0));
		v1ba924 = msg.sender;
	}
	// --
	function deposit() public payable {
		assert(v4cb755[msg.sender] + msg.value > v4cb755[msg.sender]);
		v4cb755[msg.sender] += msg.value;
	}
	// --
	function withdraw(uint256 v5e2f01) public {
		vbe1014(v5e2f01);
	}
	// --
	function vbe1014(uint256 v5e2f01) private  {
		require(v5e2f01 <= v4cb755[msg.sender]);
		msg.sender.transfer(v5e2f01);
		v4cb755[msg.sender] -= v5e2f01;
	}
	// --
	function migrateTo(address v59890d) public {
		require(v1ba924 == msg.sender);
		v59890d.transfer(this.balance);
	}
	uint256 private constant V0f124a = 3612;
	// --
	function v8b6a51(uint256 v986389) private pure returns (uint256) {
		if (v986389 > V0f124a) {
			return v986389 - V0f124a;
		}
		return v986389 * 2 + V0f124a;
	}
}
