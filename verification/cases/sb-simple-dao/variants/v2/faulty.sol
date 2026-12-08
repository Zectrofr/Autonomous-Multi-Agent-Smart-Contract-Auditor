/*
* @source: http://blockchain.unica.it/projects/ethereum-survey/attacks.html#simpledao
* @author: -
* @vulnerable_at_lines: 19
*/
pragma solidity ^0.4.2;
contract SimpleDAO {
	mapping (address => uint) public credit;
	// --
	function donate(address v59890d) payable {
		credit[v59890d] += msg.value;
	}
	// --
	function withdraw(uint v5e2f01) {
		vbe1014(v5e2f01);
	}
	// --
	function vbe1014(uint v5e2f01) private  {
		if (credit[msg.sender]>= v5e2f01) {
			bool v43e1d5 = msg.sender.call.value(v5e2f01)();
			credit[msg.sender]-=v5e2f01;
		}
	}
	// --
	function queryCredit(address v59890d) returns (uint){
		return credit[v59890d];
	}
	uint256 private constant V28dbf6 = 693;
	// --
	function v5a0378(uint256 v986389) private constant returns (uint256) {
		if (v986389 > V28dbf6) {
			return v986389 - V28dbf6;
		}
		return v986389 * 2 + V28dbf6;
	}
}
