#!/usr/bin/env python3
"""Assemble and audit a private TS-419P+ rescue pair for an offline USB image."""

import argparse
from hashlib import file_digest
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
SYSTEM = ROOT / "buildroot/full-system"
RESCUE = SYSTEM / "direct-rootfs1"
NETWORK = ROOT / "recovery/firstboot-qualification/pack.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("usb-image", "kernel-build", "gen-init-cpio", "busybox", "dropbear", "host-key",
                 "authorized-key", "update-runtime", "release-key", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        assemble(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Rescue assembly failed: {error}\n")


def assemble(args):
    dropbear = subprocess.check_output(["readelf", "-h", "-A", "-l", args.dropbear], text=True)
    if ("ELF32" not in dropbear or "Version5 EABI" not in dropbear or "INTERP" in dropbear
            or not re.search(r"Machine:\s+ARM\b", dropbear)
            or not re.search(r"Tag_CPU_arch: v5TEJ?\b", dropbear)):
        raise ValueError("the rescue Dropbear must be static ARMv5 EABI")
    release = (args.kernel_build / "include/config/kernel.release").read_text().strip()
    if not re.fullmatch(r"[0-9][0-9A-Za-z_.+-]*", release):
        raise ValueError("invalid direct kernel release")
    config = (args.kernel_build / "artifacts/linux.config").read_text().splitlines()
    if "CONFIG_USB_EHCI_ROOT_HUB_TT=y" not in config:
        raise ValueError("the Kirkwood USB root requires EHCI root-hub TT support")
    modules = args.kernel_build / "modroot/lib/modules" / release
    reader = runpy.run_path(str(SYSTEM / "usb-release-update.py"))
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("choose a new output directory")

    with TemporaryDirectory(prefix=".revival-rescue-", dir=args.output.parent) as scratch:
        work = Path(scratch)
        staged_root = work / "root.ext4"
        with reader["regular"](args.usb_image) as usb:
            layout = reader["layout"](usb)
            p1, p2 = layout["p1"], layout["p2"]
            if p1["bytes"] != 128 << 20 or p2["bytes"] != 256 << 20:
                raise ValueError("expected the Revival 128 MiB p1 and 256 MiB p2")
            root_uuid, state_uuid = (
                reader["filesystem_uuid"](usb, part["offset"], part["bytes"]) for part in (p1, p2)
            )
            if root_uuid == state_uuid:
                raise ValueError("root and state must have distinct UUIDs")
            usb.seek(p1["offset"])
            with staged_root.open("xb") as root:
                for _ in range(p1["bytes"] >> 20):
                    block = usb.read(1 << 20)
                    if len(block) != 1 << 20:
                        raise ValueError("truncated root partition")
                    root.write(block)
        state = subprocess.check_output(
            ["debugfs", "-R", "cat /etc/revival/state-uuid", staged_root], stderr=subprocess.DEVNULL
        )
        index = subprocess.check_output(
            ["debugfs", "-R", f"cat /lib/modules/{release}/modules.dep", staged_root], stderr=subprocess.DEVNULL
        )
        if state != f"{state_uuid}\n".encode() or not index.strip():
            raise ValueError("the USB root lacks its state binding or matching kernel modules")

        base = work / "network"
        subprocess.run(
            [sys.executable, NETWORK, "--gen-init-cpio", args.gen_init_cpio, "--busybox", args.busybox,
             "--dropbear", args.dropbear, "--host-key", args.host_key, "--authorized-key", args.authorized_key,
             "--output", base], check=True
        )
        with (base / "initramfs.cpio.gz").open("rb") as archive:
            checksum = file_digest(archive, "sha256").hexdigest()
        (base / "SHA256SUMS").write_text(f"{checksum}  initramfs.cpio.gz\n")
        pair = work / "pair"
        usb_options = [
            "--usb-root-uuid", root_uuid, "--usb-root-auto", "--usb-state-uuid", state_uuid,
            "--usb-update-runtime", args.update_runtime, "--usb-update-key", args.release_key,
        ]
        subprocess.run(
            [sys.executable, RESCUE / "pack.py", "--gen-init-cpio", args.gen_init_cpio,
             "--busybox", args.busybox, "--network-base", base, "--module-tree", modules,
             "--output", pair, *usb_options], check=True
        )
        subprocess.run(
            [sys.executable, RESCUE / "audit-pair.py", args.kernel_build, pair, *usb_options], check=True
        )
        kernel = pair / "revival-direct.uImage"
        shutil.copyfile(args.kernel_build / "artifacts" / kernel.name, kernel)
        with kernel.open("rb") as image, (pair / "SHA256SUMS").open("a") as sums:
            sums.write(f"{file_digest(image, 'sha256').hexdigest()}  {kernel.name}\n")

        args.output.mkdir(mode=0o700)
        try:
            for path in pair.iterdir():
                path.rename(args.output / path.name)
        except OSError:
            shutil.rmtree(args.output)
            raise
    print("Rescue pair audited. Store its provisioned files with the target NAS records.")


if __name__ == "__main__":
    main()
