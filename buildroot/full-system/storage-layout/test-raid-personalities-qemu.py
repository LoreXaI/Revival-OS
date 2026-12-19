#!/usr/bin/env python3
"""Check passive inventory, failure handling and MD startup on a modular ARM926 root."""

import argparse
from pathlib import Path
import runpy

import pexpect


HERE = Path(__file__).resolve().parent
shell = runpy.run_path(str(HERE.parent / "test-raid-startup-qemu.py"))["shell"]


def test(args, log):
    command = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot", "-snapshot",
        "-audio", "none", "-nic", "none", "-monitor", "none", "-kernel", str(args.kernel),
        "-dtb", str(args.dtb), "-drive", f"file={args.root},if=scsi,format=raw",
        "-append", "root=/dev/sda rootwait ro rootflags=noload console=ttyAMA0,115200 init=/bin/sh panic=-1",
    ]
    guest = pexpect.spawn(str(args.qemu), command, timeout=60, encoding="utf-8", codec_errors="replace")
    guest.logfile_read = log
    try:
        guest.expect(r"# $")
        shell(guest, "export PATH=/usr/sbin:/usr/bin:/sbin:/bin && mount -t proc proc /proc && "
              "mkdir -p /dev/pts /dev/shm && mount -a && dmesg -n 1 && "
              "layout=/usr/libexec/revival/storage-layout && tree=/lib/modules/$(uname -r) && "
              "test -s $tree/modules.dep && test -x $layout && ! grep -Fq '[raid5]' /proc/mdstat")
        shell(guest, "cat /proc/modules >/run/before && $layout status >/dev/null && "
              "! $layout ensure-personality raid456 && ! $layout ensure-personality raid4 && "
              "! $layout ensure-personality raid && cmp /run/before /proc/modules")
        shell(guest, "mount -t tmpfs tmpfs $tree && ! $layout ensure-personality raid5 && "
              "! grep -Fq '[raid5]' /proc/mdstat && umount $tree && "
              "$layout ensure-personality raid5 && grep -Fq '[raid5]' /proc/mdstat && "
              "grep -Fq '[raid6]' /proc/mdstat")
        shell(guest, "/etc/init.d/S37revival-sata start && cat /proc/mdstat && "
              "for level in raid0 raid1 raid10 raid5 raid6; do "
              'grep -Fq "[$level]" /proc/mdstat || exit 1; done && '
              "! grep -Eq '^md[^ ]*[[:space:]]*:' /proc/mdstat && "
              "cat /proc/modules >/run/loaded && /etc/init.d/S37revival-sata start && "
              "$layout status >/dev/null && cmp /run/loaded /proc/modules")
    finally:
        guest.close(force=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "root", "kernel", "dtb", "console"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    with args.console.open("w") as log:
        test(args, log)
    print("PASS passive status, invalid levels, missing modules, on-demand parity, boot and repeated startup")
