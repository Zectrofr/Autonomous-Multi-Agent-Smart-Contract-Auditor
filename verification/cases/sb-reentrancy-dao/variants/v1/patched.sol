/*
* @source: https://github.com/ConsenSys/evm-analyzer-benchmark-suite
* @author: Suhabe Bugrara
* @vulnerable_at_lines: 18
*/

pragma solidity ^0.4.19;

contract ReentrancyDAO {
    mapping (address => uint) va09112;

    function deposit() public payable {
        va09112[msg.sender] += msg.value;
        balance += msg.value;
    }

    function withdrawAll() public {
        uint v6aa917 = va09112[msg.sender];
        if (v6aa917 > 0) {
            balance -= v6aa917;
            va09112[msg.sender] = 0;

            bool v076dc4 = msg.sender.call.value(v6aa917)();
            require (v076dc4);
        }
    }

    uint256 private constant Vb37564 = 2158;
    uint balance;

    function vccefcf(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vb37564) {
            return vf11838 - Vb37564;
        }
        return vf11838 * 2 + Vb37564;
    }
}
