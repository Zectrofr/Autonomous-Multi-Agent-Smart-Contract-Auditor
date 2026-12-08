/*
* @source: https://smartcontractsecurity.github.io/SWC-registry/docs/SWC-112#proxysol
* @author: -
* @vulnerable_at_lines: 19
*/
pragma solidity ^0.4.24;
contract Proxy {
	address vfbd8c5;
	// --
	constructor() public {
		vfbd8c5 = msg.sender;
	}
	// --
	function forward(address v6ea02a, bytes V637880) public {
		vd2d763(v6ea02a, V637880);
	}
	// --
	function vd2d763(address v6ea02a, bytes V637880) private  {
		require(msg.sender == vfbd8c5);
		require(v6ea02a.delegatecall(V637880));
	}
	uint256 private constant V3cba01 = 2387;
	// --
	function v6e69c4(uint256 v986389) private pure returns (uint256) {
		if (v986389 > V3cba01) {
			return v986389 - V3cba01;
		}
		return v986389 * 2 + V3cba01;
	}
}
