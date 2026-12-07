#!/usr/bin/env python3
"""Pack the UART1/RTC/XOR direct-services checkpoint using frozen rescue inputs."""

import argparse
import gzip
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
from architecture.phase4.audit_firstboot import verified_files
from recovery.phase4.check_ram_map import legacy_payload

THERMAL = REPO / "buildroot/thermal-autonomy"
THERMAL_PACK = runpy.run_path(str(THERMAL / "prepare-candidate.py"))
DIRECT_PACK = runpy.run_path(str(HERE.parent / "direct-rootfs1/pack.py"))
LEGACY = runpy.run_path(str(REPO / "recovery/nor-lab/simulate.py"))["legacy"]
ROOTFS_SLOT = DIRECT_PACK["ROOTFS1_SLOT"]
ROOTFS_RAM = DIRECT_PACK["ROOTFS1_RAM"]
PROFILES = {
    "HW1": "6.12.119-hw1-revival-direct-services",
    "HW2 Lab": "6.12.119-hw2-lab-revival-direct-services",
    "LCD Lab": "6.12.119-lcd-lab-revival-direct-services",
    "LCD Net": "6.12.119-lcd-net-revival-direct-services",
}
HW1_RESCUE = {
    "initramfs.cpio.gz": "ee5e1bc6826fecf78bf53abd29524c3e74f6739fa388626c395f1b48de125a16",
    "kirkwood.dtb": "2d6e861c3ea6ddb64cf9ece72e4a25ea242f8684a416fb9536ed68b46bda11dc",
}
THERMAL_DIR = Path("usr/libexec/revival/thermal")


def archive(bundle):
    if "initramfs.cpio.gz" not in verified_files(bundle):
        raise ValueError("expected the verified RootFS1 bundle")
    return THERMAL_PACK["entries"](bundle / "initramfs.cpio.gz")


def update_entry(entries, name, body):
    mode, device, _ = entries[name]
    entries[name] = mode, device, body


def rootfs_entries(thermal, deployed, modroot, expected_release):
    entries = archive(thermal)
    if deployed:
        deployed_entries = archive(deployed)
        deployed_init = deployed_entries["init"][2]
        if entries["init"][2] != THERMAL_PACK["rescue_init"](deployed_init):
            raise ValueError("thermal and deployed init policies disagree")
        for name, entry in deployed_entries.items():
            if name not in ("init", "bin/busybox") and entries.get(name) != entry:
                raise ValueError(f"thermal and deployed RootFS1 disagree at {name}")
        update_entry(entries, "init", THERMAL_PACK["rescue_init"](deployed_init, usb_root_auto=True))
    release, groups, files = DIRECT_PACK["module_files"](modroot, usb_root=True)
    if release != expected_release:
        raise ValueError("unexpected module release")
    for group, rows in groups.items():
        name = f"etc/revival/modules/{group}"
        if entries[name][2] != rows.encode():
            raise ValueError(f"the dependency list changed for {group}")
    update_entry(entries, "etc/revival/modules/release", (release + "\n").encode())

    module_parent = "lib/modules/"
    result = {name: item for name, item in entries.items() if not name.startswith(module_parent)}
    for module in files:
        name = Path(module_parent) / release / module.relative_to(modroot)
        for parent in reversed(name.parents):
            if str(parent).startswith(module_parent):
                result.setdefault(str(parent), (stat.S_IFDIR | 0o755, (0, 0), b""))
        result[str(name)] = stat.S_IFREG | 0o644, (0, 0), module.read_bytes()
    print(f"Preserved rescue, DHCP and USB policy; {len(files)} matching rescue modules; groups {', '.join(groups)}")
    return result


def packaged_thermal(entries, check_sources):
    for name, path in (
        (THERMAL_DIR / "qcontrol", None),
        (THERMAL_DIR / "qcontrol-fan.lua", THERMAL / "qcontrol-fan.lua"),
        (THERMAL_DIR / "thermal-checkpoint.sh", THERMAL / "thermal-checkpoint.sh"),
        (Path("usr/sbin/revival-thermal"), THERMAL / "thermal-service.sh"),
    ):
        mode, _, data = entries[str(name)]
        if check_sources and path and data != path.read_bytes():
            raise ValueError(f"thermal input no longer matches reviewed source: {name}")
        yield name, stat.S_IMODE(mode), data


def write_overlay(output, modroot, entries, check_sources):
    with gzip.GzipFile(output, "wb", mtime=0) as stream, tarfile.open(fileobj=stream, mode="w") as archive:
        directories = set()

        def attach(path, mode, body):
            for directory in reversed(path.parents):
                if directory in directories or str(directory) == ".":
                    continue
                info = tarfile.TarInfo(str(directory))
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                archive.addfile(info)
                directories.add(directory)
            info = tarfile.TarInfo(str(path))
            info.mode = mode
            info.size = len(body)
            archive.addfile(info, BytesIO(body))

        for item in sorted(modroot.rglob("*")):
            if item.name in {"build", "source"} or item.is_dir():
                continue
            if item.is_symlink():
                raise ValueError(f"unexpected link in module tree: {item.name}")
            attach(Path("lib/modules") / modroot.name / item.relative_to(modroot), 0o644, item.read_bytes())
        for name, mode, data in packaged_thermal(entries, check_sources):
            attach(name, mode, data)


