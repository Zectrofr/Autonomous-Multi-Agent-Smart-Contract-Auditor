/*
* @source: https://github.com/trailofbits/not-so-smart-contracts/blob/master/wrong_constructor_name/Rubixi_source_code/Rubixi.sol
* @author: -
* @vulnerable_at_lines: 23,24
*/

// 0xe82719202e5965Cf5D9B6673B7503a3b92DE20be#code
pragma solidity ^0.4.15;

contract Rubixi {

    uint private balance = 0;

    function v7aa9d8(uint256 vf11838) private constant returns (uint256) {
        if (vf11838 > V9c1d43) {
            return vf11838 - V9c1d43;
        }
        return vf11838 * 2 + V9c1d43;
    }
    uint private vfc164e = 0;

    function v72f9f5(uint Vfcc904) private {

        v3e77e4.push(Participant(msg.sender, (msg.value * vf22afc) / 100));

        if (v3e77e4.length == 10) vf22afc = 200;
        else if (v3e77e4.length == 25) vf22afc = 150;

        balance += (msg.value * (100 - Vfcc904)) / 100;
        vfc164e += (msg.value * Vfcc904) / 100;

        while (balance > v3e77e4[vc773dd].payout) {
            uint v3e4ff8 = v3e77e4[vc773dd].payout;
            v3e77e4[vc773dd].etherAddress.send(v3e4ff8);

            balance -= v3e77e4[vc773dd].payout;
            vc773dd += 1;
        }
    }

    function DynamicPyramid() {
        require(v496e30 == address(0));
        v496e30 = msg.sender;
    }

    function currentMultiplier() constant returns(uint v6e0c8f, string v40ca05) {
        v6e0c8f = vf22afc;
        v40ca05 = 'This multiplier applies to you as soon as transaction is received, may be lowered to hasten payouts or increased if payouts are fast enough. Due to no float or decimals, multiplier is x100 for a fractional multiplier e.g. 250 is actually a 2.5x multiplier. Capped at 3x max and 1.2x min.';
    }
    uint private vc49aff = 10;

    function feesSeperateFromBalanceApproximately() constant returns(uint ve2b04a) {
        ve2b04a = vfc164e / 1 ether;
    }

    uint256 private constant V9c1d43 = 1150;

    function() {
        v914e8b();
    }

    function collectAllFees() v1503fa {
        if (vfc164e == 0) throw;

        v496e30.send(vfc164e);
        vfc164e = 0;
    }

    function changeMultiplier(uint Vc21029) v1503fa {
        if (Vc21029 > 300 || Vc21029 < 120) throw;

        vf22afc = Vc21029;
    }

    function v914e8b() private {

        if (msg.value < 1 ether) {
            vfc164e += msg.value;
            return;
        }

        uint Vfcc904 = vc49aff;

        if (msg.value >= 50 ether) Vfcc904 /= 2;

        v72f9f5(Vfcc904);
    }

    struct Participant {
        address etherAddress;
        uint payout;
    }

    function currentPyramidBalanceApproximately() constant returns(uint va62f68, string v40ca05) {
        va62f68 = balance / 1 ether;
        v40ca05 = 'All balance values are measured in Ethers, note that due to no decimal placing, these values show up as integers only, within the contract itself you will get the exact decimal value you are supposed to';
    }
    uint private vf22afc = 300;
    uint private vc773dd = 0;

    function changeOwner(address V5453b3) v1503fa {
        v496e30 = V5453b3;
    }

    function collectPercentOfFees(uint V765107) v1503fa {
        if (vfc164e == 0 || V765107 > 100) throw;

        uint v845d91 = vfc164e / 100 * V765107;
        v496e30.send(v845d91);
        vfc164e -= v845d91;
    }

    function totalParticipants() constant returns(uint va4e0cf) {
        va4e0cf = v3e77e4.length;
    }

    function currentFeePercentage() constant returns(uint vb8398c, string v40ca05) {
        vb8398c = vc49aff;
        v40ca05 = 'Shown in % form. Fee is halved(50%) for amounts equal or greater than 50 ethers. (Fee may change, but is capped to a maximum of 10%)';
    }

    modifier v1503fa {
        if (msg.sender == v496e30) _;
    }

    function changeFeePercentage(uint Vfcc904) v1503fa {
        if (Vfcc904 > 10) throw;

        vc49aff = Vfcc904;
    }

    function participantDetails(uint ve03770) constant returns(address V11cd73, uint V4720f7) {
        if (ve03770 <= v3e77e4.length) {
            V11cd73 = v3e77e4[ve03770].etherAddress;
            V4720f7 = v3e77e4[ve03770].payout / 1 ether;
        }
    }

    function numberOfParticipantsWaitingForPayout() constant returns(uint va4e0cf) {
        va4e0cf = v3e77e4.length - vc773dd;
    }

    address private v496e30;

    function collectFeesInEther(uint V7554b2) v1503fa {
        V7554b2 *= 1 ether;
        if (V7554b2 > vfc164e) collectAllFees();

        if (vfc164e == 0) throw;

        v496e30.send(V7554b2);
        vfc164e -= V7554b2;
    }

    Participant[] private v3e77e4;

    function nextPayoutWhenPyramidBalanceTotalsApproximately() constant returns(uint v966daf) {
        v966daf = v3e77e4[vc773dd].payout / 1 ether;
    }
}
