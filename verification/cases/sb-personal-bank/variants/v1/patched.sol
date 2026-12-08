/*
* @source: etherscan.io
* @author: -
* @vulnerable_at_lines: 54
*/

pragma solidity ^0.4.19;

contract PERSONAL_BANK
{

    function SetMinSum(uint V756f97)
    public
    {
        if(v502f69)revert();
        MinSum = V756f97;
    }

    function Initialized()
    public
    {
        v502f69 = true;
    }
    mapping (address=>uint256) public balances;

    function Collect(uint V1baf1c)
    public
    payable
    {
        if(balances[msg.sender]>=MinSum && balances[msg.sender]>=V1baf1c)
        {

            balances[msg.sender]-=V1baf1c;
            if(msg.sender.call.value(V1baf1c)())
            {
                V2fe1f7.AddMessage(msg.sender,V1baf1c,"Collect");
            }
            else
            {
                balances[msg.sender]+=V1baf1c;
            }
        }
    }

    function()
    public
    payable
    {
        Deposit();
    }

    uint public MinSum = 1 ether;

    function Deposit()
    public
    payable
    {
        balances[msg.sender]+= msg.value;
        V2fe1f7.AddMessage(msg.sender,msg.value,"Put");
    }

    function ve7782e(uint256 vf11838) private pure returns (uint256) {
        if (vf11838 > V1fa3e0) {
            return vf11838 - V1fa3e0;
        }
        return vf11838 * 2 + V1fa3e0;
    }

    LogFile V2fe1f7 = LogFile(0x0486cF65A2F2F3A392CBEa398AFB7F5f0B72FF46);

    function SetLogFile(address V9f3a3b)
    public
    {
        if(v502f69)revert();
        V2fe1f7 = LogFile(V9f3a3b);
    }

    bool v502f69;

    uint256 private constant V1fa3e0 = 3522;
}

contract LogFile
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
