"""Build the validated, import-free SmartBugs pilot with native release profiles."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import subprocess
import urllib.request
import zipfile

from auditor.build_preflight import declarations, parse_constraints, compatible
from data.smartbugs_pilot import validate_pilot

TOOLS = Path("artifacts/toolchains")
INDEX = TOOLS / "solc-0.5.17-windows-amd64-verified/list.json"
INDEX_HASH = "869b32f275c349294ebc0b4cdd1acfb269185ed4d4996c1a0989228a42894ceb"
BASE = "https://binaries.soliditylang.org/windows-amd64/"
PILOT = Path("artifacts/m2-smartbugs-recovery-20261209/data")
OUTPUT = "abi,bin,bin-runtime,srcmap,srcmap-runtime"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True), encoding="utf-8")


def runtime_identity(node, actual, member_bytes, installed_bytes):
    if installed_bytes != member_bytes:
        raise ValueError("Executable differs from verified archive member")
    binary = sha(installed_bytes)
    expected = node["longVersion"]
    # Explicit full prerelease identities in the pinned Windows distribution.
    expected = {
        "0.4.2+commit.af6afb04": "0.4.2-develop.2016.9.17+commit.af6afb04",
        "0.4.15+commit.8b45bddb": "0.4.15-nightly.2017.8.10+commit.8b45bddb",
        "0.4.11+commit.68ef5810": "0.4.11+commit.68ef5810.mod",
    }.get(expected, expected)
    if (expected == "0.4.24+commit.e67f0147" and
            binary == "ed3adcf61d21a6513b76244dfd3d921515ff974c8c5d5065288a9629b26b4dcc" and
            node["sha256"].removeprefix("0x") == "0a9f3620a7c9ab63e92cbeb2a6c5ad1e02c023286576b4e61a9baadfa2fec42e"):
        expected = "0.4.24+commit.6ae8fb59"
    versions = [line.removeprefix("Version: ") for line in actual.splitlines() if line.startswith("Version:")]
    if versions != [expected + ".Windows.msvc"]:
        raise ValueError("Unexpected compiler identity: " + actual)
    return versions[0]


def build_binding(profile, raw):
    args = profile["args"]
    explicit = "--evm-version" in args
    inputs = dict(source_sha256=sha(raw), input_name="source.sol", compiler_sha256=profile["binary_sha256"],
                  runtime_version=profile["runtime_version"], argv=args, optimizer="disabled",
                  evm_selection="explicit" if explicit else "compiler-default",
                  effective_evm=args[args.index("--evm-version")+1] if explicit else None)
    return dict(inputs=inputs, build_id="sha256:smartbugs-build:v1:" +
                sha(json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()))


def choices(pragmas, hint, available):
    constraints = parse_constraints(pragmas)
    # Keep one latest compatible release as fallback to the dataset hint.
    ordered = sorted((v for v in available if compatible(v, constraints)),
                     key=lambda v: tuple(map(int, v.split("."))), reverse=True)
    return list(dict.fromkeys(([hint] if hint in ordered else []) + ordered[:1]))


def provision(node):
    version = node["version"]
    filename = node["path"]
    published = node["sha256"].removeprefix("0x")
    folder = TOOLS / ("solc-" + version + "-windows-amd64-verified")
    folder.mkdir(exist_ok=True)
    archive = folder / filename
    url = BASE + filename
    profile = dict(version=version, url=url, published_sha256=published)
    try:
        if not archive.exists():
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=45) as response:
                raw = response.read(64*1024*1024+1)
            if sha(raw) != published:
                raise ValueError("Downloaded archive checksum mismatch")
            archive.write_bytes(raw)
        if sha(archive.read_bytes()) != published:
            raise ValueError("Cached archive checksum mismatch")
        profile["local_sha256"] = published
        with zipfile.ZipFile(archive) as z:
            names = [m for m in z.namelist() if Path(m).name.lower() == "solc.exe"]
            if len(names) != 1:
                raise ValueError("Expected one solc executable")
            member_bytes = z.read(names[0])
            for member in z.namelist():
                name = Path(member).name
                if name.lower() == "solc.exe" or name.lower().endswith(".dll"):
                    dest = folder / "bin" / name
                    dest.parent.mkdir(exist_ok=True)
                    raw = z.read(member)
                    if dest.exists() and dest.read_bytes() != raw:
                        raise ValueError("Installed release file differs: " + name)
                    if not dest.exists():
                        dest.write_bytes(raw)
        exe = folder / "bin/solc.exe"
        actual = subprocess.check_output([exe, "--version"], timeout=10).decode()
        # The index authenticates archive bytes. Record the compiler's own
        # build identity separately: some early release zips differ in suffix.
        runtime = runtime_identity(node, actual, member_bytes, exe.read_bytes())
        profile.update(index_long_version=node["longVersion"], runtime_version=runtime, archive_member=names[0],
                       index_commit_matches=node["longVersion"].split("+")[-1] in runtime)
        helptext = subprocess.run([exe, "--help"], capture_output=True, timeout=10)
        helpbytes = helptext.stdout + helptext.stderr
        (folder / "profile-help.txt").write_bytes(helpbytes)
        profile.update(path=exe.as_posix(), binary_sha256=sha(exe.read_bytes()), version_output=actual.strip())
        profile["args"] = settings(helpbytes.decode(errors="replace"))
        profile["status"] = "available"
    except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        profile.update(status="unavailable_compiler", reason=str(exc))
    return profile


def settings(helptext):
    if "--combined-json" not in helptext or any(key not in helptext for key in OUTPUT.split(",")):
        raise ValueError("unsupported_settings: missing combined JSON artifact options")
    args = ["--combined-json", OUTPUT]
    if "--evm-version" in helptext and "byzantium" in helptext.lower():
        args += ["--evm-version", "byzantium"]
    return args


def attempt(profile, raw, dest):
    if profile["status"] != "available":
        return dict(status="unsupported_settings" if "unsupported_settings" in profile["reason"] else "unavailable_compiler",
                    reason=profile["reason"])
    dest.mkdir(parents=True)
    (dest / "source.sol").write_bytes(raw)
    exe = Path(profile["path"]).resolve()
    if sha(exe.read_bytes()) != profile["binary_sha256"]:
        raise ValueError("Compiler changed")
    command = [str(exe), *profile["args"], "source.sol"]
    result = dict(command=command, evidence=dest.as_posix(), timeout_seconds=30, **build_binding(profile, raw))
    with (dest/"stdout.json").open("wb") as out, (dest/"stderr.txt").open("wb") as err:
        try:
            proc = subprocess.run(command, cwd=dest, stdout=out, stderr=err, timeout=30)
            result["exit_code"] = proc.returncode
        except subprocess.TimeoutExpired:
            return dict(result, status="timeout")
    try:
        contracts = json.loads((dest/"stdout.json").read_bytes())["contracts"]
        valid = bool(contracts) and all(isinstance(json.loads(c["abi"]), list) and
                    all(isinstance(c[k], str) for k in OUTPUT.split(",")[1:]) for c in contracts.values())
    except (ValueError, KeyError, TypeError):
        valid = False
    return dict(result, status="compiled" if valid and proc.returncode == 0 else "compilation_failure")


def reconcile(rows, expected):
    ids = [r["unit_id"] for r in rows]
    if len(set(ids)) != len(ids) or set(ids) != set(expected):
        raise ValueError("Build units did not reconcile")
    return dict(Counter(r["status"] for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", args.run_id):
        parser.error("Invalid run ID")
    manifest = validate_pilot(PILOT)
    index = INDEX.read_bytes()
    if sha(index) != INDEX_HASH:
        raise ValueError("Release metadata fingerprint changed")
    releases = {n["version"]: n for n in json.loads(index)["builds"]}
    selected = json.loads((PILOT/"selected-build-units.json").read_bytes())
    inventory = json.loads((PILOT/"sources.json").read_bytes())
    base = Path("artifacts") / args.run_id / "build_preflight"
    base.parent.mkdir(exist_ok=False)
    base.mkdir()
    plan, snapshots = [], {}
    for r in selected:
        path = r["entrypoint"]
        raw = (PILOT/"selected-corpus"/path).read_bytes()
        if sha(raw) != r["entry_sha256"]:
            raise ValueError("Source hash mismatch")
        snapshots[path] = raw
        pragmas, imports = declarations(raw)
        if imports:
            raise ValueError("This pilot requires standalone sources")
        hint = r["versions_csv"]["compiled version"]
        row = dict(unit_id=r["unit_id"], path=path, sha256=sha(raw), pragmas=pragmas, metadata=r["versions_csv"])
        try:
            row["versions"] = choices(pragmas, hint, releases)
            row["hint_satisfies_source"] = compatible(hint, parse_constraints(pragmas))
        except ValueError as exc:
            row.update(versions=[], reason=str(exc), status="unsupported_constraints")
        plan.append(row)
    differences = [dict(path=r["entrypoint"], source=r["compiler_constraints_raw"], metadata=r["versions_csv"])
                   for r in inventory if not r["pragma_metadata_agreement"]]
    save(base/"plan.json", dict(metadata_url=BASE+"list.json", metadata_sha256=INDEX_HASH,
                                inventory_disagreements=differences, records=plan))
    versions = sorted({v for r in plan for v in r["versions"]})
    with ThreadPoolExecutor(max_workers=4) as pool:
        profiles = dict(zip(versions, pool.map(provision, [releases[v] for v in versions])))
    save(base/"profiles.json", profiles)
    for v in versions:
        r = next((r for r in plan if r["versions"][:1] == [v]),
                 next(r for r in plan if v in r["versions"]))
        result = attempt(profiles[v], snapshots[r["path"]], base/"smoke"/v)
        save(base/("smoke-"+v+".json"), dict(result, path=r["path"]))
    for i,r in enumerate(plan):
        r["attempts"] = []
        r.setdefault("status", "unavailable_compiler")
        for v in r["versions"]:
            result = attempt(profiles[v], snapshots[r["path"]], base/"attempts"/str(i+1)/v)
            r["attempts"].append(dict(result, version=v))
            r["status"] = result["status"]
            if r["status"] == "compiled":
                break
    counts = reconcile(plan, manifest["selection"]["selected_build_unit_ids"])
    save(base/"report.json", dict(counts=counts, profiles="profiles.json", records=plan))
    print(counts)


if __name__ == "__main__":
    main()
