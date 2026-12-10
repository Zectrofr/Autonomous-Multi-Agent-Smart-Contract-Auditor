"""Package one research report for offline use."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from eval.report import encode, render


def build(report, output):
    if report["version"] != 1 or len(report["findings"]) != report["scan"]["findings"]:
        raise ValueError("inconsistent report")
    template = (HERE / "research.html").read_text(encoding="utf-8")
    files = render(report)
    del files["report.json"]
    payload = encode(dict(data=report, downloads=files)).replace("<", "\\u003c")
    output.write_bytes(template.replace("__PAYLOAD__", payload).encode())


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.exit("Legacy dashboard disabled. Supply --report FILE.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=HERE / "index.html")
    args = parser.parse_args()
    build(json.loads(args.report.read_text(encoding="utf-8")), args.output)
