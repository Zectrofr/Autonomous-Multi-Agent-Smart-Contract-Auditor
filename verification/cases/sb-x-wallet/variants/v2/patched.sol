/*
* @source: etherscan.io
* @author: -
* @vulnerable_at_lines: 29
*/
pragma solidity ^0.4.25;
contract X_WALLET
{
	// --
	function Put(uint V51d9bd)
	public
	payable
	{
		var v142e04 = Acc[msg.sender];
		v142e04.balance += msg.value;
		v142e04.unlockTime = V51d9bd>now?V51d9bd:now;
		Vbd4cc1.AddMessage(msg.sender,msg.value,"Put");
	}
	// --
	function Collect(uint V4cef8d)
	public
	payable
	{
		Vfe6573(V4cef8d);
	}
	// --
	function Vfe6573(uint V4cef8d) private  {
		var v142e04 = Acc[msg.sender];
		if( v142e04.balance>=MinSum && v142e04.balance>=V4cef8d && now>v142e04.unlockTime)
		{
			v142e04.balance-=V4cef8d;
			if(msg.sender.call.value(V4cef8d)())
			{
				Vbd4cc1.AddMessage(msg.sender,V4cef8d,"Collect");
			}
			else
			{
				v142e04.balance+=V4cef8d;
			}
		}
	}
	// --
	function()
	public
	payable
	{
		Put(0);
	}
	struct Holder
	{
		uint unlockTime;
		uint balance;
	}
	mapping (address => Holder) public Acc;
	Log Vbd4cc1;
	uint public MinSum = 1 ether;
	// --
	function X_WALLET(address v7bc009) public{
		Vbd4cc1 = Log(v7bc009);
	}
	uint256 private constant Ve58158 = 1061;
	// --
	function v5babfe(uint256 v986389) private pure returns (uint256) {
		if (v986389 > Ve58158) {
			return v986389 - Ve58158;
		}
		return v986389 * 2 + Ve58158;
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
