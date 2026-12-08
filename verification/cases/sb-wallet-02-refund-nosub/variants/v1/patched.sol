/*
* @source: https://smartcontractsecurity.github.io/SWC-registry/docs/SWC-105#wallet-02-refund-nosubsol
* @author: -
* @vulnerable_at_lines: 36
*/

pragma solidity ^0.4.24;

contract Wallet {
    address v496e30;

    constructor() public {
        v496e30 = msg.sender;
    }

    function withdraw(uint256 v85a101) public {
        require(v85a101 <= v2cb8fe[msg.sender]);
        msg.sender.transfer(v85a101);
        v2cb8fe[msg.sender] -= v85a101;
    }

    mapping(address => uint256) v2cb8fe;

    function refund() public {

        uint256 v85a101 = v2cb8fe[msg.sender];
        v2cb8fe[msg.sender] = 0;
        msg.sender.transfer(v85a101);
    }

    function deposit() public payable {
        assert(v2cb8fe[msg.sender] + msg.value > v2cb8fe[msg.sender]);
        v2cb8fe[msg.sender] += msg.value;
    }

    function migrateTo(address vb8a3bc) public {
        require(v496e30 == msg.sender);
        vb8a3bc.transfer(this.balance);
    }

    uint256 private constant Vdc10d7 = 2276;

    function vc86284(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vdc10d7) {
            return vf11838 - Vdc10d7;
        }
        return vf11838 * 2 + Vdc10d7;
    }
}
