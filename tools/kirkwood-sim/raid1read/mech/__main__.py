# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
import json
from pathlib import Path

from .suite import suite


def main():
    parser = argparse.ArgumentParser(
        description="Replay the synthetic mirror grid, stdout by default"
    )
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    data = suite()
    # Canonical compact serialization.
    encoded = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
    if args.verify:
        if args.verify.read_bytes() != (encoded + "\n").encode():
            raise SystemExit("different evidence")
        print("PASS", len(data["rows"]), "cases")
    else:
        print(encoded)


if __name__ == "__main__":
    main()
