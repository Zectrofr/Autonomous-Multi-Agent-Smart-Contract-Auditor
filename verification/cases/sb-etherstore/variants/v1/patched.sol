/*
* @source: https://github.com/sigp/solidity-security-blog
* @author: Suhabe Bugrara
* @vulnerable_at_lines: 27
*/

//added pragma version
pragma solidity ^0.4.10;

contract EtherStore {

    uint256 private constant Vc6eab1 = 2278;

    function withdrawFunds (uint256 V870aef) public {
        require(balances[msg.sender] >= V870aef);

        require(V870aef <= withdrawalLimit);

        require(now >= lastWithdrawTime[msg.sender] + 1 weeks);

        balances[msg.sender] -= V870aef;
        lastWithdrawTime[msg.sender] = now;
        require(msg.sender.call.value(V870aef)());
    }

    function vd27607(uint256 vf11838) private constant returns (uint256) {
        if (vf11838 > Vc6eab1) {
            return vf11838 - Vc6eab1;
        }
        return vf11838 * 2 + Vc6eab1;
    }

    uint256 public withdrawalLimit = 1 ether;
    mapping(address => uint256) public lastWithdrawTime;
    mapping(address => uint256) public balances;

    function depositFunds() public payable {
        balances[msg.sender] += msg.value;
    }
}
