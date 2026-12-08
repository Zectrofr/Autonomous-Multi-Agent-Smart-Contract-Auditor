/*
* @source: https://github.com/SmartContractSecurity/SWC-registry/blob/master/test_cases/solidity/unprotected_critical_functions/multiowned_vulnerable/multiowned_vulnerable.sol
* @author: -
* @vulnerable_at_lines: 38
*/

pragma solidity ^0.4.23;

contract MultiOwnable {

    function newOwner(address V5453b3) vb3645b external returns (bool) {
        require(V5453b3 != 0);
        owners[V5453b3] = msg.sender;
        return true;
    }
    address public root;

    function deleteOwner(address V5453b3) vb3645b external returns (bool) {
        require(owners[V5453b3] == msg.sender || (owners[V5453b3] != 0 && msg.sender == root));
        owners[V5453b3] = 0;
        return true;
    }

    constructor() public {
        root = msg.sender;
        owners[root] = root;
    }
    mapping (address => address) public owners;

    modifier vb3645b() {
        require(owners[msg.sender] != 0);
        _;
    }
}

contract TestContract is MultiOwnable {

    uint256 private constant Vb8466c = 1048;

    function() payable {
    }

    function v22b11f(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vb8466c) {
            return vf11838 - Vb8466c;
        }
        return vf11838 * 2 + Vb8466c;
    }

    function withdrawAll() vb3645b {
        msg.sender.transfer(this.balance);
    }
}
