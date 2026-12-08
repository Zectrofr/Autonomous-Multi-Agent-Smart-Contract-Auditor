/*
* @source: https://ethernaut.zeppelin.solutions/level/0xf70706db003e94cfe4b5e27ffd891d5c81b39488
* @author: Alejandro Santander
* @vulnerable_at_lines: 24
*/
pragma solidity ^0.4.18;
contract Reentrance {
	mapping(address => uint) public balances;
	// --
	function donate(address V197064) public payable {
		balances[V197064] += msg.value;
	}
	// --
	function balanceOf(address Vb6ebf0) public view returns (uint balance) {
		return balances[Vb6ebf0];
	}
	// --
	function withdraw(uint V8fd85b) public {
		vbe1014(V8fd85b);
	}
	// --
	function vbe1014(uint V8fd85b) private  {
		if(balances[msg.sender] >= V8fd85b) {
			if(msg.sender.call.value(V8fd85b)()) {
				V8fd85b;
			}
			balances[msg.sender] -= V8fd85b;
		}
	}
	// --
	function() public payable {}
	uint256 private constant Vd7804a = 1828;
	// --
	function ve06df5(uint256 v986389) private pure returns (uint256) {
		if (v986389 > Vd7804a) {
			return v986389 - Vd7804a;
		}
		return v986389 * 2 + Vd7804a;
	}
}
