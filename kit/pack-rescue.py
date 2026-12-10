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
    parser.add_argument("--uart1-fan-bundle", type=Path, help="verified static fan-only Qcontrol bundle for LCD Net")
    parser.add_argument("--lcd-panel", type=Path, help="verified ARMv5 Qcontrol panel binary already installed on USB root")
    parser.add_argument("--fdtget", type=Path, help="verify the LCD Net DTB for the optional panel profile")
    args = parser.parse_args()
    if any((args.uart1_fan_bundle, args.lcd_panel, args.fdtget)) and not all((
            args.uart1_fan_bundle, args.lcd_panel, args.fdtget)):
        parser.error("the LCD Net profile requires --uart1-fan-bundle, --lcd-panel and --fdtget")
    os.umask(0o077)
    try:
        assemble(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Rescue assembly failed: {error}\n")


def verify_armv5_static(binary, name):
    elf = subprocess.check_output(["readelf", "-h", "-A", "-l", binary], text=True)
    if ("ELF32" not in elf or "Version5 EABI" not in elf or "INTERP" in elf
            or not re.search(r"Machine:\s+ARM\b", elf) or not re.search(r"Tag_CPU_arch: v5TEJ?\b", elf)):
        raise ValueError(f"the {name} must be static ARMv5 EABI")


def read_root(root, path):
    return subprocess.check_output(["debugfs", "-R", f"cat {path}", root], stderr=subprocess.DEVNULL)


def public_der(pem):
    return subprocess.check_output(["openssl", "pkey", "-pubin", "-pubout", "-outform", "DER"],
                                   input=pem, stderr=subprocess.DEVNULL)


def normalized_ssh_key(data):
    lines = data.splitlines()
    if len(lines) != 1 or not re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?", lines[0]):
        raise ValueError("LCD Net enrollment requires exactly one Ed25519 administrator key")
    return lines[0].split(maxsplit=2)[:2]


def assemble(args):
    verify_armv5_static(args.dropbear, "rescue Dropbear")
    if args.lcd_panel:
        verify_armv5_static(args.lcd_panel, "LCD panel controller")
    release = (args.kernel_build / "include/config/kernel.release").read_text().strip()
    if not re.fullmatch(r"[0-9][0-9A-Za-z_.+-]*", release):
        raise ValueError("invalid direct kernel release")
    config = (args.kernel_build / "artifacts/linux.config").read_text().splitlines()
    if "CONFIG_USB_EHCI_ROOT_HUB_TT=y" not in config:
        raise ValueError("the Kirkwood USB root requires EHCI root-hub TT support")
    if not args.uart1_fan_bundle and "CONFIG_SERIAL_8250_NR_UARTS=1" not in config:
        raise ValueError("a two-UART kernel requires the verified LCD Net profile")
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
        state = read_root(staged_root, "/etc/revival/state-uuid")
        index = read_root(staged_root, f"/lib/modules/{release}/modules.dep")
        if state != f"{state_uuid}\n".encode() or not index.strip():
            raise ValueError("the USB root lacks its state binding or matching kernel modules")
        if args.lcd_panel:
            for module in sorted(modules.rglob("*.ko")):
                path = f"/lib/modules/{release}/{module.relative_to(modules)}"
                if module.is_symlink() or read_root(staged_root, path) != module.read_bytes():
                    raise ValueError(f"the LCD Net USB root has a different kernel module at {path}")
            expected = {
                "/usr/libexec/revival/chassis/qcontrol-lcd": args.lcd_panel,
                "/usr/libexec/revival/thermal/qcontrol": args.uart1_fan_bundle / "qcontrol",
            }
            for path, source in expected.items():
                if read_root(staged_root, path) != source.read_bytes():
                    raise ValueError(f"the USB root lacks its verified LCD Net input at {path}")
            inittab = read_root(staged_root, "/etc/inittab")
            if not inittab or re.search(rb"^\s*[^#\s].*(?: |/|:)ttyS0(?: |:|$)|^\s*ttyS0:", inittab, re.M):
                raise ValueError("the LCD Net USB root must reserve UART0 for the panel")
            key = read_root(staged_root, "/etc/revival/usb-release-signers.pem")
            if not key or public_der(key) != public_der(args.release_key.read_bytes()):
                raise ValueError("the LCD Net USB root and rescue must use the same release signing key")
            if read_root(staged_root, "/etc/dropbear/host_key") != args.host_key.read_bytes():
                raise ValueError("the LCD Net USB root and rescue must use the same Dropbear host key")
            authorized = read_root(staged_root, "/root/.ssh/authorized_keys")
            if normalized_ssh_key(authorized) != normalized_ssh_key(args.authorized_key.read_bytes()):
                raise ValueError("the LCD Net USB root and rescue must authorize the same administrator key")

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
        if args.uart1_fan_bundle:
            usb_options += ["--uart1-fan-bundle", args.uart1_fan_bundle]
        subprocess.run(
            [sys.executable, RESCUE / "pack.py", "--gen-init-cpio", args.gen_init_cpio,
             "--busybox", args.busybox, "--network-base", base, "--module-tree", modules,
             "--output", pair, *usb_options], check=True
        )
        if args.fdtget:
            usb_options += ["--fdtget", args.fdtget]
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
