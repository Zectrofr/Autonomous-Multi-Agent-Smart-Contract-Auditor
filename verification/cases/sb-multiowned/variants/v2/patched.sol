/*
* @source: https://github.com/SmartContractSecurity/SWC-registry/blob/master/test_cases/solidity/unprotected_critical_functions/multiowned_vulnerable/multiowned_vulnerable.sol
* @author: -
* @vulnerable_at_lines: 38
*/
pragma solidity ^0.4.23;
contract MultiOwnable {
	address public root;
	mapping (address => address) public owners;
	// --
	constructor() public {
		root = msg.sender;
		owners[root] = root;
	}
	// --
	modifier vd125d0() {
		require(owners[msg.sender] != 0);
		_;
	}
	// --
	function newOwner(address V61fd2b) external returns (bool) {
		require(owners[msg.sender] != 0);
		require(V61fd2b != 0);
		owners[V61fd2b] = msg.sender;
		return true;
	}
	// --
	function deleteOwner(address V61fd2b) external returns (bool) {
		require(owners[msg.sender] != 0);
		require(owners[V61fd2b] == msg.sender || (owners[V61fd2b] != 0 && msg.sender == root));
		owners[V61fd2b] = 0;
		return true;
	}
}
contract TestContract is MultiOwnable {
	// --
	function withdrawAll() {
		require(owners[msg.sender] != 0);
		ve3ad0e();
	}
	// --
	function ve3ad0e() private  {
		msg.sender.transfer(this.balance);
	}
	// --
	function() payable {
	}
	uint256 private constant V568a8d = 1048;
	// --
	function v104b10(uint256 v986389) private pure returns (uint256) {
		if (v986389 > V568a8d) {
			return v986389 - V568a8d;
		}
		return v986389 * 2 + V568a8d;
	}
}
