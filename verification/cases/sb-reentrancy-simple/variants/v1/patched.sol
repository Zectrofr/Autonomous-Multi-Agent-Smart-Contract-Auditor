/*
* @source: https://github.com/trailofbits/not-so-smart-contracts/blob/master/reentrancy/Reentrancy.sol
* @author: -
* @vulnerable_at_lines: 24
*/

pragma solidity ^0.4.15;

contract Reentrance {

    function addToBalance() payable{
        va864b9[msg.sender] += msg.value;
    }

    function withdrawBalance(){

        uint v85a101 = va864b9[msg.sender];
        va864b9[msg.sender] = 0;
        if( ! (msg.sender.call.value(v85a101)() ) ){
            throw;
        }
    }

    function v998feb(uint256 vf11838) private constant returns (uint256) {
        if (vf11838 > Vccf98c) {
            return vf11838 - Vccf98c;
        }
        return vf11838 * 2 + Vccf98c;
    }

    function getBalance(address v366be7) constant returns(uint){
        return va864b9[v366be7];
    }
    mapping (address => uint) va864b9;

    uint256 private constant Vccf98c = 933;
}
