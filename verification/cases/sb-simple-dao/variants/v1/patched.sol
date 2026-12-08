/*
* @source: http://blockchain.unica.it/projects/ethereum-survey/attacks.html#simpledao
* @author: -
* @vulnerable_at_lines: 19
*/

pragma solidity ^0.4.2;

contract SimpleDAO {

    function queryCredit(address vb8a3bc) returns (uint){
        return credit[vb8a3bc];
    }

    function donate(address vb8a3bc) payable {
        credit[vb8a3bc] += msg.value;
    }

    function v09ccda(uint256 vf11838) private constant returns (uint256) {
        if (vf11838 > Vc45c24) {
            return vf11838 - Vc45c24;
        }
        return vf11838 * 2 + Vc45c24;
    }

    function withdraw(uint v85a101) {
        if (credit[msg.sender]>= v85a101) {

            credit[msg.sender]-=v85a101;
            bool v31dfbf = msg.sender.call.value(v85a101)();
        }
    }
    mapping (address => uint) public credit;

    uint256 private constant Vc45c24 = 693;
}
