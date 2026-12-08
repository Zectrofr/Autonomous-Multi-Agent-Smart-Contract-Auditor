pragma solidity ^0.4.22;

contract SimpleEtherDrain {
  address owner = msg.sender;

  function withdrawAllAnyone() {
    require(msg.sender == owner);
    msg.sender.transfer(this.balance);
  }

  function () public payable {
  }

}
