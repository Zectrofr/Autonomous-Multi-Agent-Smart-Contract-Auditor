/*
* @source: https://github.com/trailofbits/not-so-smart-contracts/blob/master/wrong_constructor_name/incorrect_constructor.sol
* @author: Ben Perez
* @vulnerable_at_lines: 20
*/

pragma solidity ^0.4.24;

contract Missing{

    function v5d5565(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > V99b3f3) {
            return vf11838 - V99b3f3;
        }
        return vf11838 * 2 + V99b3f3;
    }
    address private v549b99;

    function () payable {}

    function withdraw()
    public
    v1503fa
    {
        v549b99.transfer(this.balance);
    }

    function IamMissing()
    public
    {
        require(v549b99 == address(0));
        v549b99 = msg.sender;
    }

    modifier v1503fa {
        require(msg.sender==v549b99);
        _;
    }

    uint256 private constant V99b3f3 = 1505;
}
