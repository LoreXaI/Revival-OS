#!/usr/bin/env python3
"""Boot the integrated root with the ordinary init and check storage hook startup."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import tempfile

import pexpect


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def checked(command, *, output=None):
    return subprocess.run(command, stdout=output, stderr=subprocess.PIPE, check=True, timeout=30)


def test(args, directory):
    source = args.disk
    assert source.is_file() and not source.is_symlink()
    before = digest(source)
    fixture = directory / "disk.raw"
    checked(["cp", "--reflink=auto", "--sparse=always", source, fixture])
    partitions = json.loads(subprocess.check_output(["sfdisk", "--json", fixture], text=True))
    layout = partitions["partitiontable"]
    p1 = layout["partitions"][0]
    sector = layout["sectorsize"]
    root = directory / "root.ext4"
    checked(["dd", f"if={fixture}", f"of={root}", f"bs={sector}", f"skip={p1['start']}",
             f"count={p1['size']}", "status=none"])
    original = subprocess.check_output(["debugfs", "-R", "cat /etc/inittab", root],
                                       stderr=subprocess.DEVNULL, text=True)
    assert "::sysinit:/etc/init.d/rcS" in original, original
    inittab = directory / "inittab"
    inittab.write_text(original.rstrip("\n") + "\n::once:/bin/sh /etc/revival-boot-check\n")
    check = directory / "check"
    check.write_text("""#!/bin/sh
if grep -Fq '"schema":1' /run/revival-storage-health/status.json &&
   grep -Fq '"schema":1' /run/revival-storage-events/status.json &&
   grep -Fq '"status":"disabled"' /run/revival-storage-maintenance/status.json &&
   grep -Fq 'revival-storage-maintenance tick' /etc/cron/crontabs/root &&
   pidof crond >/dev/null; then
    printf '%s\\n' REVIVAL_STORAGE_NORMAL_BOOT_PASS
else
    date -u
    cat /run/revival-storage-health/status.json /run/revival-storage-events/status.json \\
        /run/revival-storage-maintenance/status.json
    pidof crond
    printf '%s\\n' REVIVAL_STORAGE_NORMAL_BOOT_FAIL
fi
""")
    commands = directory / "debugfs.commands"
    commands.write_text(f"rm /etc/inittab\nwrite {inittab} /etc/inittab\nwrite {check} /etc/revival-boot-check\n"
                        "set_inode_field /etc/inittab uid 0\nset_inode_field /etc/inittab gid 0\n"
                        "set_inode_field /etc/inittab mode 0100644\n")
    checked(["debugfs", "-w", "-f", commands, root], output=subprocess.DEVNULL)
    checked(["e2fsck", "-fn", root], output=subprocess.DEVNULL)
    checked(["dd", f"if={root}", f"of={fixture}", f"bs={sector}", f"seek={p1['start']}",
             "conv=notrunc", "status=none"])

    command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic",
               "-no-reboot", "-audio", "none", "-monitor", "none", "-snapshot",
               "-kernel", str(args.kernel), "-dtb", str(args.dtb),
               "-drive", f"file={fixture},if=scsi,format=raw",
               "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload panic=-1",
               "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile="]
    with args.log.open("w") as log:
        guest = pexpect.spawn(str(args.qemu), command, encoding="utf-8", codec_errors="replace", timeout=120)
        guest.logfile_read = log
        try:
            marker = guest.expect_exact(["REVIVAL_STORAGE_NORMAL_BOOT_PASS", "REVIVAL_STORAGE_NORMAL_BOOT_FAIL"])
            assert marker == 0, guest.before[-2200:]
        finally:
            guest.close(force=True)
    assert digest(source) == before
    print("PASS ordinary BusyBox boot started storage health, event cache, maintenance and cron; source unchanged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("qemu", "kernel", "dtb", "disk", "log"):
        parser.add_argument("--" + opt, type=Path, required=True)
    with tempfile.TemporaryDirectory(prefix="revival-storage-boot-") as scratch:
        test(parser.parse_args(), Path(scratch))
