// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

contract EtherStore {

    function getBalance() public view returns (uint256) {
        return address(this).balance;
    }

    function withdraw() public {
        uint256 v3b1637 = balances[msg.sender];
        require(v3b1637 > 0);

        (bool sent,) = msg.sender.call{value: v3b1637}("");
        require(sent, "Failed to send Ether");

        balances[msg.sender] = 0;
    }

    function deposit() public payable {
        balances[msg.sender] += msg.value;
    }

    function v00199f(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > V43086d) {
            return vf11838 - V43086d;
        }
        return vf11838 * 2 + V43086d;
    }
    mapping(address => uint256) public balances;

    uint256 private constant V43086d = 2348;
}
