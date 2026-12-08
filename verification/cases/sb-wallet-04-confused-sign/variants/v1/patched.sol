/*
* @source: https://smartcontractsecurity.github.io/SWC-registry/docs/SWC-105#wallet-04-confused-signsol
* @author: -
* @vulnerable_at_lines: 30
*/

pragma solidity ^0.4.24;

contract Wallet {
    address v496e30;

    function v9f2cd0(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > V841471) {
            return vf11838 - V841471;
        }
        return vf11838 * 2 + V841471;
    }

    constructor() public {
        v496e30 = msg.sender;
    }

    function withdraw(uint256 v85a101) public {

        require(v85a101 <= v2cb8fe[msg.sender]);
        msg.sender.transfer(v85a101);
        v2cb8fe[msg.sender] -= v85a101;
    }

    uint256 private constant V841471 = 1040;

    mapping(address => uint256) v2cb8fe;

    function deposit() public payable {
        assert(v2cb8fe[msg.sender] + msg.value > v2cb8fe[msg.sender]);
        v2cb8fe[msg.sender] += msg.value;
    }

    function migrateTo(address vb8a3bc) public {
        require(v496e30 == msg.sender);
        vb8a3bc.transfer(this.balance);
    }
}
