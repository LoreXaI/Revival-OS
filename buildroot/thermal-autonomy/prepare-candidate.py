#!/usr/bin/env python3
"""Package the private, manual-only UART1 thermal trial for direct-services."""

import argparse
import gzip
from hashlib import sha256
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
from architecture.phase4.audit_firstboot import archive_entries, verified_files
from recovery.phase4.check_ram_map import check_decompression, check_dtb, legacy_payload

ROOTFS_SIZE = 0x900000
ROOTFS_RAM = 0xA00000
KERNEL_SIZE = 0x200000
LIBEXEC = "usr/libexec/revival/thermal"
CHECKPOINT = f"{LIBEXEC}/thermal-checkpoint.sh"


def checked_files(directory, names):
    if not set(names) <= verified_files(directory):
        raise ValueError("incomplete input manifest")


def entries(archive):
    contents = {}
    for name, mode, device, body in archive_entries(archive):
        path = Path(name)
        if (path.is_absolute() or str(path) != name or ".." in path.parts or name in contents
                or any(character.isspace() for character in name)):
            raise ValueError("invalid or duplicate archive member")
        contents[name] = mode, device, body
    return contents


def rescue_init(baseline, usb_root_auto=False):
    parser = runpy.run_path(str(HERE.parent / "full-system/direct-rootfs1/pack.py"))
    if baseline != parser["rescue_init"](True, True):
        raise ValueError("baseline /init differs from the checked automatic USB policy")
    guard = b"""if /usr/libexec/revival/thermal/thermal-checkpoint.sh --check-uart; then
    printf '%s\\n' 'REVIVAL_DIRECT_ROOTFS1_UART1 ready'
else
    printf '%s\\n' 'REVIVAL_DIRECT_ROOTFS1_UART1 pending unavailable-or-mismapped'
fi
"""
    prepared = parser["rescue_init"](True, usb_root_auto)
    forbidden = b'/dev/watchdog /dev/ttyS1;'
    if prepared.count(forbidden) != 1:
        raise ValueError("no explicit UART1 guard in the baseline")
    return prepared.replace(forbidden, b'/dev/watchdog;').replace(
        b'. /sbin/revival-usb-root\n', guard + b'. /sbin/revival-usb-root\n'
    )


def write_archive(baseline, additions, changed, generator):
    for name in changed:
        if name not in baseline:
            raise ValueError(f"required baseline entry {name} is missing")
    if baseline.keys() & additions.keys():
        raise ValueError("thermal package would overwrite existing archive entries")
    expected = baseline | changed | additions
    with tempfile.TemporaryDirectory(prefix="archive-", dir=generator.parents[1]) as temp:
        work = Path(temp)
        lines = []
        for index, (name, (mode, device, body)) in enumerate(expected.items()):
            kind = stat.S_IFMT(mode)
            perm = f"{stat.S_IMODE(mode):04o} 0 0"
            if kind == stat.S_IFDIR:
                lines.append(f"dir /{name} {perm}")
            elif kind == stat.S_IFCHR and name in ("dev/console", "dev/null"):
                lines.append(f"nod /{name} {perm} c {device[0]} {device[1]}")
            elif kind == stat.S_IFLNK and body.rstrip(b"\0") == b"busybox":
                lines.append(f"slink /{name} busybox {perm}")
            elif kind == stat.S_IFREG:
                payload = f"payload-{index}"
                (work / payload).write_bytes(body)
                lines.append(f"file /{name} {payload} {perm}")
            else:
                raise ValueError(f"unexpected archive member type: {name}")
        spec = work / "spec"
        spec.write_text("\n".join(lines) + "\n")
        return subprocess.check_output([generator, "-t", "0", spec], cwd=work), expected


