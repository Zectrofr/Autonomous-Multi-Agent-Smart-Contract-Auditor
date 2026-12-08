"""AuditGate (X2): build, deploy and demo.

    python -m contracts.gate deploy --network anvil                # own throwaway Anvil: registry + gate + escrow
    python -m contracts.gate deploy --network anvil --rpc-url URL  # an Anvil you started
    python -m contracts.gate deploy --network sepolia [--broadcast]
    python -m contracts.gate demo --run-id demo-p5-fix-14b

Sepolia is used ONLY when SEPOLIA_RPC_URL and AMASCA_SEPOLIA_SIGNER (the name of a key in the gitignored local
keystore, see verification/keystore.py) are set in the environment. The chain id must be 11155111. Without
--broadcast it is a dry run: it prints the plan and gas estimates and sends nothing. No RPC URL, key or other
secret is read from or written to the repository. Every transaction is a raw transaction signed with a keystore
key. There are no unlocked accounts.

A registry record proves provenance only (an authorized issuer committed these evidence bytes for this scoped
target). It never proves the target is safe. An ADMIT from the gate is a policy decision by its attesters.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from evidence.canonical import canonical_sha256, sha256_file, write_canonical
from verification.chain import _post, receipt_ok
from verification.keystore import Keystore, Signer
from verification.recipe import REPO_ROOT
from verification.toolchain import foundry_bin

from .registry import _word, _words

HERE = Path(__file__).resolve().parent
FORGE_OUT = REPO_ROOT / "artifacts" / "_forge" / "contracts" / "out"
SEPOLIA_CHAIN_ID = 11155111
DECISIONS = ["ADMIT", "DENY_UNKNOWN", "DENY_CONFIRMED", "DENY_SUPERSEDED", "DENY_REVOKED", "DENY_EXPIRED",
             "DENY_CONFLICTING", "DENY_IDENTITY_MISMATCH", "DENY_EVIDENCE_MISMATCH", "DENY_UNAUTHORIZED_ISSUER",
             "DENY_POLICY"]
LOCAL_FUND_WEI = 100 * 10 ** 18
LOCAL_GAS = 6_000_000


class GateError(RuntimeError):
    pass


# ---- build -------------------------------------------------------------------------------------

def build() -> Dict[str, Dict[str, Any]]:
    """forge build (offline, pinned solc 0.8.28) and load the three deployable artifacts."""
    proc = subprocess.run([foundry_bin("forge"), "build", "--root", str(HERE)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600)
    if proc.returncode != 0:
        raise GateError(f"forge build failed: {proc.stderr.strip() or proc.stdout.strip()}")
    out = {}
    for src, name in (("AuditRegistry.sol", "AuditRegistry"), ("AuditGate.sol", "AuditGate"),
                      ("GatedEscrow.sol", "GatedEscrow")):
        art = json.loads((FORGE_OUT / src / f"{name}.json").read_text(encoding="utf-8"))
        source = HERE / src if name != "GatedEscrow" else HERE / "demo" / src
        out[name] = {"bytecode": art["bytecode"]["object"], "selectors": art["methodIdentifiers"],
                     "source": source.relative_to(REPO_ROOT).as_posix(), "source_sha256": sha256_file(source)}
    return out


# ---- chain access (raw signed transactions only) -----------------------------------------------

class Chain:
    def __init__(self, url: str, *, local: bool):
        self.url = url
        self.local = local                  # only a local Anvil may be funded with anvil_setBalance
        self.chain_id = int(self.rpc("eth_chainId", []), 16)

    def rpc(self, method: str, params: list) -> Any:
        return _post(self.url, method, params)

    def fund(self, address: str) -> None:
        if not self.local:
            raise GateError("refusing to fund an account on a non-local network")
        self.rpc("anvil_setBalance", [address, hex(LOCAL_FUND_WEI)])

    def tx(self, signer: Signer, to: Optional[str], data: str, value: int = 0, *, send: bool = True) -> Dict[str, Any]:
        base = {"from": signer.address, "data": data, "value": hex(value)}
        if to:
            base["to"] = to
        # Local nodes (container Anvil allows no eth_estimateGas): a fixed limit. Public networks: an estimate.
        gas = LOCAL_GAS if self.local else int(int(self.rpc("eth_estimateGas", [base]), 16) * 1.2) + 10_000
        tx = {"value": value, "gas": gas, "gasPrice": int(self.rpc("eth_gasPrice", []), 16),
              "nonce": int(self.rpc("eth_getTransactionCount", [signer.address, "pending"]), 16),
              "chainId": self.chain_id, "data": data}
        if to:
            tx["to"] = to
        if not send:
            return {"estimated_gas": gas, "gas_price": tx["gasPrice"]}
        raw = signer.sign(tx)
        h = self.rpc("eth_sendRawTransaction", [raw if raw.startswith("0x") else "0x" + raw])
        deadline = time.time() + (30 if self.local else 600)
        while time.time() < deadline:
            r = self.rpc("eth_getTransactionReceipt", [h])
            if r is not None:
                if not receipt_ok(r):
                    raise GateError(f"transaction reverted: {h}")
                return r
            time.sleep(0.05 if self.local else 4)
        raise GateError(f"no receipt for {h}")

    def call(self, to: str, data: str) -> List[str]:
        return _words(self.rpc("eth_call", [{"to": to, "data": data}, "latest"]))

    def code(self, address: str) -> bytes:
        return bytes.fromhex(self.rpc("eth_getCode", [address, "latest"])[2:])


def calldata(art: Dict[str, Any], sig: str, *args: Any) -> str:
    return "0x" + art["selectors"][sig] + "".join(_word(a) for a in args)


def deploy(chain: Chain, signer: Signer, art: Dict[str, Any], *args: Any, value: int = 0,
           send: bool = True) -> Dict[str, Any]:
    data = art["bytecode"] + "".join(_word(a) for a in args)
    r = chain.tx(signer, None, data, value, send=send)
    if not send:
        return r
    return {"address": r["contractAddress"].lower(), "tx": r["transactionHash"], "gas_used": int(r["gasUsed"], 16),
            "block": int(r["blockNumber"], 16)}


def deploy_stack(chain: Chain, keys: Keystore, *, registry: Optional[str] = None, escrow_wei: int = 0,
                 send: bool = True, signer_name: str = "gate-admin") -> Dict[str, Any]:
    """Deploy (optionally) a registry, then AuditGate and the demo GatedEscrow, all from one keystore signer."""
    arts = build()
    admin = keys.signer(signer_name)
    if chain.local:
        chain.fund(admin.address)
    out: Dict[str, Any] = {"chain_id": chain.chain_id, "admin": admin.address, "signer": signer_name,
                           "sources": {k: {"path": v["source"], "sha256": v["source_sha256"]} for k, v in arts.items()},
                           "dry_run": not send}
    if registry is None:
        out["AuditRegistry"] = deploy(chain, admin, arts["AuditRegistry"], send=send)
        registry = out["AuditRegistry"].get("address")
    else:
        out["AuditRegistry"] = {"address": registry.lower(), "reused": True}
    if not send:                              # gate/escrow constructor args need deployed addresses
        out["AuditGate"] = {"note": "estimated after the registry exists"}
        return out
    out["AuditGate"] = deploy(chain, admin, arts["AuditGate"], registry)
    out["GatedEscrow"] = deploy(chain, admin, arts["GatedEscrow"], out["AuditGate"]["address"], value=escrow_wei)
    for k in ("AuditRegistry", "AuditGate", "GatedEscrow"):
        if "address" in out[k]:
            out[k]["runtime_code_sha256"] = hashlib.sha256(chain.code(out[k]["address"])).hexdigest()
    return out


# ---- demo --------------------------------------------------------------------------------------

def _entry(report: Dict[str, Any], finding_id: str) -> Dict[str, Any]:
    for e in report["entries"]:
        if e["finding_id"] == finding_id:
            return e
    raise GateError(f"{finding_id} not in report")


def _check_evidence(run_dir: Path, e: Dict[str, Any], commitments: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Independent hash checks before anything is committed: manifest bytes, evidence validation, and the
    report entry hash the run itself committed."""
    from agent.report import entry_hash
    from evidence.validate import validate
    mpath = run_dir / e["evidence"]["manifest"]
    got = "sha256:" + sha256_file(mpath)
    problems = validate(mpath.parent)
    committed = [c for c in commitments if c["finding_id"] == e["finding_id"]]
    rh = "sha256:" + entry_hash(e)
    return {"manifest": e["evidence"]["manifest"], "manifest_sha256": got,
            "manifest_matches_report": got == e["evidence"]["manifest_sha256"],
            "evidence_validates": not problems, "validate_problems": problems,
            "report_hash": rh, "report_hash_matches_run_commitment": bool(committed) and committed[0]["report_hash"] == rh}


