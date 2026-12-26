#!/usr/bin/env python3
"""Exercise S53 installation and environment scoping with Buildroot's stock rcS."""

import argparse
import os
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
S53 = "S53revival-rtorrent"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rcs", type=Path, help="Buildroot package/initscripts/init.d/rcS")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        directory = root / "etc/init.d"
        directory.mkdir(parents=True)
        sbin = root / "usr/sbin"
        sbin.mkdir(parents=True)
        for name in ("revival-rtorrent", "revival-raid-read-write"):
            (sbin / name).touch(mode=0o755)
        init = directory / "rcS"
        stock = args.rcs.read_bytes()
        init.write_bytes(stock + b"\n")
        init.chmod(0o755)
        command = ["sh", HERE / "install-rtorrent-service.sh", root]
        assert subprocess.run(command, capture_output=True).returncode
        assert init.read_bytes() == stock + b"\n" and not (directory / S53).is_symlink()
        init.write_bytes(stock)
        subprocess.run(command, check=True)
        patched = init.read_bytes()
        assert os.access(init, os.X_OK)
        assert os.readlink(directory / S53) == "/usr/sbin/revival-rtorrent"
        subprocess.run(command, check=True)
        assert init.read_bytes() == patched

        # Redirect only the init directory. Record the environment seen by each
        # direct or sourced service, including an unrelated S53 neighbour.
        (directory / S53).unlink()
        names = ["S52before", S53, "S53sibling", "S54after.sh"]
        for name in names:
            path = directory / name
            path.write_text(f'#!/bin/sh\necho {name} "$1" "${{REVIVAL_RT_INIT:-unset}}"\n')
            path.chmod(0o755)
        result = subprocess.run(["busybox", "sh"], cwd=root, env={"PATH": os.defpath, "LC_ALL": "C"},
                                input=patched.replace(b"/etc/init.d/", b"./etc/init.d/"),
                                capture_output=True, check=True)
        assert result.stdout.decode().splitlines() == [
            f"{name} start {'1' if name == S53 else 'unset'}" for name in names
        ], result
        print("PASS rcS rejects drift, installs once, scopes boot recovery to S53 rTorrent")


if __name__ == "__main__":
    main()
