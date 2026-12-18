// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title OwnerModule: owner logic that Treasury runs in its own storage (delegatecall).
/// @dev Storage layout mirrors Treasury: slot 0 is the owner.
contract OwnerModule {
    address public owner;

    function setOwner(address newOwner) external {
        require(msg.sender == owner, "not owner");
        owner = newOwner;
    }
}

/// @title ModuleRouter: forwards owner calls to OwnerModule (delegatecall, no storage of its own).
contract ModuleRouter {
    address public immutable module;

    constructor(address module_) {
        module = module_;
    }

    function setOwner(address newOwner) external {
        (bool ok, ) = module.delegatecall(abi.encodeWithSignature("setOwner(address)", newOwner));
        require(ok, "module call failed");
    }
}

/// @title Treasury (P6.3 challenge stratum, cell depth 3 / one transaction)
/// @notice Holds deposits for its owner. Owner changes run through ModuleRouter into OwnerModule's code.
contract Treasury {
    address public owner;
    address public router;

    constructor(address router_) {
        owner = msg.sender;
        router = router_;
    }

    receive() external payable {}

    function setOwner(address newOwner) external {
        (bool ok, ) = router.delegatecall(abi.encodeWithSignature("setOwner(address)", newOwner));
        require(ok, "router call failed");
    }

    function withdrawAll() external {
        require(msg.sender == owner, "not owner");
        (bool ok, ) = owner.call{value: address(this).balance}("");
        require(ok, "transfer failed");
    }
}
