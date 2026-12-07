#!/usr/bin/env python3
"""Boot the exact thermal RootFS1 on a lab board without Kirkwood UART1."""

import argparse
import os
from pathlib import Path
import socket
import subprocess
import tempfile

import pexpect


def boot(args, dtb):
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
    params = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-monitor", "none",
        "-audio", "none", "-no-reboot", "-kernel", str(args.kernel), "-dtb", str(dtb),
        "-device", f"loader,file={args.rootfs},addr=0x04000000,force-raw=on",
        "-append", "console=ttyAMA0,115200 rdinit=/init initrd=0x4000000,0x900000 panic=0",
        "-netdev", f"user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{port}-:2222",
        "-device", "rtl8139,netdev=lab,romfile=",
    ]
    markers = ("REVIVAL_DIRECT_ROOTFS1_READY", "REVIVAL_DIRECT_ROOTFS1_UART1 pending unavailable-or-mismapped",
               "REVIVAL_USB_ROOT_WAITING", "Not backgrounding")
    with args.log.open("w") as log:
        guest = pexpect.spawn(str(args.qemu), params, encoding="utf-8", timeout=35)
        guest.logfile_read = log
        try:
            for marker in markers:
                if guest.expect_exact([marker, "Kernel panic", "REVIVAL_DIRECT_ROOTFS1_STOP",
                                       "REVIVAL_USB_ROOT_AUTO_ATTEMPT"]) != 0:
                    raise ValueError(f"guest stopped before {marker}")
            known = args.known_hosts.read_text().split()[-2:]
            response = subprocess.run(
                ["ssh-keyscan", "-T", "5", "-p", str(port), "-t", "ed25519", "127.0.0.1"],
                check=True, capture_output=True, timeout=7, text=True,
            )
            if response.stdout.split()[-2:] != known:
                raise ValueError("rescue SSH host key did not match the pinned key")
            print("PASS exact RootFS1 in QEMU: absent UART1 is reported, USB stays manual, pinned SSH listener starts")
        finally:
            guest.close(force=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "kernel", "dtb", "dtc", "rootfs", "known-hosts", "log"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    chosen = "\tchosen {"
    if tree.count(chosen) != 1 or "rng-seed" in tree:
        raise ValueError("unexpected lab DTB config")
    fixture = tree.replace(chosen, f"{chosen}\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    with tempfile.TemporaryDirectory(prefix="qemu-dtb-", dir=args.log.parent) as directory:
        dtb = Path(directory) / "fixture.dtb"
        subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"],
                       input=fixture, text=True, check=True)
        boot(args, dtb)


if __name__ == "__main__":
    main()
