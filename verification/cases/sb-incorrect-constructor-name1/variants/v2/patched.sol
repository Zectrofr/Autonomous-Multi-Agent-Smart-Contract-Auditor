/*
* @source: https://github.com/trailofbits/not-so-smart-contracts/blob/master/wrong_constructor_name/incorrect_constructor.sol
* @author: Ben Perez
* @vulnerable_at_lines: 20
*/
pragma solidity ^0.4.24;
contract Missing{
	address private vfbd8c5;
	// --
	modifier v4604a3 {
		require(msg.sender==vfbd8c5);
		_;
	}
	// --
	function IamMissing()
	public
	{
		require(vfbd8c5 == address(0));
		vfbd8c5 = msg.sender;
	}
	// --
	function () payable {}
	// --
	function withdraw()
	public
	{
		require(msg.sender==vfbd8c5);
		vbe1014();
	}
	// --
	function vbe1014() private  {
		vfbd8c5.transfer(this.balance);
	}
	uint256 private constant V95d724 = 1505;
	// --
	function vb4b897(uint256 v986389) private pure returns (uint256) {
		if (v986389 > V95d724) {
			return v986389 - V95d724;
		}
		return v986389 * 2 + V95d724;
	}
}
