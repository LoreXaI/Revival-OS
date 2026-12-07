#!/usr/bin/env python3
"""Boot the exact provisioned cpio under the ARM926 fixture with conflicting initrds."""

import argparse
from pathlib import Path
import os
import re
import socket
import subprocess
import time
import pexpect


def marker(guest, value, seconds=65):
    cases = [value, "REVIVAL_FIRSTBOOT_STOP", "Kernel panic", pexpect.EOF, pexpect.TIMEOUT]
    result = guest.expect_exact(cases, timeout=seconds)
    if result:
        raise RuntimeError(f"expected {value}: {guest.before[-2000:]} ({result})")
    return guest.before


def trial(args, label, ramdisk):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
    known = args.output / f"{label}.known-hosts"
    known.write_text(f"[127.0.0.1]:{port} {args.host_public.read_text().strip()}\n")
    params = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-monitor", "none",
              "-audio", "none", "-no-reboot", "-kernel", str(args.kernel), "-dtb", str(args.dtb),
              "-initrd", str(ramdisk), "-append", "root=/dev/ram initrd=0xa00000,0x900000 rdinit=/qts-init",
              "-netdev", f"user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{port}-:2222",
              "-device", "rtl8139,netdev=lab,romfile="]
    start = time.monotonic()
    ssh = ["ssh", "-F", "/dev/null", "-p", str(port), "-o", "BatchMode=yes",
           "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=5",
           "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={known}"]
    with (args.output / f"{label}.serial.log").open("w") as log:
        guest = pexpect.spawn(str(args.qemu), params, encoding="utf-8", codec_errors="replace")
        guest.logfile_read = log
        try:
            marker(guest, "REVIVAL_FIRSTBOOT_RAM_ONLY")
            marker(guest, "REVIVAL_FIRSTBOOT_NETWORK entropy-wait")
            marker(guest, "REVIVAL_FIRSTBOOT_NETWORK entropy-ready")
            marker(guest, "Not backgrounding")
            diagnostic = ("uname -r && cat /proc/cmdline /proc/sys/kernel/random/boot_id /run/interface"
                          " && [ ! -e /external-overlay ] && [ ! -e /dev/ttyS1 ]"
                          " && [ ! -e /sys/class/block ] && [ ! -e /proc/partitions ]"
                          " && [ ! -e /proc/mdstat ] && [ ! -e /dev/mtd0 ]"
                          " && cat /proc/net/route /proc/self/mounts")
            result = subprocess.run(ssh + ["-i", str(args.identity), "root@127.0.0.1", diagnostic],
                                    text=True, capture_output=True, timeout=15)
            (args.output / f"{label}.ssh.log").write_text(result.stdout + result.stderr)
            result.check_returncode()
            release, cmdline, boot, iface, _, *rest = result.stdout.splitlines()
            assert release == "6.12.119-revival-firstboot-qemu"
            assert cmdline == "console=ttyAMA0,115200 rdinit=/init panic=0"
            assert re.fullmatch(r"[0-9a-f-]{36}", boot) and iface.startswith("eth0 10.0.2.")
            routes = [row.split() for row in rest if row.startswith("eth")]
            assert routes and all(row[1] != "00000000" and row[2] == "00000000" for row in routes)
            mounts = [row.split() for row in rest if row.startswith(("rootfs ", "proc ", "sysfs ", "devtmpfs "))]
            assert {row[1] for row in mounts} == {"/", "/proc", "/sys", "/dev"}
            assert all("ro" in row[3].split(",") for row in mounts if row[1] != "/")
            denied = subprocess.run(ssh + ["-o", "PubkeyAuthentication=no", "root@127.0.0.1", "true"],
                                    text=True, capture_output=True, timeout=15)
            assert denied.returncode == 255 and "Permission denied (publickey)" in denied.stderr
            print(f"PASS {label}: pinned SSH at {time.monotonic() - start:.1f}s, forced cmdline, "
                  "external initrd ignored, no block/MTD/RAID/UART1 and no default route")
            return boot
        finally:
            guest.close(force=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("qemu", "kernel", "dtb", "stock", "gen-init-cpio", "host-public", "identity", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    args.output.mkdir(mode=0o700)
    rootfs1 = args.output / "stock-rootfs1.bin"
    rootfs1.write_bytes(args.stock.read_bytes()[0x400000:0xd00000])
    marker_file = args.output / "marker"
    marker_file.write_text("external payload must be ignored\n")
    spec = args.output / "overlay.spec"
    spec.write_text(f"file /external-overlay {marker_file.resolve()} 0644 0 0\n")
    external = args.output / "external.cpio"
    with external.open("wb") as archive:
        subprocess.run([args.gen_init_cpio, "-t", "0", spec], stdout=archive, check=True)
    first = trial(args, "stock-rootfs1", rootfs1)
    second = trial(args, "valid-external-cpio", external)
    assert first != second
    print("PASS two distinct boot IDs and independent cold boots")


if __name__ == "__main__":
    main()
