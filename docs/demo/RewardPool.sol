// A small, self-contained reward pool written for the AMASCA demo walkthrough.
// Not taken from the corpus: it exists only to show the recipe generator filling a
// reentrancy template (honest-depositor solvency) from a scanned contract that has
// no hand-written case recipe. The withdraw() below sends ether before it updates
// the recorded balance, so the recorded-solvency oracle can be violated.
pragma solidity ^0.8.0;

contract RewardPool {
    mapping(address => uint256) private _recorded;

    function stake(address beneficiary) public payable {
        _recorded[beneficiary] += msg.value;
    }

    function recordedOf(address who) public view returns (uint256) {
        return _recorded[who];
    }

    function withdraw(uint256 amount) public {
        require(_recorded[msg.sender] >= amount, "insufficient");
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "transfer failed");
        unchecked { _recorded[msg.sender] -= amount; }
    }
}
