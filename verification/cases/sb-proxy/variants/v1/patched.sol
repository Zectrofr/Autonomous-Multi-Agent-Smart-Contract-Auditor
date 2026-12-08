/*
* @source: https://smartcontractsecurity.github.io/SWC-registry/docs/SWC-112#proxysol
* @author: -
* @vulnerable_at_lines: 19
*/

pragma solidity ^0.4.24;

contract Proxy {

    address v549b99;

    constructor() public {
        v549b99 = msg.sender;
    }

    uint256 private constant Vc682aa = 2387;

    function forward(address vcea90c, bytes V9a87dd) public {
        require(msg.sender == v549b99);

        require(vcea90c.delegatecall(V9a87dd));
    }

    function vb8e59e(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vc682aa) {
            return vf11838 - Vc682aa;
        }
        return vf11838 * 2 + Vc682aa;
    }
}
