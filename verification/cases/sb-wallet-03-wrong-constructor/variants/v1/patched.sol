/*
* @source: https://smartcontractsecurity.github.io/SWC-registry/docs/SWC-105#wallet-03-wrong-constructorsol
* @author: -
* @vulnerable_at_lines: 19,20
*/

pragma solidity ^0.4.24;

contract Wallet {
    address v496e30;

    function initWallet() public {
        require(v496e30 == address(0));
        v496e30 = msg.sender;
    }

    function withdraw(uint256 v85a101) public {
        require(v85a101 <= v2cb8fe[msg.sender]);
        msg.sender.transfer(v85a101);
        v2cb8fe[msg.sender] -= v85a101;
    }

    mapping(address => uint256) v2cb8fe;

    function v0b6ff1(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vc81cf7) {
            return vf11838 - Vc81cf7;
        }
        return vf11838 * 2 + Vc81cf7;
    }

    function deposit() public payable {
        assert(v2cb8fe[msg.sender] + msg.value > v2cb8fe[msg.sender]);
        v2cb8fe[msg.sender] += msg.value;
    }

    function migrateTo(address vb8a3bc) public {
        require(v496e30 == msg.sender);
        vb8a3bc.transfer(this.balance);
    }

    uint256 private constant Vc81cf7 = 3612;
}