def validate_binary(path):
    metadata = subprocess.check_output(["readelf", "-h", "-l", "-A", path], text=True)
    if "ARM" not in metadata or "Tag_CPU_arch: v5TE" not in metadata or "INTERP" in metadata:
        raise ValueError(f"expected a static ARMv5 executable: {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline-rootfs", "kernel-build", "dtb", "busybox", "busybox-config", "qcontrol-bundle", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    checked_files(args.baseline_rootfs, ("initramfs.cpio.gz", "RootFS1-stock.bin"))
    checked_files(args.qcontrol_bundle, ("qcontrol", "qcontrol-fan.lua"))
    for binary in (args.busybox, args.qcontrol_bundle / "qcontrol"):
        validate_binary(binary)

    required_applets = ("AWK", "CAT", "FLOCK", "MKDIR", "MV", "RM", "SETSID", "SLEEP", "TIMEOUT", "UMOUNT")
    if not {f"CONFIG_{applet}=y" for applet in required_applets} <= set(args.busybox_config.read_text().splitlines()):
        raise ValueError("thermal BusyBox lacks required applets")
    archive = args.baseline_rootfs / "initramfs.cpio.gz"
    baseline = entries(archive)
    zero = (0, 0)
    profile = (HERE / "qcontrol-fan.lua").read_bytes()
    if profile != (args.qcontrol_bundle / "qcontrol-fan.lua").read_bytes():
        raise ValueError("private Qcontrol profile differs from reviewed fan-only")
    changed = {
        "bin/busybox": (baseline["bin/busybox"][0], zero, args.busybox.read_bytes()),
        "init": (baseline["init"][0], zero, rescue_init(baseline["init"][2])),
    }
    additions = {name: (stat.S_IFDIR | 0o755, zero, b"")
                 for name in ("usr", "usr/libexec", "usr/libexec/revival", LIBEXEC, "usr/sbin")}
    additions.update({f"bin/{applet}": (stat.S_IFLNK | 0o777, zero, b"busybox")
                      for applet in ("flock", "setsid", "mkdir", "mv", "rm", "timeout")})
    for name, mode, data in (
        (f"{LIBEXEC}/qcontrol", 0o700, (args.qcontrol_bundle / "qcontrol").read_bytes()),
        (f"{LIBEXEC}/qcontrol-fan.lua", 0o600, profile),
        (CHECKPOINT, 0o700, (HERE / "thermal-checkpoint.sh").read_bytes()),
        ("usr/sbin/revival-thermal", 0o700, (HERE / "thermal-service.sh").read_bytes()),
    ):
        additions[name] = stat.S_IFREG | mode, zero, data
    build = args.kernel_build.resolve()
    config = (build / ".config").read_text().splitlines()
    required = ('CONFIG_SERIAL_8250_NR_UARTS=2', 'CONFIG_SERIAL_8250_RUNTIME_UARTS=2',
                'CONFIG_CMDLINE="console=ttyS0,115200n8 rdinit=/init initrd=0xa00000,0x900000 panic=0"')
    disabled = ("MTD", "WATCHDOG", "POWER_RESET", "MD_AUTODETECT", "DEVMEM", "DEVKMEM", "DEVPORT")
    if not set(required) <= set(config) or any(f"CONFIG_{name}={state}" in config
                                              for name in disabled for state in ("y", "m")):
        raise ValueError("kernel configuration does not match the UART1 rescue policy")
    expanded, expected = write_archive(baseline, additions, changed, build / "usr/gen_init_cpio")
    packed = gzip.compress(expanded, mtime=0)
    legacy = runpy.run_path(str(REPO / "recovery/nor-lab/simulate.py"))["legacy"]
    kernel = build / "arch/arm/boot"
    zimage = (kernel / "zImage").read_bytes()
    dtb = args.dtb.read_bytes()
    candidate = legacy(zimage + dtb, 2, 0, 0x04000000, b"Revival Kirkwood thermal")
    initrd = legacy(packed, 3, 1, ROOTFS_RAM + 64, b"Revival RootFS1 thermal")
    if len(candidate) > KERNEL_SIZE or len(initrd) > ROOTFS_SIZE or len(expanded) > 16 << 20:
        raise ValueError("thermal review exceeds the boot budgets")
    resident = check_decompression(zimage + dtb, check_dtb(zimage + dtb, dtb),
                                   build / "vmlinux", kernel / "compressed/vmlinux")
    if resident + 0x8000 > ROOTFS_RAM:
        raise ValueError("resident thermal kernel overlaps stock RootFS1")

    os.umask(0o077)
    args.output.mkdir()
    files = {
        "initramfs.cpio.gz": packed,
        "RootFS1-stock.bin": packed.ljust(ROOTFS_SIZE, b"\0"),
        "revival.uInitrd": initrd,
        "revival-direct.uImage": candidate,
        "zImage": zimage,
        "kirkwood.dtb": dtb,
        "linux.config": (build / ".config").read_bytes(),
        "busybox.config": args.busybox_config.read_bytes(),
    }
    for name, data in files.items():
        (args.output / name).write_bytes(data)

    actual = entries(args.output / "initramfs.cpio.gz")
    for name, (mode, device, data) in expected.items():
        if stat.S_ISLNK(mode):
            expected[name] = mode, device, data.rstrip(b"\0")
            actual_mode, actual_device, actual_data = actual[name]
            actual[name] = actual_mode, actual_device, actual_data.rstrip(b"\0")
    if actual != expected:
        raise ValueError("newc round-trip differs from the intended minimal change")
    if legacy_payload(args.output / "revival-direct.uImage", 2, 0) != (zimage + dtb, 0x04000000, 0x04000000):
        raise ValueError("wrong kernel wrapper")
    if legacy_payload(args.output / "revival.uInitrd", 3, 1) != (packed, ROOTFS_RAM + 64, ROOTFS_RAM + 64):
        raise ValueError("wrong initramfs wrapper")
    (args.output / "SHA256SUMS").write_text("".join(f"{sha256(data).hexdigest()}  {name}\n" for name, data in files.items()))
    print(f"PASS {len(baseline) - len(changed)} preserved CPIO entries, incl. rescue SSH and module groups")
    print(f"PASS uImage {len(candidate)} B; kernel ends at {resident + 0x8000:#x}; RootFS1 gzip {len(packed)} B")


if __name__ == "__main__":
    main()
