# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
import json
from pathlib import Path

from .suite import suite


def main():
    parser = argparse.ArgumentParser(description="Cold streams, budget and feedback")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    data = suite()
    content = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
    if args.verify:
        if args.verify.read_bytes() != (content + "\n").encode():
            raise SystemExit("different evidence")
        print("PASS", len(data["rows"]), "cases")
    else:
        print(content)


if __name__ == "__main__":
    main()
