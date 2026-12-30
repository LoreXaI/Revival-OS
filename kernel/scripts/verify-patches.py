#!/usr/bin/env python3
"""Verify the Revival TS-419P+ kernel series from the repository root."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


KERNEL = Path(__file__).resolve().parents[1]
REPO = KERNEL.parent
SERIES = KERNEL / "patches/6.12"
BOARD = REPO / "buildroot/board/ts419/patches/linux"
CLASSES = {"UPSTREAM", "BACKPORT", "BUGFIX", "OPTIMIZATION", "EXPERIMENTAL"}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_catalog():
    ordered = (SERIES / "series").read_text().splitlines()
    buildroot_order = [str(path.relative_to(REPO)) for path in sorted(BOARD.glob("*.patch"))]
    require(ordered == buildroot_order, "The series differs from Buildroot's patch order.")
    data = json.loads((SERIES / "catalog.json").read_text())
    require(data["schema"] == 1, "Unsupported patch catalog.")
    entries = data["patches"]
    require(len({item["file"] for item in entries}) == len(entries), "Duplicate patch file.")
    positions = {item["id"]: index for index, item in enumerate(entries)}
    require(len(positions) == len(entries), "Duplicate patch identifier.")
    tracked_active = [item["file"] for item in entries if item["status"] != "lab-only"]
    require(ordered == tracked_active, "The active entries must follow the kernel series.")
    for item in entries:
        path = REPO / item["file"]
        require(item["class"] in CLASSES, f"Unknown class for {item['id']}.")
        require(path.is_file() and sha256(path) == item["sha256"], f"Patch digest differs for {path.name}.")
        for dependency in item["requires"]:
            require(
                dependency in positions and positions[dependency] < positions[item["id"]],
                f"Missing or out-of-order dependency {dependency} for {item['id']}.",
            )
        for field in ("reproducer", "evidence"):
            require(
                item[field] and all((REPO / target.split("#", 1)[0]).is_file() for target in item[field]),
                f"Missing {field} for {item['id']}.",
            )
    return ordered, entries


def verify_archive(archive, manifest, patches, sata_01b=False):
    require(sha256(archive) == manifest["sha256"], "The Linux source archive digest differs.")
    with tempfile.TemporaryDirectory(prefix="revival-kernel-") as staging:
        subprocess.run(["tar", "-xJf", archive, "--strip-components=1", "-C", staging], check=True)
        for path in patches:
            with (REPO / path).open("rb") as diff:
                subprocess.run(
                    ["patch", "--batch", "--forward", "--fuzz=0", "-p1"],
                    cwd=staging, stdin=diff, check=True,
                )
        if sata_01b:
            # H3 uses a private copy of the board DTS. Never stack it on firstboot.
            test = KERNEL / "candidate-191/sata/test_dt.py"
            subprocess.run([sys.executable, "-B", test, staging], check=True)
    print(f"PASS {manifest['version']} source and {len(patches)} patches")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="verify and test against the pinned source archive")
    parser.add_argument(
        "--firstboot", action="store_true", help="also check the extra TS-419P+ first-boot DTB patch"
    )
    parser.add_argument(
        "--sata-01b", action="store_true", help="also verify the separate H3-01B board profile"
    )
    args = parser.parse_args()
    require(not args.sata_01b or args.archive, "--sata-01b requires --archive.")
    require(not args.firstboot or args.archive, "--firstboot requires --archive.")
    manifest = json.loads((KERNEL / "upstream/manifest.json").read_text())
    require(manifest["schema"] == 1, "Unsupported source manifest.")
    expected = ["sha256", manifest["sha256"], manifest["archive"]]
    hashes = (REPO / manifest["buildroot_hashes"]).read_text().splitlines()
    require(any(line.split() == expected for line in hashes), "The source digest differs from Buildroot.")
    patches, entries = read_catalog()
    require(all(item["base"] == manifest["version"] for item in entries), "Mismatched kernel base.")
    print(f"PASS {len(patches)} active patches and {len(entries) - len(patches)} lab entries", flush=True)
    if args.archive:
        if args.firstboot:
            patches.extend(item["file"] for item in entries if item["subsystem"] == "firstboot")
        verify_archive(args.archive.resolve(), manifest, patches, args.sata_01b)


if __name__ == "__main__":
    main()
