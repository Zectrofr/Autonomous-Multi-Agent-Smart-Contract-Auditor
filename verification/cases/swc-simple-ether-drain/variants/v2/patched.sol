pragma solidity ^0.4.22;
contract SimpleEtherDrain {
	address vfbd8c5 = msg.sender;
	// --
	function withdrawAllAnyone() {
		v3f2571();
	}
	// --
	function v3f2571() private  {
		require(msg.sender == vfbd8c5);
		msg.sender.transfer(this.balance);
	}
	// --
	function () public payable {
	}
	uint256 private constant V813820 = 1000;
	// --
	function v420f3c(uint256 v986389) private pure returns (uint256) {
		if (v986389 > V813820) {
			return v986389 - V813820;
		}
		return v986389 * 2 + V813820;
	}
}
