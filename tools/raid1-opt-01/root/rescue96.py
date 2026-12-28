#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the exact 96 RAM writer and its six libraries on temporary virtual USB."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

from diag_image import TARGET as DIAG_P1
from p1 import P1, ROOT, RAM, cpio, digest, read, require

TARGETS = {"C4": P1["C4"], "LDMIA": P1["LDMIA"], "DIAG-REF": DIAG_P1}
WRITER = "1d6514b53b8e23748d2cee9d1d7012b3ff384ce6717c321dfb8015f2a2a9e975"
TEST = "3477c020b3a375076084041d998a6aa62b3d3459d37197938dbb914093a450ed"
ZIMAGE = "4e87cb81859f48581c16f26da2f5654c82ee847c09e88e6bcf1d925ff9617f2d"
LIBS = ("ld-linux.so.3", "libc.so.6", "libcrypto.so.3", "libatomic.so.1",
        "libgcc_s.so.1", "libz.so.1", "usb-release-rescue.arm")


def run(args):
    lab = args.lab
    kit = lab / "rc25-raid-public-kit.3kYbdZ"
    kernel = lab / "update-tests/qemu/arch/arm/boot/zImage"
    read(kernel, ZIMAGE)
    read(args.reference, P1["REF"])
    target = args.images / (args.variant + ".ext4")
    read(target, TARGETS[args.variant])
    runtime = cpio(args.archive)
    fs = ROOT / "buildroot/full-system"
    test = read(fs / "test-usb-release-rescue-qemu.py", TEST).decode()
    # The 96 writer predates REVIVAL_IMAGES. Retain all independent host
    # readbacks. Exercise its real two-line receipt and a wrong Ed25519 key.
    old = '        assert "PASS p1 readback" in result and args.receipt in result, result'
    new = '''        assert "Verified USB layout sda (" in result, result
        assert "p1 134217728 bytes, kernel and release signature" in result, result
        assert "PASS p1 readback, p2 contents and both GPT windows" in result, result
        assert "REVIVAL_IMAGES" not in result, result'''
    check = '            shell(f"{tool} check /staged /trust.pub")'
    reject = '            assert "release signature verification failed" in shell(f"! {tool} check /staged /untrusted.pub")'
    require(test.count(old) == test.count(check) == 1, "runner changed")
    test = test.replace(old, new).replace(check, reject + "\n" + check)
    args.output.mkdir(mode=0o700)
    require(shutil.disk_usage(args.output).free >= 4 << 30, "temporary space")
    console = args.output / "console.log"
    runtime_hashes = {}
    with tempfile.TemporaryDirectory(dir=args.output, prefix="ram-") as work:
        tmp = Path(work)
        for lib in LIBS:
            data = runtime["usr/lib/revival/usb-update/" + lib]
            (tmp / lib).write_bytes(data)
            runtime_hashes[lib] = digest(data)
        require(runtime_hashes["usb-release-rescue.arm"] == WRITER, "writer")
        for path in ("swupdate", "usb-release-update.py", "test-release-qemu.py"):
            (tmp / path).symlink_to(fs / path)
        script = tmp / "test.py"
        script.write_text(test)
        argv = [sys.executable, "-B", script,
                "--qemu", lab / "legacy-compat/out/revival-smb-state-final.aoC5wNtE/qemu-system-arm",
                "--kernel", kernel,
                "--dtb", lab / "legacy-compat/out/phase5-services-qemu/versatile-pb.dtb",
                "--gen-init-cpio", kit / "lab-device/gen_init_cpio",
                "--busybox", kit / "current/rescue/busybox/busybox",
                "--installed-root", kit / "root-extracted",
                "--tool", tmp / "usb-release-rescue.arm", "--runtime", tmp,
                "--kernel-release", "6.12.119", "--usb-controller", "usb-ehci",
                "--incumbent-image", args.reference, "--candidate-image", target, "--log", console]
        env = dict(os.environ, TMPDIR=str(tmp), PYTHONOPTIMIZE="")
        result = sp.check_output(argv, env=env, text=True)
    require("PASS exact release images installed and rolled back" in result, "verdict")
    lines = read(console).decode(errors="replace").splitlines()
    require(lines.count("PASS p1 readback, p2 contents and both GPT windows") == 2, "readback")
    require(sum("USB partition is in use" in line for line in lines) == 2, "mount veto")
    require(lines.count("Revival USB: release signature verification failed") == 1, "signature veto")
    return dict(variant=args.variant, rootfs1=RAM, runtime=runtime_hashes, kernel=ZIMAGE,
                signed_for_device=False, variant_p1=TARGETS[args.variant], initial_final_p1=P1["REF"],
                original_test=TEST, guest_test=digest(test.encode()), console=digest(read(console)),
                rejected_ed25519=1, rejected_mounted_p2=2, verified_writes=2,
                verdict=result.strip())


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=TARGETS)
    for name in ("lab", "archive", "reference", "images", "output"):
        parser.add_argument(name, type=lambda s: Path(s).absolute())
    args = parser.parse_args()
    report = json.dumps(run(args), indent=2, sort_keys=True) + "\n"
    (args.output / "rescue96.json").write_text(report)
    print(report, end="")
