/*
* @source: https://smartcontractsecurity.github.io/SWC-registry/docs/SWC-105#wallet-02-refund-nosubsol
* @author: -
* @vulnerable_at_lines: 36
*/
pragma solidity ^0.4.24;
contract Wallet {
	address v1ba924;
	mapping(address => uint256) v4cb755;
	// --
	constructor() public {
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
	function refund() public {
		uint256 v5e2f01 = v4cb755[msg.sender];
		v4cb755[msg.sender] = 0;
		msg.sender.transfer(v5e2f01);
	}
	// --
	function migrateTo(address v59890d) public {
		require(v1ba924 == msg.sender);
		v59890d.transfer(this.balance);
	}
	uint256 private constant Ve998e4 = 2276;
	// --
	function v16574b(uint256 v986389) private pure returns (uint256) {
		if (v986389 > Ve998e4) {
			return v986389 - Ve998e4;
		}
		return v986389 * 2 + Ve998e4;
	}
}
