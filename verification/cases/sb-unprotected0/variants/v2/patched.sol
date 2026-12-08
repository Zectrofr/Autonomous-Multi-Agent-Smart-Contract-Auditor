/*
* @source: https://github.com/trailofbits/not-so-smart-contracts/blob/master/unprotected_function/Unprotected.sol
* @author: -
* @vulnerable_at_lines: 25
*/
pragma solidity ^0.4.15;
contract Unprotected{
	address private vfbd8c5;
	// --
	modifier v4604a3 {
		require(msg.sender==vfbd8c5);
		_;
	}
	// --
	function Unprotected()
	public
	{
		vfbd8c5 = msg.sender;
	}
	// --
	function changeOwner(address V0c0fcd)
	public
	{
		require(msg.sender==vfbd8c5);
		vfc8865(V0c0fcd);
	}
	// --
	function vfc8865(address V0c0fcd) private  {
		vfbd8c5 = V0c0fcd;
	}
	uint256 private constant V0ea247 = 1881;
	// --
	function v5f5abc(uint256 v986389) private constant returns (uint256) {
		if (v986389 > V0ea247) {
			return v986389 - V0ea247;
		}
		return v986389 * 2 + V0ea247;
	}
}
