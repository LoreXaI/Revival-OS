#!/usr/bin/env python3
"""Integrate only runtime files from the existing ARM Buildroot package targets."""

import argparse
import os
import re
import shutil
import subprocess
from pathlib import Path


OBSERVER_FILES = (
    "usr/sbin/lighttpd",
    "usr/sbin/revival-observer",
    "usr/lib/lighttpd/mod_cgi.so",
    "usr/lib/lighttpd/mod_openssl.so",
    "usr/lib/lighttpd/mod_dirlisting.so",
    "usr/lib/libcrypto.so.3",
    "usr/lib/libssl.so.3",
    "usr/libexec/revival-observer/telemetry.cgi",
    "usr/share/revival-observer/lighttpd.conf",
)
RTORRENT_FILES = (
    "usr/bin/rtorrent",
    "usr/lib/libcurl.so.4",
    "usr/lib/libncurses.so.6",
    "usr/lib/libtorrent.so.21",
)


def run(*arguments):
    return subprocess.check_output(arguments, text=True)


def install_file(target, source, relative):
    original = source / relative
    destination = target / relative
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"Existing base file at {relative}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if original.is_symlink():
        link = Path(original.readlink())
        if len(link.parts) != 1 or link.is_absolute() or link.name in (".", ".."):
            raise ValueError(f"Unsupported package symlink {relative}")
        install_file(target, source, relative.with_name(link.name))
        destination.symlink_to(link)
        return None
    shutil.copy2(original, destination)
    return destination


def verify_elf(filename, root, patchelf, strip):
    if not filename.read_bytes().startswith(b"\x7fELF"):
        return
    header = run("readelf", "-h", filename)
    if not all(re.search(marker, header) for marker in ("ELF32", r"Machine:\s+ARM", "Version5 EABI")):
        raise ValueError(f"Unexpected ELF ABI for {filename.relative_to(root)}")
    if "hard-float ABI" in header:
        raise ValueError(f"Hard-float ELF at {filename.relative_to(root)}")
    subprocess.run([patchelf, "--remove-rpath", filename], check=True)
    subprocess.run([strip, "--strip-unneeded", filename], check=True)
    dynamic = run("readelf", "-d", filename)
    for library in re.findall(r"\(NEEDED\).*\[([^]]+)\]", dynamic):
        if not any((root / directory / library).is_file() for directory in ("lib", "usr/lib")):
            raise ValueError(f"{filename.relative_to(root)} requires missing {library}")
    program = run("readelf", "-l", filename)
    interpreter = re.search(r"Requesting program interpreter: /([^]]+)", program)
    if interpreter and not (root / interpreter[1]).is_file():
        raise ValueError(f"Missing ELF interpreter {interpreter[1]}")


def add_service_user(root, account, identifier, description, group_identifier=None):
    gid = identifier if group_identifier is None else group_identifier
    rows = {
        "passwd": f"{account}:x:{identifier}:{gid}:{description}:/:/bin/false",
        "shadow": f"{account}:*:0:0:99999:7:::",
    }
    if group_identifier is None:
        rows["group"] = f"{account}:x:{gid}:"
        if (root / "etc/gshadow").is_file():
            rows["gshadow"] = f"{account}:*::"
    elif not any(row.split(":")[2:3] == [gid]
                 for row in (root / "etc/group").read_text().splitlines()):
        raise ValueError(f"Missing group {gid} for service identity {account}")

    for name in ("passwd", "shadow", "group", "gshadow"):
        path = root / "etc" / name
        if name == "gshadow" and not path.exists():
            continue
        for row in path.read_text().splitlines():
            fields = row.split(":")
            if fields[0] == account or (name in rows and name in ("passwd", "group")
                                        and fields[2:3] == [identifier]):
                raise ValueError(f"Service identity {account} collides with base {name}")
    for name, row in rows.items():
        with (root / "etc" / name).open("a") as stream:
            stream.write(row + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("observer", type=Path)
    parser.add_argument("rtorrent", type=Path)
    parser.add_argument("patchelf", type=Path)
    parser.add_argument("strip", type=Path)
    parser.add_argument("--native-observer", action="store_true")
    args = parser.parse_args()
    # Package directories need traversal by their non-root service identities.
    os.umask(0o022)

    for library in ("libcrypto.so.3", "libssl.so.3"):
        relative = Path("usr/lib") / library
        if (args.observer / relative).read_bytes() != (args.rtorrent / relative).read_bytes():
            raise ValueError(f"Package targets have different builds of {library}")

    installed = []
    telemetry = Path("usr/libexec/revival-telemetry")
    base_adapter = args.root / telemetry
    if base_adapter.is_symlink() or not base_adapter.is_file():
        raise ValueError("The existing root does not contain the expected telemetry adapter")
    base_adapter.unlink()
    installed.append(install_file(args.root, args.observer, telemetry))
    for source, files in ((args.observer, OBSERVER_FILES), (args.rtorrent, RTORRENT_FILES)):
        for filename in files:
            relative = Path(filename)
            installed.append(install_file(args.root, source, relative) or (args.root / relative).resolve())
    for filename in installed:
        verify_elf(filename, args.root, args.patchelf, args.strip)
    if not (args.root / "usr/share/terminfo").is_dir():
        shutil.copytree(args.rtorrent / "usr/share/terminfo", args.root / "usr/share/terminfo")
    add_service_user(args.root, "revival-observer", "1001", "Revival LAN observer")
    if args.native_observer:
        add_service_user(args.root, "revival-web", "1002", "Revival password observer", "1001")
    else:
        renderer = Path(__file__).resolve().parents[1] / "package/revival-lan-observer/render-index.sh"
        public = args.root / "usr/share/revival-observer/public"
        subprocess.run(["sh", renderer, "0", "0", public], check=True)


if __name__ == "__main__":
    main()