def lcd_dtb(original, dtc, config):
    command_line = 'CONFIG_CMDLINE="console=ttynull rdinit=/init initrd=0xa00000,0x900000 panic=0"'
    if {command_line, "CONFIG_NULL_TTY=y", "CONFIG_CMDLINE_FORCE=y"} - set(config.splitlines()):
        raise ValueError("the LCD profile needs a dedicated non-UART kernel console")
    with tempfile.TemporaryDirectory(prefix="revival-lcd-dtb-") as work:
        source = Path(work) / "source.dtb"
        result = Path(work) / "result.dtb"
        source.write_bytes(original)
        tree = subprocess.check_output([dtc, "-q", "-I", "dtb", "-O", "dts", source], text=True)
        tree, removed = re.subn(r"^[ \t]*(?:linux,)?stdout-path\s*=.*;\n", "", tree, flags=re.MULTILINE)
        if not 1 <= removed <= 2:
            raise ValueError("unexpected stdout-path in the frozen HW1 DTB")
        subprocess.run([dtc, "-q", "-I", "dts", "-O", "dtb", "-o", result, "-"],
                       input=tree, text=True, check=True)
        return result.read_bytes()


def main():
    args = argparse.ArgumentParser(description=__doc__)
    for name in ("thermal", "kernel", "modroot", "output"):
        args.add_argument(f"--{name}", type=Path, required=True)
    args.add_argument("--deployed", type=Path, help="deployed rescue reference for HW1 assembly")
    args.add_argument("--profile", choices=PROFILES, default="HW1")
    args.add_argument("--dtc", type=Path, help="device tree compiler for LCD profiles")
    opts = args.parse_args()
    opts.kernel = opts.kernel.resolve()
    opts.output = opts.output.resolve()
    hardware_lab = opts.profile != "HW1"
    if hardware_lab == bool(opts.deployed):
        args.error("HW1 requires --deployed; lab profiles expect the frozen HW1 rescue as --thermal")
    verified = verified_files(opts.thermal)
    if "kirkwood.dtb" not in verified:
        raise ValueError("expected a verified UART1 DTB")
    if hardware_lab:
        for name, digest in HW1_RESCUE.items():
            if name not in verified or sha256((opts.thermal / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"{opts.profile} needs the frozen HW1 rescue input {name}")
    dtb = (opts.thermal / "kirkwood.dtb").read_bytes()
    if opts.profile in ("LCD Lab", "LCD Net"):
        if not opts.dtc:
            args.error("LCD profiles require --dtc")
        dtb = lcd_dtb(dtb, opts.dtc.resolve(), (opts.kernel / ".config").read_text())
    zimage = (opts.kernel / "arch/arm/boot/zImage").read_bytes()
    release = PROFILES[opts.profile]
    if (opts.kernel / "include/config/kernel.release").read_text().strip() != release:
        raise ValueError("unexpected kernel release")
    entries = rootfs_entries(opts.thermal, opts.deployed, opts.modroot, release)
    cpio, _ = THERMAL_PACK["write_archive"](entries, {}, {}, opts.kernel / "usr/gen_init_cpio")
    packed = gzip.compress(cpio, mtime=0)
    kernel = LEGACY(zimage + dtb, 2, 0, 0x04000000, f"Revival Kirkwood {opts.profile}".encode())
    initrd = LEGACY(packed, 3, 1, ROOTFS_RAM + 64, f"Revival RootFS1 {opts.profile}".encode())
    if len(kernel) > 7 * (256 << 10) or len(initrd) > ROOTFS_SLOT or len(cpio) > 16 << 20:
        raise ValueError("checkpoint exceeds the existing boot budgets")
    os.umask(0o077)
    opts.output.mkdir()
    files = {
        "revival-direct.uImage": kernel, "zImage": zimage, "kirkwood.dtb": dtb,
        "linux.config": (opts.kernel / ".config").read_bytes(),
        "initramfs.cpio.gz": packed, "RootFS1-stock.bin": packed.ljust(ROOTFS_SLOT, b"\0"),
        "revival.uInitrd": initrd,
    }
    for name, data in files.items():
        (opts.output / name).write_bytes(data)
    if legacy_payload(opts.output / "revival-direct.uImage", 2, 0) != (zimage + dtb, 0x04000000, 0x04000000):
        raise ValueError("unexpected stock kernel wrapper")
    if legacy_payload(opts.output / "revival.uInitrd", 3, 1) != (packed, ROOTFS_RAM + 64, ROOTFS_RAM + 64):
        raise ValueError("unexpected initrd wrapper")
    write_overlay(opts.output / "usb-overlay.tar.gz", opts.modroot, entries, check_sources=not hardware_lab)
    files["usb-overlay.tar.gz"] = (opts.output / "usb-overlay.tar.gz").read_bytes()
    (opts.output / "SHA256SUMS").write_text("".join(f"{sha256(blob).hexdigest()}  {name}\n"
                                                for name, blob in files.items()))
    print(f"uImage {len(kernel):,} B, RootFS1 gzip {len(packed):,} B and padded slot {ROOTFS_SLOT:,} B")


if __name__ == "__main__":
    main()
