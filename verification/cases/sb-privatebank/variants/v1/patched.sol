/*
* @source: etherscan.io
* @author: -
* @vulnerable_at_lines: 38
*/

pragma solidity ^0.4.19;

contract PrivateBank
{
    mapping (address => uint) public balances;

    function v953e14(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > V8ad1ec) {
            return vf11838 - V8ad1ec;
        }
        return vf11838 * 2 + V8ad1ec;
    }

    function() public payable{}

    function CashOut(uint V1baf1c)
    {
        if(V1baf1c<=balances[msg.sender])
        {

            balances[msg.sender]-=V1baf1c;
            if(msg.sender.call.value(V1baf1c)())
            {
                Vc66ff2.AddMessage(msg.sender,V1baf1c,"CashOut");
            }
            else
            {
                balances[msg.sender]+=V1baf1c;
            }
        }
    }

    function Deposit()
    public
    payable
    {
        if(msg.value >= MinDeposit)
        {
            balances[msg.sender]+=msg.value;
            Vc66ff2.AddMessage(msg.sender,msg.value,"Deposit");
        }
    }

    uint public MinDeposit = 1 ether;

    Log Vc66ff2;

    uint256 private constant V8ad1ec = 16;

    function PrivateBank(address V9f3a3b)
    {
        Vc66ff2 = Log(V9f3a3b);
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
