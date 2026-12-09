"""Run the shared offline checks and publish an immutable local inventory."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    subprocess.run([sys.executable, "-B", "docs/member2/run_checks.py"], cwd=ROOT, check=True)
    raw = subprocess.check_output([sys.executable, "-B", "data/corpus_inventory.py"], cwd=ROOT)
    report = json.loads(raw)
    if not report["source_files"]:
        raise ValueError("Corpus contains no Solidity sources")
    payload = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    directory = ROOT / "data" / "inventories"
    directory.mkdir(exist_ok=True)
    target = directory / (hashlib.sha256(payload).hexdigest() + ".json")
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as temp:
        temp.write(payload)
        temporary = Path(temp.name)
    try:
        try:
            if os.name == "nt":
                temporary.rename(target)
            else:
                os.link(temporary, target)
        except FileExistsError:
            if target.read_bytes() != payload:
                raise ValueError(f"Inventory checksum mismatch: {target}")
    finally:
        temporary.unlink(missing_ok=True)
    print(f"{report['source_files']} sources; annotations: {report['annotation_counts']}")
    print(target)


if __name__ == "__main__":
    main()
