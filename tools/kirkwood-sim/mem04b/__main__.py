# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable MEM-04B verification. No guests, listeners or network access."""

import argparse
import json
from pathlib import Path

from mem04.transfer import check, digest

from . import ack, paired, smb, web
from .gate import HERE

DATA = HERE.parents[2] / "wiki/docs/testing/evidence/mem04b/v1"


def read(name):
    return json.loads((DATA / (name + ".json")).read_bytes())


def canonical(d):
    return json.loads(json.dumps(d, allow_nan=False))


def inventory():
    manifest = read("manifest")
    files = manifest["attachments"] | {"manifest.json": digest(DATA / "manifest.json")}
    check(set(files) == {p.name for p in DATA.glob("*.json")}, "inventory")
    for root, mapping in (
        (DATA, files),
        (HERE, manifest["modules"]),
        (HERE.parent, manifest["dependencies"]),
    ):
        for path, h in mapping.items():
            check(digest(root / path) == h, path)
    expected = "".join(f"{h}  {p}\n" for p, h in sorted(files.items()))
    check((DATA / "SHA256SUMS.txt").read_text() == expected, "digests")


def report():
    return canonical(
        {
            "paired": paired.report(read("paired")),
            "ack": ack.report(read("ack")),
            "web": web.report(read("web")),
            "smb": smb.report(read("smb")),
            "smb2": smb.report(read("smb2")),
        }
    )


def compare_archive(root):
    for path, h in read("manifest")["sources"].items():
        check(digest(root / path) == h, path)
    for name, run, path in (
        ("paired", paired, root),
        ("ack", ack, root / "ack/guest"),
        ("smb", smb, root / "smb"),
        ("smb2", smb, root / "smb2"),
        ("web", web, root),
    ):
        check(canonical(run.extract(path)) == read(name), name + " archive")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--archive", type=Path, help="private MEM-04B root")
    args = parser.parse_args()
    if args.verify or args.archive:
        inventory()
        check(read("report") == report(), "reduction")
        if args.archive:
            compare_archive(args.archive)
        print("MEM-04B PASS", "archive" if args.archive else "public")
    else:
        print(json.dumps(report(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
