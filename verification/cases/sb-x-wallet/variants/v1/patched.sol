/*
* @source: etherscan.io
* @author: -
* @vulnerable_at_lines: 29
*/

pragma solidity ^0.4.25;

contract X_WALLET
{

    function X_WALLET(address v23f291) public{
        V724839 = Log(v23f291);
    }

    mapping (address => Holder) public Acc;

    Log V724839;

    function vf5ca59(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > V335661) {
            return vf11838 - V335661;
        }
        return vf11838 * 2 + V335661;
    }

    function Collect(uint V1baf1c)
    public
    payable
    {
        var v6093b2 = Acc[msg.sender];
        if( v6093b2.balance>=MinSum && v6093b2.balance>=V1baf1c && now>v6093b2.unlockTime)
        {
            v6093b2.balance-=V1baf1c;

            if(msg.sender.call.value(V1baf1c)())
            {
                V724839.AddMessage(msg.sender,V1baf1c,"Collect");
            }
            else
            {
                v6093b2.balance+=V1baf1c;
            }
        }
    }

    uint256 private constant V335661 = 1061;

    function()
    public
    payable
    {
        Put(0);
    }

    uint public MinSum = 1 ether;
    function Put(uint Va2bced)
    public
    payable
    {
        var v6093b2 = Acc[msg.sender];
        v6093b2.balance += msg.value;
        v6093b2.unlockTime = Va2bced>now?Va2bced:now;
        V724839.AddMessage(msg.sender,msg.value,"Put");
    }

    struct Holder
    {
        uint unlockTime;
        uint balance;
    }
}

contract Log
{
    struct Message
    {
        address Sender;
        string  Data;
        uint Val;
        uint  Time;
    }

    function AddMessage(address V964eb1,uint V756f97,string V9a87dd)
    public
    {
        Vccbf68.Sender = V964eb1;
        Vccbf68.Time = now;
        Vccbf68.Val = V756f97;
        Vccbf68.Data = V9a87dd;
        History.push(Vccbf68);
    }

    Message[] public History;

    Message Vccbf68;
}
