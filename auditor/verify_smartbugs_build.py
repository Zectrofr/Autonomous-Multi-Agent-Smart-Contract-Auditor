"""Reconcile profile run 02 with retained inputs and verified compiler bytes."""
import argparse
import json
from collections import Counter
from pathlib import Path, PureWindowsPath
import subprocess
import zipfile

from auditor.smartbugs_build import (BASE, INDEX, INDEX_HASH, PILOT, build_binding,
                                     runtime_identity, save, sha, validate_pilot)

RUN = Path("artifacts/m2-compiler-profiles-02/build_preflight")


def read(path):
    return json.loads(path.read_bytes())


def require(value, reason):
    if not value:
        raise ValueError(reason)


def recorded_invocation_matches(recorded, expected, repo_name):
    """Match historical absolute tool paths after a repository relocation."""
    recorded_path = PureWindowsPath(str(recorded))
    expected_path = PureWindowsPath(str(expected))
    if recorded_path == expected_path:
        return True
    if expected_path.is_absolute() or not expected_path.parts:
        return False
    recorded_parts = tuple(part.casefold() for part in recorded_path.parts)
    expected_parts = tuple(part.casefold() for part in expected_path.parts)
    marker = repo_name.casefold()
    return any(recorded_parts[i] == marker and recorded_parts[i + 1:] == expected_parts
               for i in range(len(recorded_parts)))


def verify(*, probe_runtime=True):
    manifest = validate_pilot(PILOT)
    selected = read(PILOT/"selected-build-units.json")
    report = read(RUN/"report.json")
    profiles = read(RUN/"profiles.json")
    require(sha(INDEX.read_bytes()) == INDEX_HASH, "release index hash")
    nodes = {n["version"]: n for n in read(INDEX)["builds"]}
    for v, p in profiles.items():
        node = nodes[v]
        exe = Path(p["path"])
        archive = exe.parent.parent / node["path"]
        require(p["url"] == BASE+node["path"] and sha(archive.read_bytes()) ==
                node["sha256"].removeprefix("0x") == p["local_sha256"] == p["published_sha256"], "archive identity")
        with zipfile.ZipFile(archive) as z:
            member, = [m for m in z.namelist() if Path(m).name.lower()=="solc.exe"]
            raw = z.read(member)
            for m in z.namelist():
                if m.lower().endswith(".dll"):
                    require(z.read(m) == (exe.parent/Path(m).name).read_bytes(), "DLL differs")
        require(sha(raw) == p["binary_sha256"] == sha(exe.read_bytes()), "executable hash")
        actual = (subprocess.check_output([exe, "--version"], timeout=10).decode().strip()
                  if probe_runtime else p["version_output"])
        runtime = runtime_identity(node, actual, raw, exe.read_bytes())
        require(actual == p["version_output"] and node["longVersion"] == p["index_long_version"], "profile identity")
        p.update(runtime_version=runtime, archive_member=member)

    def check(a, v, dest, raw):
        p = profiles[v]
        require(Path(a["evidence"]) == dest
                and recorded_invocation_matches(a["command"][0], p["path"],
                                               Path(__file__).resolve().parents[1].name)
                and a["command"][1:] == [*p["args"], "source.sol"], "attempt linkage")
        require((dest/"source.sol").read_bytes() == raw, "source bytes")
        if a["status"] == "compiled":
            out = read(dest/"stdout.json")
            require(a["exit_code"] == 0 and out["version"] == p["runtime_version"] and out["contracts"] and
                    all(isinstance(json.loads(c["abi"]), list) and all(isinstance(c[k], str)
                        for k in ("bin","bin-runtime","srcmap","srcmap-runtime")) for c in out["contracts"].values()),
                    "compiler output")
        else:
            require(a["status"] == "compilation_failure" and a["exit_code"] != 0 and
                    b"Error:" in (dest/"stderr.txt").read_bytes(), "failure diagnostics")
        return dict(**build_binding(p, raw), profile=v, status=a["status"], evidence=str(dest),
                    hashes={f:sha((dest/f).read_bytes()) for f in ("source.sol","stdout.json","stderr.txt")})

    ids = manifest["selection"]["selected_build_unit_ids"]
    rows = report["records"]
    require([r["unit_id"] for r in rows] == ids == [r["unit_id"] for r in selected]
            and len(set(ids)) == 75, "selection membership")
    records = []
    for i,(s,r) in enumerate(zip(selected,rows),1):
        path = s["entrypoint"]
        raw = (PILOT/"selected-corpus"/path).read_bytes()
        require(r["path"] == path and sha(raw) == s["entry_sha256"] == r["sha256"], "pilot source")
        attempts = [check(a,a["version"],RUN/"attempts"/str(i)/a["version"],raw) for a in r["attempts"]]
        require([a["profile"] for a in attempts] == r["versions"][:len(attempts)] and
                attempts[-1]["status"] == r["status"] == "compiled", "terminal outcome")
        records.append(dict(unit_id=r["unit_id"], path=path, attempts=attempts))
    checked = [a for r in records for a in r["attempts"]]
    require({Path(a["evidence"]) for a in checked} == {f.parent for f in (RUN/"attempts").rglob("stdout.json")}
            and Counter(a["status"] for a in checked)=={"compiled":75,"compilation_failure":7}, "attempt counts")
    smoke = []
    for v in profiles:
        a = read(RUN/f"smoke-{v}.json")
        s, = [s for s in selected if s["entrypoint"]==a["path"]]
        smoke.append(dict(unit_id=s["unit_id"], **check(a,v,RUN/"smoke"/v,(PILOT/"selected-corpus"/a["path"]).read_bytes())))
    return dict(run=str(RUN), profiles=profiles, records=records, smoke=smoke,
                affected=[r["path"] for r in records if r["attempts"][-1]["profile"]=="0.4.24"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    path = parser.parse_args().destination
    result = verify()
    path.mkdir(parents=True, exist_ok=False)
    save(path/"identity-validation.json", result)
    print(len(result["records"]), "sources;", len(result["affected"]), "using 0.4.24")
