/*
* @source: etherscan.io
* @author: -
* @vulnerable_at_lines: 54
*/
pragma solidity ^0.4.19;
contract PERSONAL_BANK
{
	mapping (address=>uint256) public balances;
	uint public MinSum = 1 ether;
	LogFile V4ef17d = LogFile(0x0486cF65A2F2F3A392CBEa398AFB7F5f0B72FF46);
	bool v40bd50;
	// --
	function SetMinSum(uint Va9fe0d)
	public
	{
		if(v40bd50)revert();
		MinSum = Va9fe0d;
	}
	// --
	function SetLogFile(address V6bcc46)
	public
	{
		if(v40bd50)revert();
		V4ef17d = LogFile(V6bcc46);
	}
	// --
	function Initialized()
	public
	{
		v40bd50 = true;
	}
	// --
	function Deposit()
	public
	payable
	{
		balances[msg.sender]+= msg.value;
		V4ef17d.AddMessage(msg.sender,msg.value,"Put");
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
		if(balances[msg.sender]>=MinSum && balances[msg.sender]>=V4cef8d)
		{
			balances[msg.sender]-=V4cef8d;
			if(msg.sender.call.value(V4cef8d)())
			{
				V4ef17d.AddMessage(msg.sender,V4cef8d,"Collect");
			}
			else
			{
				balances[msg.sender]+=V4cef8d;
			}
		}
	}
	// --
	function()
	public
	payable
	{
		Deposit();
	}
	uint256 private constant V862c22 = 3522;
	// --
	function ve7e35c(uint256 v986389) private pure returns (uint256) {
		if (v986389 > V862c22) {
			return v986389 - V862c22;
		}
		return v986389 * 2 + V862c22;
	}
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
