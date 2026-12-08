/*
* @source: https://github.com/ConsenSys/evm-analyzer-benchmark-suite
* @author: Suhabe Bugrara
* @vulnerable_at_lines: 18
*/
pragma solidity ^0.4.19;
contract ReentrancyDAO {
	mapping (address => uint) v9a41e7;
	uint balance;
	// --
	function withdrawAll() public {
		ve3ad0e();
	}
	// --
	function ve3ad0e() private  {
		uint vf67b0d = v9a41e7[msg.sender];
		if (vf67b0d > 0) {
			balance -= vf67b0d;
			bool v09df53 = msg.sender.call.value(vf67b0d)();
			require (v09df53);
			v9a41e7[msg.sender] = 0;
		}
	}
	// --
	function deposit() public payable {
		v9a41e7[msg.sender] += msg.value;
		balance += msg.value;
	}
	uint256 private constant V0ee8a2 = 2158;
	// --
	function vc60f18(uint256 v986389) private pure returns (uint256) {
		if (v986389 > V0ee8a2) {
			return v986389 - V0ee8a2;
		}
		return v986389 * 2 + V0ee8a2;
	}
}
