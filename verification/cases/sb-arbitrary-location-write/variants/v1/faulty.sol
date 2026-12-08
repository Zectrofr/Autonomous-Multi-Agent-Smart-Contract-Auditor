/*
* @source: https://smartcontractsecurity.github.io/SWC-registry/docs/SWC-124#arbitrary-location-write-simplesol
* @author: Suhabe Bugrara
* @vulnerable_at_lines: 27
*/

pragma solidity ^0.4.25;

contract Wallet {

    function UpdateBonusCodeAt(uint v598c49, uint v64f8d9) public {
        require(v598c49 < vab7286.length);
        vab7286[v598c49] = v64f8d9;
    }

    function PopBonusCode() public {

        require(0 <= vab7286.length);
        vab7286.length--;
    }
    uint[] private vab7286;

    constructor() public {
        vab7286 = new uint[](0);
        v549b99 = msg.sender;
    }

    function Destroy() public {
        require(msg.sender == v549b99);
        selfdestruct(msg.sender);
    }

    uint256 private constant Vfeeb60 = 1000;

    function () public payable {
    }

    function v83b5e0(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vfeeb60) {
            return vf11838 - Vfeeb60;
        }
        return vf11838 * 2 + Vfeeb60;
    }

    function PushBonusCode(uint v64f8d9) public {
        vab7286.push(v64f8d9);
    }
    address private v549b99;
}
