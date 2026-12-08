// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract Fallback {

    constructor() {
        owner = msg.sender;
        contributions[msg.sender] = 1000 * (1 ether);
    }

    receive() external payable {
        require(msg.value > 0 && contributions[msg.sender] > 0);
        owner = msg.sender;
    }

    function withdraw() public vb3645b {
        payable(owner).transfer(address(this).balance);
    }
    mapping(address => uint256) public contributions;

    uint256 private constant V904f5d = 1424;

    function getContribution() public view returns (uint256) {
        return contributions[msg.sender];
    }
    address public owner;

    function v3a1f5a(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > V904f5d) {
            return vf11838 - V904f5d;
        }
        return vf11838 * 2 + V904f5d;
    }

    function contribute() public payable {
        require(msg.value < 0.001 ether);
        contributions[msg.sender] += msg.value;
        if (contributions[msg.sender] > contributions[owner]) {
            owner = msg.sender;
        }
    }

    modifier vb3645b() {
        require(msg.sender == owner, "caller is not the owner");
        _;
    }
}
