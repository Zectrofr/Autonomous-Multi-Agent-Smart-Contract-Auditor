"""CLI: python -m verification.run --recipe <path> --proposal <path> --run-id <id>

Runs one attempt (route A Forge simulation + two fresh route B Anvil
replays), writes artifacts/<run_id>/verification/<attempt_id>/ and prints the
AttemptResult as canonical JSON. The exit code is 0 whenever an AttemptResult
was produced, whatever the verdict (an exit code is not a verdict), and 2 on
bad arguments.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from evidence.canonical import canonical_bytes

from .attempt import run_attempt


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m verification.run", description=__doc__.splitlines()[0])
    parser.add_argument("--recipe", required=True, type=Path)
    parser.add_argument("--proposal", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--artifacts-root", type=Path, default=None,
                        help="default: <repo>/artifacts")
    parser.add_argument("--no-route-a", action="store_true", help="skip the Forge simulation")
    args = parser.parse_args(argv)
    try:
        result = run_attempt(args.recipe, args.proposal, args.run_id,
                             artifacts_root=args.artifacts_root, route_a=not args.no_route_a)
    except (ValueError, FileExistsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(canonical_bytes(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
