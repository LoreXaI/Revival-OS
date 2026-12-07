#!/usr/bin/env python3
"""Check glibc NSS and libxcrypt using the actual ARM userland and synthetic files."""
import argparse
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
import time

SOURCE = Path(__file__).with_name("probe.c").resolve()


def test(args, fixture):
    etc = fixture / "etc"
    etc.mkdir()
    for name in ("lib", "usr"):
        (fixture / name).symlink_to(args.target / name, target_is_directory=True)
    (etc / "nsswitch.conf").write_text("passwd: files\ngroup: files\nshadow: files\n")
    program = fixture / "probe-arm"
    subprocess.run([args.cc, "-std=c11", "-Os", "-Wall", "-Wextra", "-Werror",
                    SOURCE, "-lcrypt", "-o", program], check=True)
    password = secrets.token_hex(16) + "\n"

    def encoded(method):
        argv = [args.qemu, "-L", fixture, args.target / "bin/busybox",
                "mkpasswd", "-m", method, "-P", "0"]
        return subprocess.check_output(argv, input=password, text=True).strip()

    today = int(time.time()) // 86400
    sha512, sha256 = encoded("sha512"), encoded("sha256")
    users = {
        "web-primary": (2221, 889, sha512, today, 99999, None),
        "web-supplement": (2222, 890, sha256, today, 99999, None),
        "web-nonmember": (2223, 890, sha512, today, 99999, None),
        "web-locked": (2224, 889, "!" + sha512, today, 99999, None),
        "web-empty": (2225, 889, "", today, 99999, None),
        "web-expired": (2226, 889, sha512, today, 99999, today - 1),
        "web-password-expired": (2227, 889, sha512, today - 10, 1, None),
        "web-password-reset": (2228, 889, sha512, 0, 99999, None),
        "root": (0, 0, sha512, today, 99999, None),
    }
    (etc / "passwd").write_text("".join(f"{name}:x:{entry[0]}:{entry[1]}::/nonexistent:/bin/false\n"
                                        for name, entry in users.items()))
    group = etc / "group"
    group.write_text("revival-admin:x:889:web-supplement,root\nother:x:890:\nroot:x:0:\n")
    shadow = etc / "shadow"
    shadow.touch(mode=0o600)
    shadow.write_text("".join(
        f"{name}:{entry[2]}:{entry[3]}:0:{entry[4]}:7::{entry[5] or ''}:\n"
        for name, entry in users.items()))
    accepted = {"web-primary", "web-supplement"}

    def run(name, supplied, expected):
        argv = [args.qemu, "-L", fixture, "-E", "REVIVAL_AUTH_TEST_FIXTURE=1", program, name]
        outcome = subprocess.run(argv, input=supplied, capture_output=True, text=True)
        if outcome.returncode != expected:
            raise RuntimeError(f"{name}: expected {expected}, got {outcome.returncode}")

    for name in sorted(users.keys() | {"web-absent"}):
        run(name, password, 0 if name in accepted else 1)
        print(f"PASS {name} {'accepted' if name in accepted else 'refused'}")
    run("web-primary", "incorrect-fixture-password\n", 1)
    print("PASS incorrect synthetic password refused")
    group.write_text("revival-admin:x:889:root\nother:x:890:\nroot:x:0:\n")
    run("web-supplement", password, 1)
    print("PASS supplementary role removal refused on next check")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", type=lambda value: Path(value).absolute(), required=True)
    parser.add_argument("--target", type=lambda value: Path(value).resolve(), required=True)
    parser.add_argument("--qemu", type=lambda value: Path(value).resolve(), required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="revival-web-auth-fixture-") as path:
        test(args, Path(path))


if __name__ == "__main__":
    main()