def demo(run_id: str, out_dir: Path, artifacts_root: Path = REPO_ROOT / "artifacts") -> Dict[str, Any]:
    from verification.compiler import compile_contract
    from verification.recipe import load_recipe
    from .registry import LocalRegistry

    run_dir = artifacts_root / run_id
    report = json.loads((run_dir / "report" / "report.json").read_text(encoding="utf-8"))
    commitments = json.loads((run_dir / "report" / "commitments.json").read_text(encoding="utf-8"))
    cases = {"faulty": ("fixture:access-control:Wallet.setOwner", "verification/recipes/access-faulty.json"),
             "patched": ("fixture:access-control:WalletPatched.setOwner", "verification/recipes/access-patched.json")}
    if out_dir.exists():
        shutil.rmtree(out_dir)
    log: Dict[str, Any] = {"run_id": run_id, "disclaimer": "A registry record proves provenance only; an ADMIT "
                           "is a policy decision by the gate's attesters, never a safety guarantee.", "steps": []}

    def step(name: str, **kw: Any) -> None:
        log["steps"].append({"step": name, **kw})
        print(f"- {name}: " + json.dumps(kw, sort_keys=True))

    entries = {k: _entry(report, fid) for k, (fid, _) in cases.items()}
    for k, e in entries.items():
        chk = _check_evidence(run_dir, e, commitments)
        step(f"check evidence ({k})", finding=e["finding_id"], verdict=e["verdict"]["verdict"], **chk)
        if not (chk["manifest_matches_report"] and chk["evidence_validates"] and chk["report_hash_matches_run_commitment"]):
            raise GateError(f"evidence check failed for {e['finding_id']}")

    with LocalRegistry(state_dir=out_dir / "registry") as reg:
        chain = Chain(reg.anvil.url, local=True)
        keys = reg.keys
        rec: Dict[str, int] = {}
        for k, e in entries.items():
            rid, tx = reg.commit(target_id=e["target"]["target_id"],
                                 runtime_code_hash="sha256:" + e["target"]["scope"]["runtime_code_sha256"],
                                 manifest_hash=e["evidence"]["manifest_sha256"],
                                 report_hash="sha256:" + __import__("agent.report", fromlist=["entry_hash"]).entry_hash(e),
                                 verdict=e["verdict"]["verdict"])
            rec[k] = rid
            step(f"commit {k} result", record_id=rid, **tx, record=reg.get(rid))

        stack = deploy_stack(chain, keys, registry=reg.info["address"], escrow_wei=3 * 10 ** 18)
        gate, escrow = stack["AuditGate"]["address"], stack["GatedEscrow"]["address"]
        arts = build()
        admin = keys.signer("gate-admin")
        attester = keys.signer("gate-attester")
        chain.fund(attester.address)
        step("deploy", registry=reg.info["address"], gate=stack["AuditGate"], escrow=stack["GatedEscrow"])
        chain.tx(admin, gate, calldata(arts["AuditGate"], "setTrustedIssuer(address,bool)", reg.issuer, True))
        chain.tx(admin, gate, calldata(arts["AuditGate"], "setAttester(address,bool)", attester.address, True))
        step("configure gate", trusted_issuer=reg.issuer, attester=attester.address)

        # The demo targets: the same fixture sources and compiler the verifier used, deployed on this chain.
        targets: Dict[str, str] = {}
        deployer = keys.signer("demo-deployer")
        chain.fund(deployer.address)
        for k, (_, recipe_path) in cases.items():
            r = load_recipe(REPO_ROOT / recipe_path)
            art = compile_contract(REPO_ROOT / r["target"]["source"], r["target"]["contract"])
            receipt = chain.tx(deployer, None, art.bytecode)
            addr = receipt["contractAddress"].lower()
            targets[k] = addr
            code_sha = hashlib.sha256(chain.code(addr)).hexdigest()
            step(f"deploy demo target ({k})", address=addr, runtime_code_sha256=code_sha,
                 matches_record=code_sha == entries[k]["target"]["scope"]["runtime_code_sha256"])

        def decide(addr: str) -> Tuple[str, int]:
            w = chain.call(gate, calldata(arts["AuditGate"], "decide(address)", addr))
            return DECISIONS[int(w[0], 16)], int(w[1], 16)

        def release(addr: str, wei: int) -> Dict[str, Any]:
            data = calldata(arts["GatedEscrow"], "release(address,uint256)", addr, wei)
            try:
                chain.rpc("eth_call", [{"from": admin.address, "to": escrow, "data": data}, "latest"])
            except Exception as exc:  # noqa: BLE001 - the revert reason is the demo output
                return {"released": False, "reverted": str(exc)[:200]}
            r = chain.tx(admin, escrow, data)
            return {"released": True, "tx": r["transactionHash"], "gas_used": int(r["gasUsed"], 16),
                    "target_balance_wei": int(chain.rpc("eth_getBalance", [addr, "latest"]), 16)}

        step("before any attestation", faulty=decide(targets["faulty"]), patched=decide(targets["patched"]))

        att_ids: Dict[str, int] = {}
        for k in ("faulty", "patched"):
            e = entries[k]
            scope = {"policy": "x2-demo/v1", "target": targets[k], "chain_id": chain.chain_id,
                     "record_id": rec[k], "property_id": e["target"]["scope"]["property_id"]}
            r = chain.tx(attester, gate, calldata(arts["AuditGate"],
                                                  "attest(address,address,uint256,bytes32,bytes32,uint64,bool,uint256)",
                                                  targets[k], "0x" + "0" * 40, rec[k], e["evidence"]["manifest_sha256"],
                                                  "sha256:" + canonical_sha256(scope), 0, True, 0))
            att_ids[k] = int(chain.call(gate, calldata(arts["AuditGate"], "attestationCount()"))[0], 16)
            step(f"attest admit ({k})", attestation_id=att_ids[k], scope=scope, gas_used=int(r["gasUsed"], 16))

        for k in ("faulty", "patched"):
            d = decide(targets[k])
            step(f"decide ({k})", research_verdict=entries[k]["verdict"]["verdict"], decision=d[0], attestation=d[1],
                 release=release(targets[k], 10 ** 18))

        # Tampered evidence: a changed manifest byte no longer matches the committed hash.
        mpath = run_dir / entries["patched"]["evidence"]["manifest"]
        altered = mpath.read_bytes() + b" "
        rec_hash = reg.get(rec["patched"])["manifest_hash"]
        step("tampered evidence check", committed=rec_hash,
             recomputed_original="sha256:" + sha256_file(mpath),
             recomputed_altered="sha256:" + hashlib.sha256(altered).hexdigest(),
             altered_matches=("sha256:" + hashlib.sha256(altered).hexdigest()) == rec_hash)

        chain.tx(attester, gate, calldata(arts["AuditGate"], "revokeAttestation(uint256,bytes32)", att_ids["patched"],
                                          "sha256:" + canonical_sha256({"reason": "demo revocation"})))
        d = decide(targets["patched"])
        step("after attester revokes (patched)", decision=d[0], release=release(targets["patched"], 10 ** 18))

        log["deployment"] = stack
        log["records"] = rec
        log["targets"] = targets
    write_canonical(out_dir / "gate" / "demo.json", log)
    return log


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m contracts.gate", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("deploy")
    d.add_argument("--network", choices=["anvil", "sepolia"], required=True)
    d.add_argument("--rpc-url", help="anvil only; default: start a throwaway local Anvil")
    d.add_argument("--registry", help="reuse a deployed AuditRegistry instead of deploying one")
    d.add_argument("--broadcast", action="store_true", help="sepolia only: actually send transactions")
    d.add_argument("--out", type=Path)
    m = sub.add_parser("demo")
    m.add_argument("--run-id", required=True)
    m.add_argument("--out", type=Path)
    a = ap.parse_args(argv)

    if a.cmd == "demo":
        out = a.out or REPO_ROOT / "artifacts" / f"x2-demo-{a.run_id}"
        demo(a.run_id, out)
        print(f"demo record: {out / 'gate' / 'demo.json'}")
        return 0

    if a.network == "sepolia":
        url, key_name = os.environ.get("SEPOLIA_RPC_URL"), os.environ.get("AMASCA_SEPOLIA_SIGNER")
        if not url or not key_name:
            print("refused: set SEPOLIA_RPC_URL and AMASCA_SEPOLIA_SIGNER (a local keystore key name)", file=sys.stderr)
            return 2
        keys = Keystore(Path(os.environ["AMASCA_KEYSTORE_DIR"]) if os.environ.get("AMASCA_KEYSTORE_DIR") else None)
        if key_name not in keys.names():
            print(f"refused: no key named {key_name!r} in the keystore (create and fund it first)", file=sys.stderr)
            return 2
        chain = Chain(url, local=False)
        if chain.chain_id != SEPOLIA_CHAIN_ID:
            print(f"refused: chain id {chain.chain_id} is not Sepolia ({SEPOLIA_CHAIN_ID})", file=sys.stderr)
            return 2
        res = deploy_stack(chain, keys, registry=a.registry, send=a.broadcast, signer_name=key_name)
        res["network"] = "sepolia"
    else:
        keys = Keystore()
        if a.rpc_url:
            chain = Chain(a.rpc_url, local=True)
            if chain.chain_id == SEPOLIA_CHAIN_ID:
                print("refused: --network anvil pointed at Sepolia", file=sys.stderr)
                return 2
            res = deploy_stack(chain, keys, registry=a.registry)
        else:
            from verification.chain import Anvil
            from .registry import REGISTRY_NODE_METHODS
            with Anvil(extra_methods=REGISTRY_NODE_METHODS) as node:
                res = deploy_stack(Chain(node.url, local=True), keys, registry=a.registry)
        res["network"] = "anvil"
    out = a.out or REPO_ROOT / "artifacts" / "x2-deploy" / f"{res['network']}.json"
    write_canonical(out, res)
    print(json.dumps(res, indent=2))
    print(f"deployment record: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
