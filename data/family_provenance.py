"""Fetch only bounded official provenance files at explicit immutable revisions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import urllib.request

from auditor.finding_records import canonical, digest

REPOSITORIES = {"benchmark": ("SolidiFI-benchmark", "72ab2fc54b3f69f86692bbbd327b42659fb73612"),
                "tool": ("SolidiFI", "ebb02e3c511a3c93975822101cbbbdaa12a33da0")}


def fetch(root, run_id):
    root = Path(root).resolve()
    destination = root / "artifacts" / run_id / "data"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id) or not destination.resolve().is_relative_to(root):
        raise ValueError("Invalid run ID or repository path")
    if destination.parent.exists(): raise ValueError("Fresh run required")
    destination.mkdir(parents=True,exist_ok=False)
    jobs = []
    for key,(repo,revision) in REPOSITORIES.items():
        names = ["README.md","LICENSE"]
        names += ([f"buggy_contracts/Re-entrancy/{prefix}_{n}.{ext}" for n in range(1,26)
                   for prefix,ext in (("buggy","sol"),("BugLog","csv"))] if key == "benchmark"
                  else [f"contracts/{n}.sol" for n in range(1,51)] + ["inject_file.py","solidifi.py"]
                       + [f"bugs/Re-entrancy/tf/{n}.txt" for n in range(1,43)])
        for i,name in enumerate(names):
            jobs.append((f"{key}/{i:03d}",f"https://raw.githubusercontent.com/DependableSystemsLab/{repo}/{revision}/{name}",name,key,revision))

    def download(job):
        local,url,name,key,revision = job
        request = urllib.request.Request(url,headers={"User-Agent":"AMASCA-lineage"})
        with urllib.request.urlopen(request,timeout=30) as response:
            raw = response.read(2_000_001)
        if len(raw)>2_000_000: raise ValueError("Provenance response exceeds 2 MB limit")
        path=destination/local;path.parent.mkdir(exist_ok=True);path.write_bytes(raw)
        return {"file":local,"url":url,"upstream_path":name,"repository":key,"revision":revision,"sha256":digest(raw)}
    with ThreadPoolExecutor(max_workers=6) as executor:
        files=list(executor.map(download,jobs))
    (destination/"provenance.json").write_bytes(canonical({"version":1,"repositories":REPOSITORIES,"files":files}))
    return destination,len(files)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True)
    args=parser.parse_args()
    try:
        path,count=fetch(Path(__file__).resolve().parents[1],args.run_id)
        print(json.dumps({"artifact_path":str(path),"files":count}))
    except (ValueError,OSError) as exc: parser.exit(1,f"error: provenance retrieval failed: {exc}\n")


if __name__ == "__main__": main()
