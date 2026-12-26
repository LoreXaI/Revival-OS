#!/usr/bin/env python3
"""Install the verified Avahi and WSD runtime into a staged ARM root."""

import argparse
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
helpers = runpy.run_path(str(HERE.parent / "install-release-packages.py"))
install_file = helpers["install_file"]
verify_elf = helpers["verify_elf"]
add_service_user = helpers["add_service_user"]
LISTENER = Path("usr/libexec/revival/discovery-smb-listening")


def build_listener(cc, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([cc, "-std=c11", "-Os", "-Wall", "-Wextra", "-Werror", "-s",
                    HERE / "discovery-smb-listening.c", "-o", destination], check=True)
    destination.chmod(0o755)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "avahi", "wsdd", "patchelf", "strip", "cc"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if root == Path("/") or not (root / "etc/passwd").is_file():
        raise ValueError("Expected a staged root filesystem")
    os.umask(0o022)
    files = ("usr/sbin/avahi-daemon", "usr/lib/libavahi-common.so.3", "usr/lib/libavahi-core.so.7",
             "usr/lib/libdaemon.so.0", "usr/lib/libexpat.so.1")
    installed = []
    for name in files:
        relative = Path(name)
        if (root / relative).is_file():
            if (root / relative).read_bytes() != (args.avahi / relative).read_bytes():
                raise ValueError(f"Existing runtime differs at {relative}")
            continue
        installed.append(install_file(root, args.avahi, relative) or (root / relative).resolve(strict=True))
    wsdd = root / "usr/sbin/wsdd2"
    if wsdd.exists() or wsdd.is_symlink():
        raise ValueError("Existing WSD daemon")
    shutil.copyfile(args.wsdd, wsdd)
    wsdd.chmod(0o755)
    with tempfile.TemporaryDirectory() as directory:
        stage = Path(directory)
        build_listener(args.cc, stage / LISTENER)
        install_file(root, stage, LISTENER)
    for binary in (*installed, wsdd, root / LISTENER):
        verify_elf(binary, root, args.patchelf, args.strip)

    add_service_user(root, "avahi", "1003", "Revival local discovery")
    for source, target in (("revival-discovery", "usr/sbin/revival-discovery"),
                           ("S57revival-discovery", "etc/init.d/S57revival-discovery")):
        destination = root / target
        shutil.copyfile(HERE / source, destination)
        destination.chmod(0o755)


if __name__ == "__main__":
    main()
