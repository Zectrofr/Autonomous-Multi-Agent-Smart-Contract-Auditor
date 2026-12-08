/*
* @source: https://github.com/trailofbits/not-so-smart-contracts/blob/master/wrong_constructor_name/Rubixi_source_code/Rubixi.sol
* @author: -
* @vulnerable_at_lines: 23,24
*/
// 0xe82719202e5965Cf5D9B6673B7503a3b92DE20be#code
pragma solidity ^0.4.15;
contract Rubixi {
	uint private balance = 0;
	uint private v521aba = 0;
	uint private v515c53 = 10;
	uint private vc328a3 = 300;
	uint private v833079 = 0;
	address private v1ba924;
	// --
	function DynamicPyramid() {
		require(v1ba924 == address(0));
		v1ba924 = msg.sender;
	}
	// --
	modifier v4604a3 {
		if (msg.sender == v1ba924) _;
	}
	struct Participant {
		address etherAddress;
		uint payout;
	}
	Participant[] private v79c034;
	// --
	function() {
		vca3738();
	}
	// --
	function vca3738() private {
		if (msg.value < 1 ether) {
			v521aba += msg.value;
			return;
		}
		uint Vc93034 = v515c53;
		if (msg.value >= 50 ether) Vc93034 /= 2;
		v89b809(Vc93034);
	}
	// --
	function v89b809(uint Vc93034) private {
		v79c034.push(Participant(msg.sender, (msg.value * vc328a3) / 100));
		if (v79c034.length == 10) vc328a3 = 200;
		else if (v79c034.length == 25) vc328a3 = 150;
		balance += (msg.value * (100 - Vc93034)) / 100;
		v521aba += (msg.value * Vc93034) / 100;
		while (balance > v79c034[v833079].payout) {
			uint vd8c510 = v79c034[v833079].payout;
			v79c034[v833079].etherAddress.send(vd8c510);
			balance -= v79c034[v833079].payout;
			v833079 += 1;
		}
	}
	// --
	function collectAllFees() v4604a3 {
		if (v521aba == 0) throw;
		v1ba924.send(v521aba);
		v521aba = 0;
	}
	// --
	function collectFeesInEther(uint V4fdae4) v4604a3 {
		V4fdae4 *= 1 ether;
		if (V4fdae4 > v521aba) collectAllFees();
		if (v521aba == 0) throw;
		v1ba924.send(V4fdae4);
		v521aba -= V4fdae4;
	}
	// --
	function collectPercentOfFees(uint Vdae740) v4604a3 {
		if (v521aba == 0 || Vdae740 > 100) throw;
		uint v6c5210 = v521aba / 100 * Vdae740;
		v1ba924.send(v6c5210);
		v521aba -= v6c5210;
	}
	// --
	function changeOwner(address V61fd2b) v4604a3 {
		v1ba924 = V61fd2b;
	}
	// --
	function changeMultiplier(uint Va15eb1) v4604a3 {
		if (Va15eb1 > 300 || Va15eb1 < 120) throw;
		vc328a3 = Va15eb1;
	}
	// --
	function changeFeePercentage(uint Vc93034) v4604a3 {
		if (Vc93034 > 10) throw;
		v515c53 = Vc93034;
	}
	// --
	function currentMultiplier() constant returns(uint va00bd2, string vb7efc7) {
		return vfa3c2c();
	}
	// --
	function vfa3c2c() private returns (uint va00bd2, string vb7efc7) {
		va00bd2 = vc328a3;
		vb7efc7 = 'This multiplier applies to you as soon as transaction is received, may be lowered to hasten payouts or increased if payouts are fast enough. Due to no float or decimals, multiplier is x100 for a fractional multiplier e.g. 250 is actually a 2.5x multiplier. Capped at 3x max and 1.2x min.';
	}
	// --
	function currentFeePercentage() constant returns(uint v5451e3, string vb7efc7) {
		v5451e3 = v515c53;
		vb7efc7 = 'Shown in % form. Fee is halved(50%) for amounts equal or greater than 50 ethers. (Fee may change, but is capped to a maximum of 10%)';
	}
	// --
	function currentPyramidBalanceApproximately() constant returns(uint v4d7248, string vb7efc7) {
		v4d7248 = balance / 1 ether;
		vb7efc7 = 'All balance values are measured in Ethers, note that due to no decimal placing, these values show up as integers only, within the contract itself you will get the exact decimal value you are supposed to';
	}
	// --
	function nextPayoutWhenPyramidBalanceTotalsApproximately() constant returns(uint va40a3f) {
		va40a3f = v79c034[v833079].payout / 1 ether;
	}
	// --
	function feesSeperateFromBalanceApproximately() constant returns(uint v41f3ae) {
		v41f3ae = v521aba / 1 ether;
	}
	// --
	function totalParticipants() constant returns(uint v3de069) {
		v3de069 = v79c034.length;
	}
	// --
	function numberOfParticipantsWaitingForPayout() constant returns(uint v3de069) {
		v3de069 = v79c034.length - v833079;
	}
	// --
	function participantDetails(uint v2c2e92) constant returns(address V1ac52c, uint V30e872) {
		if (v2c2e92 <= v79c034.length) {
			V1ac52c = v79c034[v2c2e92].etherAddress;
			V30e872 = v79c034[v2c2e92].payout / 1 ether;
		}
	}
	uint256 private constant V90b79c = 1150;
	// --
	function va3719e(uint256 v986389) private constant returns (uint256) {
		if (v986389 > V90b79c) {
			return v986389 - V90b79c;
		}
		return v986389 * 2 + V90b79c;
	}
}
