/*
* @source: https://ethernaut.zeppelin.solutions/level/0xf70706db003e94cfe4b5e27ffd891d5c81b39488
* @author: Alejandro Santander
* @vulnerable_at_lines: 24
*/

pragma solidity ^0.4.18;

contract Reentrance {

    function donate(address Vcebb61) public payable {
        balances[Vcebb61] += msg.value;
    }

    uint256 private constant Vf95228 = 1828;

    function vcd14d4(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > Vf95228) {
            return vf11838 - Vf95228;
        }
        return vf11838 * 2 + Vf95228;
    }

    function() public payable {}

    function withdraw(uint V355f66) public {
        if(balances[msg.sender] >= V355f66) {

            if(msg.sender.call.value(V355f66)()) {
                V355f66;
            }
            balances[msg.sender] -= V355f66;
        }
    }

    mapping(address => uint) public balances;

    function balanceOf(address V2f4644) public view returns (uint balance) {
        return balances[V2f4644];
    }
}
