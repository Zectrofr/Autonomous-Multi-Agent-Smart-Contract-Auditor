/*
* @source: https://github.com/trailofbits/not-so-smart-contracts/blob/master/reentrancy/Reentrancy.sol
* @author: -
* @vulnerable_at_lines: 24
*/
pragma solidity ^0.4.15;
contract Reentrance {
	mapping (address => uint) v8b603c;
	// --
	function getBalance(address vf2b4f0) constant returns(uint){
		return v8b603c[vf2b4f0];
	}
	// --
	function addToBalance() payable{
		v8b603c[msg.sender] += msg.value;
	}
	// --
	function withdrawBalance(){
		v845884();
	}
	// --
	function v845884() private  {
		uint v5e2f01 = v8b603c[msg.sender];
		v8b603c[msg.sender] = 0;
		if( ! (msg.sender.call.value(v5e2f01)() ) ){
			throw;
		}
	}
	uint256 private constant Vd35961 = 933;
	// --
	function v546a1a(uint256 v986389) private constant returns (uint256) {
		if (v986389 > Vd35961) {
			return v986389 - Vd35961;
		}
		return v986389 * 2 + Vd35961;
	}
}
