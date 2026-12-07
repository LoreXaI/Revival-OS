#!/usr/bin/env python3
"""Test a raw padded RootFS1 using the stock RAM location in QEMU ARM926."""

import argparse
from pathlib import Path
import subprocess

import pexpect

READY = "REVIVAL_DIRECT_ROOTFS1_READY"
SLOT = 0x00900000


def boot(qemu, kernel, dtb, rootfs):
    return pexpect.spawn(str(qemu), [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-monitor", "none",
        "-audio", "none", "-no-reboot", "-nic", "none",
        "-kernel", str(kernel), "-dtb", str(dtb),
        "-device", f"loader,file={rootfs},addr=0xa00000,force-raw=on",
        "-append", "console=ttyAMA0,115200 rdinit=/init initrd=0xa00000,0x900000 panic=0",
    ], encoding="utf-8", codec_errors="replace", timeout=20)


def expect(guest, marker):
    result = guest.expect_exact([marker, "Kernel panic", "REVIVAL_DIRECT_ROOTFS1_STOP", pexpect.EOF, pexpect.TIMEOUT])
    if result != 0:
        raise ValueError(f"guest did not reach {marker}: {guest.before[-1700:]}")


def check(qemu, kernel, dtb, package, modular, block):
    if package.stat().st_size != SLOT:
        raise ValueError("raw stock RootFS1 must be exactly 9 MiB")
    guest = boot(qemu, kernel, dtb, package)
    try:
        expect(guest, READY)
        expect(guest, "# ")
        block_probe = "test -d /sys/class/block && test -r /proc/partitions && " if block else ""
        guest.sendline("grep -q 'initrd=0xa00000,0x900000' /proc/cmdline && " + block_probe +
                       "test ! -e /proc/mdstat && printf '%s\\n' RFS1_POLICY_PASS")
        guest.expect(r"\r+\nRFS1_POLICY_PASS\r+\n")
        if modular:
            guest.sendline("/sbin/revival-modules storage")
            expect(guest, "Module release differs from running kernel")
        guest.sendline("exit")
        expect(guest, "REVIVAL_DIRECT_ROOTFS1_SERIAL_EXIT")
    finally:
        guest.close(force=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "kernel", "dtb", "serial", "modular"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--block", action="store_true", help="require the guest block class and proc partitions")
    args = parser.parse_args()
    print(subprocess.check_output([args.qemu, "--version"], text=True).splitlines()[0])
    check(args.qemu, args.kernel, args.dtb, args.serial, False, args.block)
    print("PASS 9 MiB padded raw RootFS1 at 0xa00000, no QEMU -initrd, console and mount policy")
    check(args.qemu, args.kernel, args.dtb, args.modular, True, args.block)
    print("PASS modular archive boot, foreign kernel release rejected without loading modules")
    if args.block:
        print("PASS /sys/class/block and /proc/partitions allowed, no MD at boot")


if __name__ == "__main__":
    main()
