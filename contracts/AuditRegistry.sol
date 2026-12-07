// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title AuditRegistry (local, append-only commitments to verification evidence)
/// @notice Stores minimal commitments, never source or check payloads. A record
///         binds an issuer to a scoped target identity, the target's runtime
///         code hash, the evidence manifest hash and the report entry hash
///         (all sha256), plus the verdict code.
/// @dev    A commitment proves equality to recorded bytes under sha256. It does
///         not prove the audit is correct, complete, or that the target is safe.
///         Records are never edited or deleted: a newer record may supersede an
///         older one from the same issuer for the same target, and an issuer may
///         revoke its own record. Both are new, explicit state; the old record
///         stays readable.
contract AuditRegistry {
    struct Record {
        address issuer;
        bytes32 targetId;         // sha256 of the scoped target identity
        bytes32 runtimeCodeHash;  // sha256 of the target's runtime bytecode (separate from the source bundle)
        bytes32 manifestHash;     // sha256 of manifest.json bytes
        bytes32 reportHash;       // sha256 of the canonical report entry
        uint8 verdict;            // 0 none, 1 CONFIRMED, 2 UNCONFIRMED, 3 VERIFIED_NEGATIVE_SCOPE
        uint64 blockNumber;
        uint256 supersedes;       // record id this one replaces, 0 if none
    }

    address public immutable admin;
    mapping(address => bool) public isIssuer;
    Record[] private _records;                                  // id = index + 1
    mapping(uint256 => uint256) public supersededBy;            // id -> newer id
    mapping(uint256 => bool) public revoked;
    mapping(address => mapping(bytes32 => uint256)) private _latest;   // issuer -> targetId -> id

    event IssuerSet(address indexed issuer, bool allowed);
    event Committed(uint256 indexed id, address indexed issuer, bytes32 indexed targetId,
                    bytes32 manifestHash, bytes32 reportHash, uint8 verdict, uint256 supersedes);
    event Revoked(uint256 indexed id, address indexed issuer, bytes32 reasonHash);

    error NotAdmin();
    error NotIssuer();
    error BadVerdict();
    error ZeroHash();
    error UnknownRecord(uint256 id);
    error BadSupersession(uint256 id);
    error AlreadyRevoked(uint256 id);

    constructor() {
        admin = msg.sender;
    }

    function setIssuer(address issuer, bool allowed) external {
        if (msg.sender != admin) revert NotAdmin();
        isIssuer[issuer] = allowed;
        emit IssuerSet(issuer, allowed);
    }

    /// @param supersedes 0, or the issuer's current latest record for the same targetId.
    function commit(bytes32 targetId, bytes32 runtimeCodeHash, bytes32 manifestHash, bytes32 reportHash,
                    uint8 verdict, uint256 supersedes) external returns (uint256 id) {
        if (!isIssuer[msg.sender]) revert NotIssuer();
        if (verdict > 3) revert BadVerdict();
        if (targetId == 0 || manifestHash == 0 || reportHash == 0) revert ZeroHash();
        uint256 current = _latest[msg.sender][targetId];
        // Supersession is explicit: a second record for the same issuer and target must name
        // the current latest one; it can never silently replace it, and only the latest can be replaced.
        if (supersedes != current) revert BadSupersession(supersedes);
        _records.push(Record(msg.sender, targetId, runtimeCodeHash, manifestHash, reportHash, verdict,
                             uint64(block.number), supersedes));
        id = _records.length;
        if (supersedes != 0) supersededBy[supersedes] = id;
        _latest[msg.sender][targetId] = id;
        emit Committed(id, msg.sender, targetId, manifestHash, reportHash, verdict, supersedes);
    }

    function revoke(uint256 id, bytes32 reasonHash) external {
        Record storage r = _get(id);
        if (r.issuer != msg.sender) revert NotIssuer();
        if (revoked[id]) revert AlreadyRevoked(id);
        revoked[id] = true;
        emit Revoked(id, msg.sender, reasonHash);
    }

    function count() external view returns (uint256) {
        return _records.length;
    }

    function latest(address issuer, bytes32 targetId) external view returns (uint256) {
        return _latest[issuer][targetId];
    }

    function get(uint256 id) external view returns (address issuer, bytes32 targetId, bytes32 runtimeCodeHash,
                                                    bytes32 manifestHash, bytes32 reportHash, uint8 verdict,
                                                    uint64 blockNumber, uint256 supersedes) {
        Record storage r = _get(id);
        return (r.issuer, r.targetId, r.runtimeCodeHash, r.manifestHash, r.reportHash, r.verdict,
                r.blockNumber, r.supersedes);
    }

    function _get(uint256 id) private view returns (Record storage) {
        if (id == 0 || id > _records.length) revert UnknownRecord(id);
        return _records[id - 1];
    }
}
