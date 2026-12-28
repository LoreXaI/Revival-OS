# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline TCP admission and end-of-stream checks."""

import argparse
import json
from pathlib import Path

from mem04.transfer import check, digest

from . import predict
from .archive import extract, read
from .report import DATA, HERE, E, report


def verify(root=None):
    m = read(DATA / "manifest.json")
    for base, key in (
        (E, "sources"),
        (HERE, "modules"),
        (HERE.parent, "dependencies"),
        (DATA, "attachments"),
    ):
        for name, h in m[key].items():
            check(digest(base / name) == h, name)
    inventory = "".join(f"{digest(p)}  {p.name}\n" for p in sorted(DATA.glob("*.json")))
    check(inventory == (DATA / "SHA256SUMS.txt").read_text(), "inventory")
    a = read(DATA / "archive.json")
    if root is not None:
        check(extract(root) == a, "private extracts")
    check(report(a) == read(DATA / "report.json"), "public report")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True)
    p = cmd.add_parser("predict")
    for k in ("mss", "window", "budget", "size"):
        p.add_argument(k, type=int)
    p.add_argument("--delay-us", default=0, type=int)
    cmd.add_parser("verify").add_argument("--archive", type=Path)
    args = vars(parser.parse_args())
    if args.pop("command") == "predict":
        try:
            print(json.dumps(predict(**args)))
        except ValueError as exc:
            parser.error(str(exc))
    else:
        verify(args["archive"])
        print("TCP replay PASS", "archive" if args["archive"] else "public")


if __name__ == "__main__":
    main()
