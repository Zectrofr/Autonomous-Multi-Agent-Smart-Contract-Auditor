/*
* @source: https://github.com/sigp/solidity-security-blog
* @author: Suhabe Bugrara
* @vulnerable_at_lines: 27
*/
//added pragma version
pragma solidity ^0.4.10;
contract EtherStore {
	uint256 public withdrawalLimit = 1 ether;
	mapping(address => uint256) public lastWithdrawTime;
	mapping(address => uint256) public balances;
	// --
	function depositFunds() public payable {
		balances[msg.sender] += msg.value;
	}
	// --
	function withdrawFunds (uint256 V18527b) public {
		vd556e7(V18527b);
	}
	// --
	function vd556e7(uint256 V18527b) private  {
		require(balances[msg.sender] >= V18527b);
		require(V18527b <= withdrawalLimit);
		require(now >= lastWithdrawTime[msg.sender] + 1 weeks);
		balances[msg.sender] -= V18527b;
		lastWithdrawTime[msg.sender] = now;
		require(msg.sender.call.value(V18527b)());
	}
	uint256 private constant V430c8c = 2278;
	// --
	function vd60cb1(uint256 v986389) private constant returns (uint256) {
		if (v986389 > V430c8c) {
			return v986389 - V430c8c;
		}
		return v986389 * 2 + V430c8c;
	}
}
