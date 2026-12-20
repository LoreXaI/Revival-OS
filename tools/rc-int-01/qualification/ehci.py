"""Reboot an exact read-only p1 with a disposable state partition over emulated EHCI."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess as sp
import tempfile
import uuid

import pexpect
import samba_service

SERVICE = Path(__file__).resolve().parents[3] / "buildroot/full-system"
RELEASE = runpy.run_path(str(SERVICE / "test-release-qemu.py"))
digest = RELEASE["sha256"]
STATE = "/var/lib/revival-state"
MARKER = STATE + "/rc-int-01"
MIB = 1024**2


def boot(qemu, kernel, dtb, disk, console, first, samba):
    # The rescue kernel has an integrated EHCI driver. Never load the target
    # modules here. PID 1 is the real p1 shell, not the NAS init sequence.
    args = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic",
            "-monitor", "none", "-audio", "none", "-nic", "none", "-no-reboot",
            "-kernel", str(kernel), "-dtb", str(dtb), "-append",
            "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
            "-device", "usb-ehci,id=usb", "-device", "usb-storage,bus=usb.0,drive=drive",
            "-drive", f"file={disk},format=raw,if=none,id=drive"]
    vm = pexpect.spawn(str(qemu), args, encoding="utf-8", codec_errors="replace", timeout=70)
    vm.logfile_read = console

    def sh(command):
        vm.sendline(command + "; printf '\\nE_RESULT_%d\\n' $?")
        vm.expect(r"\r*\nE_RESULT_(\d+)\r*\n")
        if vm.match[1] != "0":
            raise ValueError(f"guest command failed: {command}")
        vm.expect_exact("# ")

    try:
        vm.expect_exact("# ")
        sh("export PATH=/usr/sbin:/usr/bin:/sbin:/bin && umask 077 && mount -t proc proc /proc && "
           "mount -t sysfs sysfs /sys && mount -t devtmpfs devtmpfs /dev && "
           "mount -t tmpfs tmpfs /run && dmesg -n 1")
        sh("readlink -f /sys/class/block/sda1 | grep -q /usb && "
           "test -x /sbin/init && test -s /etc/revival/release && test ! -e /proc/mdstat && "
           "test -s /lib/modules/6.12.119-lcd-lab-revival-direct-services/modules.dep && "
           "test -s /lib/modules/6.12.119-lcd-net-revival-direct-services/modules.dep")
        sh("revival-state start && revival-state require")
        sh("echo '343be260a53d9ae5d48c91587e30c3a6e4e8db57003284258ec4b4d964ad99ce  "
           "/etc/cron/crontabs/root' | sha256sum -c - && "
           "test -x /usr/sbin/revival-storage-maintenance && test -x /usr/sbin/revival-storage-health && "
           "test -x /usr/sbin/revival-storage-events && test -x /usr/sbin/revival-media")
        sh("crond --help 2>&1 | grep -q '/etc/cron/crontabs' && /etc/init.d/S50crond start && "
           "sleep 1 && kill -0 $(cat /run/crond.pid) && /etc/init.d/S50crond stop")
        if samba:
            samba_service.verify(sh, first)
        if first:
            sh(f"test ! -e {MARKER} && printf persistent >{MARKER} && sync")
        else:
            sh(f'test "$(cat {MARKER})" = persistent && rm {MARKER} && sync')
        sh(f'umount {STATE} && ! dmesg | grep -E "BUG:|WARNING: CPU:|Oops:|Kernel panic|EXT4-fs error"')
        vm.sendline("reboot -f")
        vm.expect(pexpect.EOF)
        vm.close()
        if vm.exitstatus != 0:
            raise ValueError("abnormal QEMU exit")
    finally:
        if not vm.closed:
            vm.close(force=True)


def qualify(lab, root, pinned, out, samba=False):
    if digest(root) != pinned:
        raise ValueError("p1 does not match manifest")
    out.mkdir()
    qemu = lab / "legacy-compat/out/revival-smb-state-final.aoC5wNtE/qemu-system-arm"
    kernel = lab / "update-tests/qemu/arch/arm/boot/zImage"
    dtb = lab / "legacy-compat/out/phase5-services-qemu/versatile-pb.dtb"
    with tempfile.TemporaryDirectory() as work:
        state, disk = Path(work) / "state.ext4", Path(work) / "usb.raw"
        policy = sp.check_output(["debugfs", "-R", "cat /etc/revival/state-uuid", root],
                                 text=True, stderr=sp.DEVNULL)
        with state.open("xb") as f:
            f.truncate(256 * MIB)
        sp.run(["mke2fs", "-q", "-F", "-t", "ext4", "-U", str(uuid.UUID(policy.strip())),
                "-E", "root_owner=0:0", state], check=True)
        sp.run(["debugfs", "-w", "-R", "set_inode_field / mode 040700", state], check=True)
        RELEASE["make_disk"](root, state, disk)
        for phase in ("first", "reboot"):
            with (out / (phase + ".log")).open("x") as console:
                boot(qemu, kernel, dtb, disk, console, phase == "first", samba)
            RELEASE["check_root"](root, disk)
        if digest(root) != pinned:
            raise ValueError("original root changed")
    files = [qemu, kernel, dtb, SERVICE / "test-release-qemu.py", out / "first.log",
             out / "reboot.log", root, Path(__file__)]
    if samba:
        files.append(Path(samba_service.__file__))
    receipt = {p.name: digest(p) for p in files}
    (out / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    print("PASS EHCI root twice, revival-state policy and persistent marker")


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("lab", type=Path)
    cli.add_argument("root", type=Path)
    cli.add_argument("pinned")
    cli.add_argument("out", type=Path)
    cli.add_argument("--samba", action="store_true", help="S1 only, test runtime selection without a listener")
    a = cli.parse_args()
    qualify(a.lab, a.root, a.pinned, a.out, a.samba)
