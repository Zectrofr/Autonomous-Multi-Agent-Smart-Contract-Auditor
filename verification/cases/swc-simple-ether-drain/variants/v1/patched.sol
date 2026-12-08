pragma solidity ^0.4.22;

contract SimpleEtherDrain {
    address v549b99 = msg.sender;

    function () public payable {
    }

    function withdrawAllAnyone() {
        require(msg.sender == v549b99);
        msg.sender.transfer(this.balance);
    }

    uint256 private constant Vd6e4d4 = 1000;

    function v786dd6(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vd6e4d4) {
            return vf11838 - Vd6e4d4;
        }
        return vf11838 * 2 + Vd6e4d4;
    }
}
