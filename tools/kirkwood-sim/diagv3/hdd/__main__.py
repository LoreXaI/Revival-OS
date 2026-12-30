# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
import json
from pathlib import Path

from . import suite


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    canonical = json.dumps(suite(), indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.verify:
        if args.verify.read_bytes() != canonical.encode():
            raise SystemExit("HDD replay mismatch")
        print("HDD replay OK")
    else:
        print(canonical, end="")


if __name__ == "__main__":
    main()
