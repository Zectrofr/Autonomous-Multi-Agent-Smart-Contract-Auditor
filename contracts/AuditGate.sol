// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @notice The read surface of AuditRegistry that the gate needs.
interface IAuditRegistry {
    function isIssuer(address issuer) external view returns (bool);
    function count() external view returns (uint256);
    function latest(address issuer, bytes32 targetId) external view returns (uint256);
    function revoked(uint256 id) external view returns (bool);
    function supersededBy(uint256 id) external view returns (uint256);
    function get(uint256 id) external view returns (address issuer, bytes32 targetId, bytes32 runtimeCodeHash,
                                                    bytes32 manifestHash, bytes32 reportHash, uint8 verdict,
                                                    uint64 blockNumber, uint256 supersedes);
}

/// @notice Optional view a proxy target exposes so the gate can bind its current implementation.
interface IImplementationView {
    function implementation() external view returns (address);
}

/// @title AuditGate (X2.1 policy contract over AuditRegistry records)
/// @notice Decides whether a consumer may use a deployed contract ("admit") or must not ("deny").
///
///         A registry record proves PROVENANCE ONLY: that an authorized issuer committed these
///         evidence bytes (sha256) for this scoped target. It never proves the target is safe, that
///         the audit was correct or complete, or that the evidence is still available. An ADMIT from
///         this gate is a policy decision by the configured attesters, not a safety guarantee.
///
///         The research verdict and the policy decision stay distinct:
///         - Research verdicts live in AuditRegistry (CONFIRMED / UNCONFIRMED / VERIFIED_NEGATIVE_SCOPE).
///         - Admission needs a separate, scoped policy ATTESTATION from an authorized attester that names
///           one registry record. The absence of a CONFIRMED finding never admits on its own.
///
///         Demo policy (guide X2.1), evaluated in this order for each active attester's latest attestation:
///           revoked attestation -> DENY_REVOKED; expired -> DENY_EXPIRED; attester says deny -> DENY_POLICY;
///           record missing -> DENY_UNKNOWN; record issuer not allowlisted here or no longer a registry
///           issuer -> DENY_UNAUTHORIZED_ISSUER; record revoked -> DENY_REVOKED; record superseded (not the
///           issuer's latest) -> DENY_SUPERSEDED; record manifest hash differs from the attested one ->
///           DENY_EVIDENCE_MISMATCH; the record, or any allowlisted issuer's latest unrevoked record for the
///           same targetId, is CONFIRMED -> DENY_CONFIRMED; deployed code (or the proxy's current
///           implementation) does not hash (sha256) to the record's runtimeCodeHash -> DENY_IDENTITY_MISMATCH.
///         Across attesters: no attestation -> DENY_UNKNOWN; any deny -> that deny (an admit together
///         with an explicit attester deny -> DENY_CONFLICTING); admits naming different records ->
///         DENY_CONFLICTING; otherwise ADMIT.
///
///         Trust: the admin chooses issuers and attesters; each attester supplies the trust for its
///         admissions. If an attester key is lost or leaked, the admin removes it (setAttester false):
///         its attestations stop counting at once. A lost issuer key is handled the same way with
///         setIssuer here and in the registry. The chain does not verify audit correctness.
contract AuditGate {
    enum Decision {
        ADMIT,
        DENY_UNKNOWN,
        DENY_CONFIRMED,
        DENY_SUPERSEDED,
        DENY_REVOKED,
        DENY_EXPIRED,
        DENY_CONFLICTING,
        DENY_IDENTITY_MISMATCH,
        DENY_EVIDENCE_MISMATCH,
        DENY_UNAUTHORIZED_ISSUER,
        DENY_POLICY
    }

    struct Attestation {
        address attester;
        address target;          // the deployed contract on this chain the decision is about
        address implementation;  // 0, or the implementation a proxy target must currently point to
        uint256 recordId;        // the AuditRegistry record this attestation relies on
        bytes32 manifestHash;    // must equal the record's manifestHash (the evidence the attester reviewed)
        bytes32 scopeHash;       // sha256 of the attester's off-chain scope statement
        uint64 expiresAt;        // unix time; 0 = no expiry
        bool admit;              // the attester's policy decision; false = explicit deny
        uint256 supersedes;      // the attester's previous latest attestation for target, 0 if none
    }

    uint8 internal constant VERDICT_CONFIRMED = 1;
    uint256 public constant MAX_PARTIES = 16;

    IAuditRegistry public immutable registry;
    address public immutable admin;

    mapping(address => bool) public isAttester;
    mapping(address => bool) public isTrustedIssuer;
    address[] private _attesters;
    address[] private _issuers;

    Attestation[] private _attestations;                                  // id = index + 1
    mapping(uint256 => bool) public attestationRevoked;
    mapping(uint256 => uint256) public attestationSupersededBy;
    mapping(address => mapping(address => uint256)) private _latest;     // attester -> target -> id

    event AttesterSet(address indexed attester, bool allowed);
    event TrustedIssuerSet(address indexed issuer, bool allowed);
    event Attested(uint256 indexed id, address indexed attester, address indexed target, uint256 recordId,
                   bool admit, uint64 expiresAt, uint256 supersedes);
    event AttestationRevoked(uint256 indexed id, address indexed attester, bytes32 reasonHash);

    error NotAdmin();
    error NotAttester();
    error TooMany();
    error ZeroValue();
    error UnknownRecord(uint256 id);
    error UnknownAttestation(uint256 id);
    error BadSupersession(uint256 id);
    error AlreadyRevoked(uint256 id);

    constructor(IAuditRegistry registry_) {
        if (address(registry_) == address(0)) revert ZeroValue();
        registry = registry_;
        admin = msg.sender;
    }

    // ---- administration --------------------------------------------------------------------

    function setAttester(address attester, bool allowed) external {
        _onlyAdmin();
        _setParty(_attesters, isAttester, attester, allowed);
        emit AttesterSet(attester, allowed);
    }

    /// @notice Research issuers whose registry records this gate accepts (a subset of the registry's issuers).
    function setTrustedIssuer(address issuer, bool allowed) external {
        _onlyAdmin();
        _setParty(_issuers, isTrustedIssuer, issuer, allowed);
        emit TrustedIssuerSet(issuer, allowed);
    }

    // ---- attestations ----------------------------------------------------------------------

    /// @notice Record a scoped policy decision for `target`. Append-only: a second attestation by the
    ///         same attester for the same target must name the current latest one in `supersedes`.
    function attest(address target, address implementation, uint256 recordId, bytes32 manifestHash,
                    bytes32 scopeHash, uint64 expiresAt, bool admit, uint256 supersedes)
        external returns (uint256 id)
    {
        if (!isAttester[msg.sender]) revert NotAttester();
        if (target == address(0) || manifestHash == 0 || scopeHash == 0) revert ZeroValue();
        if (recordId == 0 || recordId > registry.count()) revert UnknownRecord(recordId);
        uint256 current = _latest[msg.sender][target];
        if (supersedes != current) revert BadSupersession(supersedes);
        _attestations.push(Attestation(msg.sender, target, implementation, recordId, manifestHash, scopeHash,
                                       expiresAt, admit, supersedes));
        id = _attestations.length;
        if (supersedes != 0) attestationSupersededBy[supersedes] = id;
        _latest[msg.sender][target] = id;
        emit Attested(id, msg.sender, target, recordId, admit, expiresAt, supersedes);
    }

    function revokeAttestation(uint256 id, bytes32 reasonHash) external {
        Attestation storage a = _get(id);
        if (a.attester != msg.sender) revert NotAttester();
        if (attestationRevoked[id]) revert AlreadyRevoked(id);
        attestationRevoked[id] = true;
        emit AttestationRevoked(id, msg.sender, reasonHash);
    }

    // ---- decision --------------------------------------------------------------------------

    /// @notice The gate's policy decision for `target` now, and the attestation it rests on
    ///         (0 when there is none, or when attesters conflict).
    function decide(address target) public view returns (Decision decision, uint256 attestationId) {
        bool seen;
        bool anyAdmit;
        bool anyPolicyDeny;
        uint256 admitId;
        uint256 admitRecord;
        Decision deny = Decision.ADMIT;
        uint256 denyId;
        for (uint256 i = 0; i < _attesters.length; i++) {
            address att = _attesters[i];
            if (!isAttester[att]) continue;
            uint256 id = _latest[att][target];
            if (id == 0) continue;
            seen = true;
            Decision d = _evaluate(id);
            if (d == Decision.ADMIT) {
                if (anyAdmit && _attestations[id - 1].recordId != admitRecord) return (Decision.DENY_CONFLICTING, 0);
                anyAdmit = true;
                admitId = id;
                admitRecord = _attestations[id - 1].recordId;
            } else {
                if (d == Decision.DENY_POLICY) anyPolicyDeny = true;
                if (deny == Decision.ADMIT) {
                    deny = d;
                    denyId = id;
                }
            }
        }
        if (!seen) return (Decision.DENY_UNKNOWN, 0);
        if (anyAdmit && anyPolicyDeny) return (Decision.DENY_CONFLICTING, 0);
        if (deny != Decision.ADMIT) return (deny, denyId);
        return (Decision.ADMIT, admitId);
    }

    function isAdmitted(address target) external view returns (bool) {
        (Decision d,) = decide(target);
        return d == Decision.ADMIT;
    }

    /// @notice Decision for one attestation, ignoring the other attesters.
    function evaluate(uint256 id) external view returns (Decision) {
        _get(id);
        return _evaluate(id);
    }

    function _evaluate(uint256 id) internal view returns (Decision) {
        Attestation storage a = _attestations[id - 1];
        if (attestationRevoked[id]) return Decision.DENY_REVOKED;
        if (a.expiresAt != 0 && block.timestamp >= a.expiresAt) return Decision.DENY_EXPIRED;
        if (!a.admit) return Decision.DENY_POLICY;
        if (a.recordId == 0 || a.recordId > registry.count()) return Decision.DENY_UNKNOWN;
        (address issuer, bytes32 targetId, bytes32 codeHash, bytes32 manifestHash,,uint8 verdict,,) =
            registry.get(a.recordId);
        if (!isTrustedIssuer[issuer] || !registry.isIssuer(issuer)) return Decision.DENY_UNAUTHORIZED_ISSUER;
        if (registry.revoked(a.recordId)) return Decision.DENY_REVOKED;
        if (registry.supersededBy(a.recordId) != 0) return Decision.DENY_SUPERSEDED;
        if (manifestHash != a.manifestHash) return Decision.DENY_EVIDENCE_MISMATCH;
        if (verdict == VERDICT_CONFIRMED || _anyConfirmed(targetId)) return Decision.DENY_CONFIRMED;
        if (!_codeMatches(a, codeHash)) return Decision.DENY_IDENTITY_MISMATCH;
        return Decision.ADMIT;
    }

    /// @dev Any allowlisted issuer's latest unrevoked record for the same scoped target says CONFIRMED.
    function _anyConfirmed(bytes32 targetId) internal view returns (bool) {
        for (uint256 i = 0; i < _issuers.length; i++) {
            address iss = _issuers[i];
            if (!isTrustedIssuer[iss]) continue;
            uint256 rid = registry.latest(iss, targetId);
            if (rid == 0 || registry.revoked(rid)) continue;
            (,,,,, uint8 v,,) = registry.get(rid);
            if (v == VERDICT_CONFIRMED) return true;
        }
        return false;
    }

    /// @dev The code that would run must be the code the record names (sha256 of runtime bytes).
    ///      For a proxy, the target must currently report the attested implementation.
    function _codeMatches(Attestation storage a, bytes32 codeHash) internal view returns (bool) {
        address codeAt = a.target;
        if (a.implementation != address(0)) {
            (bool ok, bytes memory ret) =
                a.target.staticcall(abi.encodeWithSelector(IImplementationView.implementation.selector));
            if (!ok || ret.length != 32 || abi.decode(ret, (address)) != a.implementation) return false;
            codeAt = a.implementation;
        }
        bytes memory code = codeAt.code;
        return code.length != 0 && sha256(code) == codeHash;
    }

    // ---- reads -----------------------------------------------------------------------------

    function attestationCount() external view returns (uint256) {
        return _attestations.length;
    }

    function latestAttestation(address attester, address target) external view returns (uint256) {
        return _latest[attester][target];
    }

    function getAttestation(uint256 id) external view returns (Attestation memory) {
        return _get(id);
    }

    function attesters() external view returns (address[] memory) {
        return _attesters;
    }

    function trustedIssuers() external view returns (address[] memory) {
        return _issuers;
    }

    // ---- internals -------------------------------------------------------------------------

    function _onlyAdmin() internal view {
        if (msg.sender != admin) revert NotAdmin();
    }

    function _setParty(address[] storage list, mapping(address => bool) storage flag, address who, bool allowed)
        internal
    {
        if (who == address(0)) revert ZeroValue();
        if (allowed && !flag[who]) {
            bool listed;
            for (uint256 i = 0; i < list.length; i++) if (list[i] == who) listed = true;
            if (!listed) {
                if (list.length >= MAX_PARTIES) revert TooMany();
                list.push(who);
            }
        }
        flag[who] = allowed;
    }

    function _get(uint256 id) internal view returns (Attestation storage) {
        if (id == 0 || id > _attestations.length) revert UnknownAttestation(id);
        return _attestations[id - 1];
    }
}
