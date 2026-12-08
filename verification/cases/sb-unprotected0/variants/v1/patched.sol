/*
* @source: https://github.com/trailofbits/not-so-smart-contracts/blob/master/unprotected_function/Unprotected.sol
* @author: -
* @vulnerable_at_lines: 25
*/

pragma solidity ^0.4.15;

contract Unprotected{
    address private v549b99;

    uint256 private constant V1020fc = 1881;

    function v029abc(uint256 vf11838) private constant returns (uint256) {
        if (vf11838 > V1020fc) {
            return vf11838 - V1020fc;
        }
        return vf11838 * 2 + V1020fc;
    }

    function Unprotected()
    public
    {
        v549b99 = msg.sender;
    }

    function changeOwner(address V4f10bb)
    public
    v1503fa
    {
        v549b99 = V4f10bb;
    }

    modifier v1503fa {
        require(msg.sender==v549b99);
        _;
    }
}
