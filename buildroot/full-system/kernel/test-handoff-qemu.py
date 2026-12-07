#!/usr/bin/env python3
"""Exercise the merged recovery archive and a native ARM handoff in local QEMU."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
import time

import pexpect

ROOT = Path(__file__).resolve().parents[3]
MARKER = runpy.run_path(str(ROOT / "recovery/firstboot-qualification/test-provisioned.py"))["marker"]


def exercise(args):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
    known = args.output / "guest.known-hosts"
    known.write_text(f"[127.0.0.1]:{port} {args.host_public.read_text().strip()}\n")
    ssh = [
        "ssh", "-F", "/dev/null", "-p", str(port), "-i", str(args.identity),
        "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", "IdentitiesOnly=yes",
        "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={known}",
        "root@127.0.0.1",
    ]

    def guest_command(command, payload=None, timeout=15):
        return subprocess.run(
            [*ssh, command], input=payload, check=True, capture_output=True, timeout=timeout
        ).stdout.decode()

    params = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-monitor", "none",
        "-audio", "none", "-no-reboot", "-kernel", str(args.stage_a_kernel),
        "-dtb", str(args.stage_a_dtb), "-initrd", str(args.stage_a_initramfs),
        "-netdev", f"user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{port}-:2222",
        "-device", "rtl8139,netdev=lab,romfile=",
    ]
    with (args.output / "qemu.serial.log").open("w") as serial:
        guest = pexpect.spawn(str(args.qemu), params, encoding="utf-8", codec_errors="replace")
        guest.logfile_read = serial
        try:
            MARKER(guest, "REVIVAL_FIRSTBOOT_NETWORK entropy-ready")
            MARKER(guest, "Not backgrounding")
            first_id = guest_command("cat /proc/sys/kernel/random/boot_id").strip()
            if not re.fullmatch(r"[0-9a-f-]{36}", first_id):
                raise ValueError("invalid first boot ID")
            for name, artifact in (
                ("stage.zImage", args.stage_b_kernel),
                ("stage.dtb", args.stage_b_dtb),
                ("stage.cpio.gz", args.stage_b_initramfs),
            ):
                payload = artifact.read_bytes()
                remote = f"/tmp/{name}"
                digest = guest_command(f"cat > {remote} && sha256sum {remote}", payload, timeout=45)
                if sha256(payload).hexdigest() != digest.split()[0]:
                    raise ValueError(f"transfer mismatch for {name}")
            loaded = guest_command(
                "/sbin/kexec --debug --kexec-syscall --load /tmp/stage.zImage --type=zImage "
                "--dtb=/tmp/stage.dtb --initrd=/tmp/stage.cpio.gz "
                "--command-line='console=ttyAMA0,115200 rdinit=/init lab_stage=second' "
                "2>&1 && cat /sys/kernel/kexec_loaded"
            )
            (args.output / "kexec-load.txt").write_text(loaded)
            if loaded.splitlines()[-1:] != ["1"]:
                raise ValueError("native kexec did not load a kernel")
            trigger = subprocess.Popen(
                [*ssh, "/sbin/kexec --exec"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            try:
                MARKER(guest, "kexec_core: Starting new kernel")
                if args.services:
                    deadline = time.monotonic() + 80
                    while time.monotonic() < deadline:
                        try:
                            report = guest_command(
                                "cat /proc/sys/kernel/random/boot_id /etc/hostname /run/interface; "
                                "test -x /usr/libexec/sftp-server && "
                                "test -x /usr/libexec/revival-telemetry && "
                                "test -x /usr/sbin/revival-smb-read-only && "
                                "grep -q '^rootfs / rootfs ' /proc/mounts && "
                                "! pidof smbd rpcbind upsd qcontrol",
                                timeout=6,
                            ).splitlines()
                        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                            time.sleep(1)
                            continue
                        if (len(report) == 3 and re.fullmatch(r"[0-9a-f-]{36}", report[0])
                                and report[0] != first_id and report[1] == "revival-ts419-services"
                                and report[2].endswith(" dhcp")):
                            break
                        time.sleep(1)
                    else:
                        raise ValueError("second-stage Buildroot SSH and service checks failed")
                    source = args.output.resolve() / "upload"
                    returned = args.output.resolve() / "download"
                    source.write_bytes(b"Revival ARMv5 Buildroot SFTP\n")
                    subprocess.run(
                        ["sftp", "-P", str(port), *ssh[5:-1], "-F", "/dev/null",
                         "-b", "-", ssh[-1]],
                        input=f'put "{source}" /tmp/revival-smoke\nget /tmp/revival-smoke "{returned}"\n',
                        text=True, check=True, timeout=20, capture_output=True,
                    )
                    if returned.read_bytes() != source.read_bytes():
                        raise ValueError("second-stage SFTP checksum mismatch")
                    print(guest_command("grep '^MemAvailable:' /proc/meminfo").strip())
                    print("PASS operational Buildroot in RAM, pinned SSH, DHCP and data services idle")
                    print("PASS Buildroot SFTP round trip")
                else:
                    MARKER(guest, "REVIVAL-KEXEC-SECOND 6.12.119")
                    guest.expect(r"REVIVAL-KEXEC-SECOND-ID ([0-9a-f-]{36})", timeout=25)
                    if guest.match.group(1) == first_id:
                        raise ValueError("second-stage boot ID did not change")
                    MARKER(guest, "lab_stage=second")
                print("PASS merged archive SSH through CRNG gate and verified zImage/DTB/CPIO transfers")
                print("PASS native ARM32 kexec load and handoff to a new boot ID and second initramfs")
            finally:
                if trigger.poll() is None:
                    trigger.terminate()
                trigger.communicate(timeout=5)
        finally:
            guest.close(force=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "qemu", "stage-a-kernel", "stage-a-dtb", "stage-a-initramfs",
        "stage-b-kernel", "stage-b-dtb", "stage-b-initramfs", "host-public", "identity", "output",
    ):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--services", action="store_true", help="validate the provisioned services initramfs")
    args = parser.parse_args()
    os.umask(0o077)
    args.output.mkdir(mode=0o700)
    exercise(args)


if __name__ == "__main__":
    main()
