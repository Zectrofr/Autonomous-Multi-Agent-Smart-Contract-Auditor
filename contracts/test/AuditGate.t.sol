// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Test} from "forge-std/Test.sol";
import {AuditRegistry} from "../AuditRegistry.sol";
import {AuditGate, IAuditRegistry} from "../AuditGate.sol";
import {GatedEscrow} from "../demo/GatedEscrow.sol";

contract DemoTarget {
    uint256 public x;
    function set(uint256 v) external { x = v; }
    receive() external payable {}
}

contract DemoTargetV2 {
    uint256 public x;
    function set(uint256 v) external { x = v + 1; }
    receive() external payable {}
}

/// Minimal proxy stand-in: it only has to report its implementation for the gate's identity check.
contract DemoProxy {
    address public implementation;
    constructor(address impl) { implementation = impl; }
    function upgrade(address impl) external { implementation = impl; }
    receive() external payable {}
}

contract AuditGateTest is Test {
    AuditRegistry reg;
    AuditGate gate;
    GatedEscrow escrow;
    DemoTarget target;

    address issuer = address(0x1551);
    address issuer2 = address(0x1552);
    address rogueIssuer = address(0x1666);       // a registry issuer the gate does not trust
    address attester = address(0xA77E);
    address attester2 = address(0xA77F);
    address stranger = address(0xBAD);

    bytes32 constant TID = keccak256("scoped target identity");
    bytes32 constant MANIFEST = keccak256("manifest bytes");
    bytes32 constant REPORT = keccak256("report entry");
    bytes32 constant SCOPE = keccak256("attester scope statement");

    uint8 constant CONFIRMED = 1;
    uint8 constant UNCONFIRMED = 2;

    function setUp() public {
        reg = new AuditRegistry();
        reg.setIssuer(issuer, true);
        reg.setIssuer(issuer2, true);
        reg.setIssuer(rogueIssuer, true);
        gate = new AuditGate(IAuditRegistry(address(reg)));
        gate.setTrustedIssuer(issuer, true);
        gate.setTrustedIssuer(issuer2, true);
        gate.setAttester(attester, true);
        gate.setAttester(attester2, true);
        escrow = new GatedEscrow{value: 10 ether}(gate);
        target = new DemoTarget();
    }

    // ---- helpers ----
    function _codeHash(address a) internal view returns (bytes32) {
        return sha256(a.code);
    }

    function _commit(address who, uint8 verdict, bytes32 codeHash, uint256 supersedes) internal returns (uint256) {
        vm.prank(who);
        return reg.commit(TID, codeHash, MANIFEST, REPORT, verdict, supersedes);
    }

    function _attest(address who, address tgt, uint256 rid, uint64 exp, bool admit, uint256 supersedes)
        internal returns (uint256)
    {
        vm.prank(who);
        return gate.attest(tgt, address(0), rid, MANIFEST, SCOPE, exp, admit, supersedes);
    }

    function _decision(address tgt) internal view returns (AuditGate.Decision d) {
        (d,) = gate.decide(tgt);
    }

    function _admitted() internal returns (uint256 rid, uint256 aid) {
        rid = _commit(issuer, UNCONFIRMED, _codeHash(address(target)), 0);
        aid = _attest(attester, address(target), rid, 0, true, 0);
    }

    // ---- allowed ----
    function test_allowed_with_scoped_attestation() public {
        (, uint256 aid) = _admitted();
        (AuditGate.Decision d, uint256 used) = gate.decide(address(target));
        assertEq(uint8(d), uint8(AuditGate.Decision.ADMIT));
        assertEq(used, aid);
        assertTrue(gate.isAdmitted(address(target)));
        escrow.release(payable(address(target)), 1 ether);
        assertEq(address(target).balance, 1 ether);
    }

    // ---- unknown ----
    function test_unknown_target_denied() public {
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_UNKNOWN));
        vm.expectRevert(abi.encodeWithSelector(GatedEscrow.Denied.selector, AuditGate.Decision.DENY_UNKNOWN));
        escrow.release(payable(address(target)), 1 ether);
    }

    function test_unconfirmed_record_alone_does_not_admit() public {
        _commit(issuer, UNCONFIRMED, _codeHash(address(target)), 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_UNKNOWN));
    }

    function test_attestation_for_another_target_does_not_count() public {
        uint256 rid = _commit(issuer, UNCONFIRMED, _codeHash(address(target)), 0);
        DemoTarget other = new DemoTarget();
        _attest(attester, address(other), rid, 0, true, 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_UNKNOWN));
    }

    // ---- blocked: confirmed ----
    function test_confirmed_record_blocked() public {
        uint256 rid = _commit(issuer, CONFIRMED, _codeHash(address(target)), 0);
        _attest(attester, address(target), rid, 0, true, 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_CONFIRMED));
        vm.expectRevert(abi.encodeWithSelector(GatedEscrow.Denied.selector, AuditGate.Decision.DENY_CONFIRMED));
        escrow.release(payable(address(target)), 1 ether);
    }

    function test_confirmed_by_another_trusted_issuer_blocks() public {
        _admitted();
        _commit(issuer2, CONFIRMED, _codeHash(address(target)), 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_CONFIRMED));
    }

    function test_confirmed_from_untrusted_issuer_is_ignored() public {
        _admitted();
        _commit(rogueIssuer, CONFIRMED, _codeHash(address(target)), 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.ADMIT));
    }

    // ---- superseded ----
    function test_superseded_record_denied_until_reattested() public {
        (uint256 rid, uint256 aid) = _admitted();
        uint256 rid2 = _commit(issuer, UNCONFIRMED, _codeHash(address(target)), rid);
        assertEq(reg.supersededBy(rid), rid2);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_SUPERSEDED));
        uint256 aid2 = _attest(attester, address(target), rid2, 0, true, aid);
        assertEq(gate.attestationSupersededBy(aid), aid2);
        (AuditGate.Decision d, uint256 used) = gate.decide(address(target));
        assertEq(uint8(d), uint8(AuditGate.Decision.ADMIT));
        assertEq(used, aid2);
    }

    function test_superseding_with_confirmed_blocks() public {
        (uint256 rid, uint256 aid) = _admitted();
        uint256 rid2 = _commit(issuer, CONFIRMED, _codeHash(address(target)), rid);
        _attest(attester, address(target), rid2, 0, true, aid);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_CONFIRMED));
    }

    // ---- wrong issuer ----
    function test_record_from_untrusted_issuer_denied() public {
        uint256 rid = _commit(rogueIssuer, UNCONFIRMED, _codeHash(address(target)), 0);
        _attest(attester, address(target), rid, 0, true, 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_UNAUTHORIZED_ISSUER));
    }

    function test_issuer_removed_from_registry_denied() public {
        _admitted();
        reg.setIssuer(issuer, false);       // e.g. issuer key loss
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_UNAUTHORIZED_ISSUER));
    }

    function test_issuer_removed_from_gate_denied() public {
        _admitted();
        gate.setTrustedIssuer(issuer, false);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_UNAUTHORIZED_ISSUER));
    }

    // ---- expired ----
    function test_expired_attestation_denied() public {
        uint256 rid = _commit(issuer, UNCONFIRMED, _codeHash(address(target)), 0);
        _attest(attester, address(target), rid, uint64(block.timestamp + 1 days), true, 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.ADMIT));
        vm.warp(block.timestamp + 1 days);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_EXPIRED));
    }

    // ---- revoked ----
    function test_revoked_record_denied() public {
        (uint256 rid,) = _admitted();
        vm.prank(issuer);
        reg.revoke(rid, keccak256("reason"));
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_REVOKED));
    }

    function test_revoked_attestation_denied() public {
        (, uint256 aid) = _admitted();
        vm.prank(attester);
        gate.revokeAttestation(aid, keccak256("reason"));
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_REVOKED));
        vm.prank(attester);
        vm.expectRevert(abi.encodeWithSelector(AuditGate.AlreadyRevoked.selector, aid));
        gate.revokeAttestation(aid, keccak256("again"));
    }

    function test_only_own_attestation_can_be_revoked() public {
        (, uint256 aid) = _admitted();
        vm.prank(attester2);
        vm.expectRevert(AuditGate.NotAttester.selector);
        gate.revokeAttestation(aid, keccak256("x"));
    }

    // ---- identity ----
    function test_code_mismatch_denied() public {
        DemoTargetV2 other = new DemoTargetV2();
        uint256 rid = _commit(issuer, UNCONFIRMED, _codeHash(address(other)), 0);   // record is for other code
        _attest(attester, address(target), rid, 0, true, 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_IDENTITY_MISMATCH));
    }

    function test_stale_proxy_implementation_denied() public {
        DemoTarget impl = new DemoTarget();
        DemoProxy proxy = new DemoProxy(address(impl));
        uint256 rid = _commit(issuer, UNCONFIRMED, _codeHash(address(impl)), 0);
        vm.prank(attester);
        gate.attest(address(proxy), address(impl), rid, MANIFEST, SCOPE, 0, true, 0);
        assertEq(uint8(_decision(address(proxy))), uint8(AuditGate.Decision.ADMIT));
        proxy.upgrade(address(new DemoTargetV2()));
        assertEq(uint8(_decision(address(proxy))), uint8(AuditGate.Decision.DENY_IDENTITY_MISMATCH));
    }

    function test_target_without_code_denied() public {
        uint256 rid = _commit(issuer, UNCONFIRMED, _codeHash(address(target)), 0);
        _attest(attester, address(0xE0A), rid, 0, true, 0);
        assertEq(uint8(_decision(address(0xE0A))), uint8(AuditGate.Decision.DENY_IDENTITY_MISMATCH));
    }

    function test_evidence_hash_mismatch_denied() public {
        uint256 rid = _commit(issuer, UNCONFIRMED, _codeHash(address(target)), 0);
        vm.prank(attester);
        gate.attest(address(target), address(0), rid, keccak256("altered manifest"), SCOPE, 0, true, 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_EVIDENCE_MISMATCH));
    }

    // ---- attesters: policy deny, conflict, removal ----
    function test_explicit_policy_deny() public {
        uint256 rid = _commit(issuer, UNCONFIRMED, _codeHash(address(target)), 0);
        _attest(attester, address(target), rid, 0, false, 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_POLICY));
    }

    function test_conflicting_attesters_denied() public {
        (uint256 rid,) = _admitted();
        _attest(attester2, address(target), rid, 0, false, 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_CONFLICTING));
    }

    function test_admits_naming_different_records_conflict() public {
        _admitted();
        uint256 rid2 = _commit(issuer2, UNCONFIRMED, _codeHash(address(target)), 0);
        _attest(attester2, address(target), rid2, 0, true, 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_CONFLICTING));
    }

    function test_two_admits_on_same_record_admit() public {
        (uint256 rid,) = _admitted();
        _attest(attester2, address(target), rid, 0, true, 0);
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.ADMIT));
    }

    function test_removed_attester_stops_counting() public {
        _admitted();
        gate.setAttester(attester, false);  // e.g. attester key loss
        assertEq(uint8(_decision(address(target))), uint8(AuditGate.Decision.DENY_UNKNOWN));
        gate.setAttester(attester, true);   // re-adding does not duplicate the list
        assertEq(gate.attesters().length, 2);
    }

    // ---- unauthorized registration and duplicates ----
    function test_unauthorized_attestation_reverts() public {
        uint256 rid = _commit(issuer, UNCONFIRMED, _codeHash(address(target)), 0);
        vm.prank(stranger);
        vm.expectRevert(AuditGate.NotAttester.selector);
        gate.attest(address(target), address(0), rid, MANIFEST, SCOPE, 0, true, 0);
    }

    function test_unauthorized_registry_commit_reverts() public {
        vm.prank(stranger);
        vm.expectRevert(AuditRegistry.NotIssuer.selector);
        reg.commit(TID, bytes32(uint256(1)), MANIFEST, REPORT, UNCONFIRMED, 0);
    }

    function test_only_admin_configures_gate() public {
        vm.startPrank(stranger);
        vm.expectRevert(AuditGate.NotAdmin.selector);
        gate.setAttester(stranger, true);
        vm.expectRevert(AuditGate.NotAdmin.selector);
        gate.setTrustedIssuer(stranger, true);
        vm.stopPrank();
    }

    function test_attestation_to_unknown_record_reverts() public {
        vm.prank(attester);
        vm.expectRevert(abi.encodeWithSelector(AuditGate.UnknownRecord.selector, 99));
        gate.attest(address(target), address(0), 99, MANIFEST, SCOPE, 0, true, 0);
    }

    function test_duplicate_attestation_must_supersede_explicitly() public {
        (uint256 rid, uint256 aid) = _admitted();
        vm.prank(attester);
        vm.expectRevert(abi.encodeWithSelector(AuditGate.BadSupersession.selector, 0));
        gate.attest(address(target), address(0), rid, MANIFEST, SCOPE, 0, true, 0);
        assertEq(gate.latestAttestation(attester, address(target)), aid);
    }

    function test_duplicate_registry_record_must_supersede_explicitly() public {
        (uint256 rid,) = _admitted();
        bytes32 h = _codeHash(address(target));     // the sha256 precompile is a call: compute it first
        vm.prank(issuer);
        vm.expectRevert(abi.encodeWithSelector(AuditRegistry.BadSupersession.selector, 0));
        reg.commit(TID, h, MANIFEST, REPORT, UNCONFIRMED, 0);
        assertEq(reg.latest(issuer, TID), rid);
    }

    function test_escrow_owner_only() public {
        _admitted();
        vm.prank(stranger);
        vm.expectRevert(GatedEscrow.NotOwner.selector);
        escrow.release(payable(address(target)), 1 ether);
    }
}
