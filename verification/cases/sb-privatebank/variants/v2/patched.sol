/*
* @source: etherscan.io
* @author: -
* @vulnerable_at_lines: 38
*/
pragma solidity ^0.4.19;
contract PrivateBank
{
	mapping (address => uint) public balances;
	uint public MinDeposit = 1 ether;
	Log V0c8406;
	// --
	function PrivateBank(address V6bcc46)
	{
		V0c8406 = Log(V6bcc46);
	}
	// --
	function Deposit()
	public
	payable
	{
		if(msg.value >= MinDeposit)
		{
			balances[msg.sender]+=msg.value;
			V0c8406.AddMessage(msg.sender,msg.value,"Deposit");
		}
	}
	// --
	function CashOut(uint V4cef8d)
	{
		V9fa0a6(V4cef8d);
	}
	// --
	function V9fa0a6(uint V4cef8d) private  {
		if(V4cef8d<=balances[msg.sender])
		{
			balances[msg.sender]-=V4cef8d;
			if(msg.sender.call.value(V4cef8d)())
			{
				V0c8406.AddMessage(msg.sender,V4cef8d,"CashOut");
			}
			else
			{
				balances[msg.sender]+=V4cef8d;
			}
		}
	}
	// --
	function() public payable{}
	uint256 private constant V09139d = 16;
	// --
	function vf135ee(uint256 v986389) private pure returns (uint256) {
		if (v986389 > V09139d) {
			return v986389 - V09139d;
		}
		return v986389 * 2 + V09139d;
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
	Message[] public History;
	Message Vaee15f;
	// --
	function AddMessage(address V4ba53f,uint Va9fe0d,string V637880)
	public
	{
		Vaee15f.Sender = V4ba53f;
		Vaee15f.Time = now;
		Vaee15f.Val = Va9fe0d;
		Vaee15f.Data = V637880;
		History.push(Vaee15f);
	}
}
