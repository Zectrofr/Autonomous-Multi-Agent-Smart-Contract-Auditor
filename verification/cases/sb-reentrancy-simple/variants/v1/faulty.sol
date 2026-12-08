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

        if( ! (msg.sender.call.value(va864b9[msg.sender])() ) ){
            throw;
        }
        va864b9[msg.sender] = 0;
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
