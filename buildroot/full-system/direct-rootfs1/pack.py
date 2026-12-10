#!/usr/bin/env python3
"""Build a stock-loader RootFS1 archive from audited ARMv5 inputs."""

import argparse
import gzip
from hashlib import sha256
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from architecture.phase4.audit_firstboot import archive_entries, verified_files
from recovery.phase4.check_ram_map import legacy_payload

ROOTFS1_RAM = 0x00A00000
ROOTFS1_SLOT = 0x00900000
SAFE_PATH = re.compile(r"[A-Za-z0-9_.+/-]+")
STORAGE = ("pci_mvebu", "sata_mv", "sd_mod", "ext4", "squashfs", "ehci_orion", "usb_storage")
USB_ROOT = ("sd_mod", "ext4", "ehci_orion", "usb_storage")
UUID_PATTERN = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
APPLET_NAMES = ("sh", "mount", "sleep", "cat", "ls", "awk", "grep", "head", "uname",
                "dmesg", "sha256sum", "blkid", "insmod", "lsmod")
MAINTENANCE_APPLETS = ("AWK", "DD", "MV", "OD", "SHA256SUM", "STAT", "FEATURE_STAT_FORMAT",
                       "MKDIR", "MKTEMP", "RMDIR", "SYNC")
UPDATE_RUNTIME = ("usb-release-rescue.arm", "ld-linux.so.3", "libc.so.6", "libcrypto.so.3",
                  "libatomic.so.1", "libgcc_s.so.1", "libz.so.1")
UPDATE_DIRECTORY = "usr/lib/revival/usb-update"
THERMAL = ROOT / "buildroot/thermal-autonomy"
THERMAL_PREFIX = "usr/libexec/revival/thermal"
UART1_APPLETS = ("FLOCK", "SETSID")


def uart1_fan_files(bundle):
    if not {"qcontrol", "qcontrol-fan.lua", "thermal-checkpoint.sh"} <= verified_files(bundle):
        raise ValueError("incomplete verified UART1 fan bundle")
    qcontrol = bundle / "qcontrol"
    elf = subprocess.check_output(["readelf", "-h", "-l", "-A", qcontrol], text=True)
    if not re.search(r"Machine:\s+ARM\b", elf) or "INTERP" in elf or "Tag_CPU_arch: v5TE" not in elf:
        raise ValueError("the UART1 fan actuator must be static ARMv5TE")
    files = {f"{THERMAL_PREFIX}/qcontrol": (0o700, qcontrol.read_bytes())}
    for name, mode in (("qcontrol-fan.lua", 0o600), ("thermal-checkpoint.sh", 0o700)):
        data = (THERMAL / name).read_bytes()
        if (bundle / name).read_bytes() != data:
            raise ValueError(f"the UART1 fan bundle differs from its reviewed {name}")
        files[f"{THERMAL_PREFIX}/{name}"] = (mode, data)
    files["usr/sbin/revival-thermal"] = (0o700, (THERMAL / "thermal-service.sh").read_bytes())
    return files


def maintenance_files(runtime, key):
    if not set(UPDATE_RUNTIME) <= verified_files(runtime):
        raise ValueError("incomplete verified ARMv5 USB update runtime")
    for name in UPDATE_RUNTIME:
        elf = subprocess.check_output(["readelf", "-h", "-d", runtime / name], text=True)
        needed = set(re.findall(r"\(NEEDED\).*?\[([^]]+)\]", elf))
        if not re.search(r"Machine:\s+ARM", elf) or not needed <= set(UPDATE_RUNTIME):
            raise ValueError(f"incorrect ARM ELF or incomplete dependency closure for {name}")
    public = subprocess.check_output(["openssl", "pkey", "-pubin", "-in", key, "-pubout", "-outform", "DER"])
    if len(public) != 44 or not public.startswith(bytes.fromhex("302a300506032b6570032100")):
        raise ValueError("USB update requires an Ed25519 public key")
    return {f"{UPDATE_DIRECTORY}/{name}": (runtime / name).read_bytes() for name in UPDATE_RUNTIME} | {
        f"{UPDATE_DIRECTORY}/release-key.pem": key.read_bytes(),
    }


def module_info(path):
    output = subprocess.check_output(["modinfo", path], text=True)
    return dict(tuple(field.strip() for field in line.split(":", 1)) for line in output.splitlines() if ":" in line)


def module_files(tree, usb_root=False):
    release = tree.name
    if not re.fullmatch(r"[0-9][A-Za-z0-9_.+-]*", release):
        raise ValueError("module tree directory must be a kernel release")
    available = {}
    for path in sorted(tree.rglob("*.ko")):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"invalid installed module: {path.name}")
        info = module_info(path)
        name = info.get("name", path.stem).replace("-", "_")
        if name in available or info.get("vermagic", "").split()[:1] != [release]:
            raise ValueError(f"duplicate or mismatched module: {name}")
        available[name] = (path, tuple(dep for dep in info.get("depends", "").split(",") if dep))

    selected = set()
    groups = {}
    roots = {"storage": STORAGE}
    if usb_root:
        roots["usb-root"] = USB_ROOT
    for group, targets in (("raid", ("md_mod", "raid1")), ("nfs", ("nfsd",)), ("cesa", ("marvell_cesa",))):
        if set(targets) & available.keys():
            roots[group] = targets
    for group, targets in roots.items():
        pending = set()
        names = []

        def append_module(name):
            if name in names:
                return
            if name in pending or name not in available:
                raise ValueError(f"missing or cyclic module dependency: {name}")
            pending.add(name)
            _, deps = available[name]
            for dep in deps:
                append_module(dep.replace("-", "_"))
            pending.remove(name)
            names.append(name)

        for target in targets:
            append_module(target)
        if group in {"storage", "usb-root"} and {"md_mod", "raid1"} & set(names):
            raise ValueError(f"{group} group depends on MD or RAID")
        if group == "usb-root" and {"pci_mvebu", "libata", "sata_mv"} & set(names):
            raise ValueError("USB root group depends on PCIe or SATA")
        groups[group] = "".join(f"{name} {available[name][0].relative_to(tree)}\n" for name in names)
        selected.update(names)
    return release, groups, sorted(available[name][0] for name in selected)


def base_entries(private_base):
    if private_base:
        if "initramfs.cpio.gz" not in verified_files(private_base):
            raise ValueError("the private bootstrap manifest lacks its initramfs")
        for name, mode, device, data in archive_entries(private_base / "initramfs.cpio.gz"):
            if name in {"init", "bin/busybox", "sbin/kexec"}:
                continue
            yield name, mode, device, data
        return
    for name in ("bin", "sbin", "proc", "sys", "dev", "etc", "root", "run", "tmp"):
        yield name, stat.S_IFDIR | (0o700 if name in {"root", "tmp"} else 0o755), (0, 0), b""
    for name, mode, dev in (("dev/console", 0o600, (5, 1)), ("dev/null", 0o666, (1, 3))):
        yield name, stat.S_IFCHR | mode, dev, b""


def uart1_rescue_init(init):
    guard = b'/dev/watchdog /dev/ttyS1;'
    anchor = b'. /sbin/revival-usb-root\n'
    if init.count(guard) != 1 or init.count(anchor) != 1:
        raise ValueError("rescue init lacks the UART1 exclusion or USB handoff")
    diagnostic = b'''if /usr/libexec/revival/thermal/thermal-checkpoint.sh --check-uart; then
    printf '%s\\n' 'REVIVAL_DIRECT_ROOTFS1_UART1 ready'
else
    printf '%s\\n' 'REVIVAL_DIRECT_ROOTFS1_UART1 pending unavailable-or-mismapped'
fi
'''
    return init.replace(guard, b'/dev/watchdog;').replace(anchor, diagnostic + anchor)


def rescue_init(usb_root, usb_root_auto=False, maintenance=False, installed=None, uart1=False):
    if installed is not None:
        anchor = b'. /sbin/revival-usb-root\n'
        if not maintenance or installed.count(anchor) != 1 or b'REVIVAL_USB_ROOT_AUTO_ATTEMPT' not in installed:
            raise ValueError("the installed RootFS1 lacks the known automatic USB handoff")
        return installed.replace(anchor, anchor + b'. /sbin/revival-usb-maintenance-state\n')
    init = (HERE / "init").read_bytes()
    if not usb_root:
        return init
    prefix, marker, _ = init.partition(b"printf '%s\\n' 'Revival direct serial shell.")
    if not marker:
        raise ValueError("rescue init lacks the expected console entry")
    startup = b'. /sbin/revival-usb-root\n'
    if maintenance:
        startup += b'. /sbin/revival-usb-maintenance-state\n'
    if usb_root_auto:
        # The handoff loop consumes the request. Issuing it here, outside that
        # loop, leaves later retries to the authenticated rescue administrator.
        startup += (b'if ( : > /run/revival-usb-root.request ); then\n'
                    b"    printf '%s\\n' 'REVIVAL_USB_ROOT_AUTO_ATTEMPT'\n"
                    b'fi\n')
    init = prefix + startup + b'revival_usb_root "$!"\n'
    return uart1_rescue_init(init) if uart1 else init


def module_loader(usb_root):
    loader = (HERE / "load-modules").read_bytes()
    if usb_root:
        if loader.count(b"cesa:)") != 1 or loader.count(b"cesa'") != 1:
            raise ValueError("module loader lacks the expected group list")
        loader = loader.replace(b"cesa:)", b"cesa:|usb-root:)").replace(b"cesa'", b"cesa|usb-root'")
    return loader


def make_archive(args, stage, usb_root_auto=False):
    listing = []
    names = set()

    def attach(name, mode, device=(0, 0), data=b""):
        if name in names or not SAFE_PATH.fullmatch(name) or ".." in name.split("/") or name.startswith("/"):
            raise ValueError(f"duplicate or unsafe cpio entry: {name}")
        names.add(name)
        prefix = f"/{name}"
        perm = f"{stat.S_IMODE(mode):04o} 0 0"
        kind = stat.S_IFMT(mode)
        if kind == stat.S_IFDIR:
            line = f"dir {prefix} {perm}"
        elif kind == stat.S_IFCHR and (name, device) in {("dev/console", (5, 1)), ("dev/null", (1, 3))}:
            line = f"nod {prefix} {perm} c {device[0]} {device[1]}"
        elif kind == stat.S_IFLNK and data in {b"busybox", b"busybox\0"}:
            line = f"slink {prefix} busybox {perm}"
        elif kind == stat.S_IFREG:
            temporary = f"payload-{len(listing)}"
            (stage / temporary).write_bytes(data)
            line = f"file {prefix} {temporary} {perm}"
        else:
            raise ValueError(f"unsupported cpio entry: {name}")
        listing.append(line)

    profile = stat.S_IFREG | 0o755
    regular = stat.S_IFREG | 0o644
    directory = stat.S_IFDIR | 0o755
    installed = None
    if args.usb_update_base:
        if "initramfs.cpio.gz" not in verified_files(args.usb_update_base):
            raise ValueError("unverified installed RootFS1 archive")
        archive = list(archive_entries(args.usb_update_base / "initramfs.cpio.gz"))
        contents = {name: data for name, _, _, data in archive}
        if (contents.get("etc/revival/usb-root-uuid") != (args.usb_root_uuid + "\n").encode()
                or contents.get("etc/revival/modules/release") != (args.module_tree.name + "\n").encode()
                or "init" not in contents):
            raise ValueError("installed RootFS1 USB UUID or module release differs")
        installed = contents["init"]
        for fields in archive:
            if fields[0] not in {"init", "bin/busybox", "sbin/revival-usb-root"}:
                attach(*fields)
    else:
        for fields in base_entries(args.network_base):
            attach(*fields)
    for applet in APPLET_NAMES:
        if f"bin/{applet}" not in names:
            attach(f"bin/{applet}", stat.S_IFLNK | 0o777, data=b"busybox")
    if usb_root_auto:
        bundle = args.busybox.parent
        applets = ("DD", "MV", "RM", "UMOUNT", "FEATURE_SH_MATH", "IFCONFIG", "UDHCPC", "ZCIP", "TIMEOUT")
        if args.usb_state_uuid:
            applets += tuple(name for name in MAINTENANCE_APPLETS if name not in applets)
        if args.uart1_fan_bundle:
            applets += UART1_APPLETS
        if (args.busybox.name != "busybox" or not (bundle / "SHA256SUMS").is_file()
                or not {"busybox", ".config"} <= verified_files(bundle)
                or not {f"CONFIG_{name}=y" for name in applets} <= set((bundle / ".config").read_text().splitlines())):
            raise ValueError("automatic USB boot requires verified BusyBox applets and shell arithmetic")
    binary = args.busybox.read_bytes()
    elf = subprocess.check_output(["readelf", "-h", "-l", "-A", args.busybox], text=True)
    if "Machine:" not in elf or not re.search(r"Machine:\s+ARM", elf) or "INTERP" in elf or "Tag_CPU_arch: v5TE" not in elf:
        raise ValueError("BusyBox must be a static ARMv5TE ELF")
    attach("bin/busybox", profile, data=binary)
    if args.usb_root_uuid:
        attach("sbin/revival-usb-root", profile, data=(HERE / "usb-root").read_bytes())
        if not args.usb_update_base:
            attach("etc/revival/usb-root-uuid", regular, data=(args.usb_root_uuid + "\n").encode())
            attach("newroot", directory)
    if args.usb_state_uuid:
        attach("etc/revival/usb-state-uuid", regular, data=(args.usb_state_uuid + "\n").encode())
        attach("state-maintenance", stat.S_IFDIR | 0o700)
        attach("sbin/revival-usb-maintenance-state", regular, data=(HERE / "maintenance-state").read_bytes())
        attach("sbin/revival-usb-maintenance", profile, data=(HERE / "maintenance-worker").read_bytes())
        for folder in ("usr", "usr/lib", "usr/lib/revival", UPDATE_DIRECTORY):
            if folder not in names:
                attach(folder, directory)
        for path, data in maintenance_files(args.usb_update_runtime, args.usb_update_key).items():
            attach(path, regular if path.endswith(".pem") else profile, data=data)
    if args.uart1_fan_bundle:
        for folder in ("usr", "usr/libexec", "usr/libexec/revival", THERMAL_PREFIX, "usr/sbin"):
            if folder not in names:
                attach(folder, directory)
        for applet in ("flock", "mkdir", "mv", "rm", "setsid", "timeout"):
            path = f"bin/{applet}"
            if path not in names:
                attach(path, stat.S_IFLNK | 0o777, data=b"busybox")
        for path, (mode, data) in uart1_fan_files(args.uart1_fan_bundle).items():
            attach(path, stat.S_IFREG | mode, data=data)
    attach("init", profile, data=rescue_init(bool(args.usb_root_uuid), usb_root_auto, bool(args.usb_state_uuid),
                                             installed, uart1=bool(args.uart1_fan_bundle)))

    if args.module_tree and not args.usb_update_base:
        release, groups, files = module_files(args.module_tree, bool(args.usb_root_uuid))
        root = f"lib/modules/{release}"
        for name in ("etc/revival", "etc/revival/modules", "lib", "lib/modules", root):
            if name not in names:
                attach(name, directory)
        attach("sbin/revival-modules", profile, data=module_loader(bool(args.usb_root_uuid)))
        attach("etc/revival/modules/release", regular, data=(release + "\n").encode())
        for group, listing_text in groups.items():
            attach(f"etc/revival/modules/{group}", regular, data=listing_text.encode())
        for file in files:
            path = f"{root}/{file.relative_to(args.module_tree)}"
            folder = Path(path).parent
            for parent in reversed([folder, *folder.parents]):
                if str(parent) != "." and str(parent) not in names:
                    attach(str(parent), directory)
            attach(path, regular, data=file.read_bytes())
        print(f"Explicit groups {', '.join(groups)}, {release}, {len(files)} unique modules")

    spec = stage / "spec"
    spec.write_text("\n".join(listing) + "\n")
    return subprocess.check_output([args.gen_init_cpio.resolve(), "-t", "0", spec], cwd=stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("gen-init-cpio", "busybox", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--module-tree", type=Path, help="installed lib/modules/KERNEL_RELEASE")
    parser.add_argument("--network-base", type=Path, help="private audited bootstrap bundle with SHA256SUMS")
    parser.add_argument("--usb-root-uuid", help="dedicated ext4 UUID, enables an explicit boot request from rescue SSH")
    parser.add_argument("--usb-root-auto", action="store_true", help="request one automatic USB boot per startup")
    parser.add_argument("--usb-state-uuid", help="dedicated ext4 p2 UUID for one-shot maintenance on the same USB")
    parser.add_argument("--usb-update-runtime", type=Path, help="verified ARMv5 rescue tool and shared libraries")
    parser.add_argument("--usb-update-key", type=Path, help="trusted Ed25519 public key for USB releases")
    parser.add_argument("--usb-update-base", type=Path, help="preserve an installed RootFS1 profile with verified SHA256SUMS")
    parser.add_argument("--uart1-fan-bundle", type=Path, help="verified static fan-only Qcontrol bundle for LCD Net")
    args = parser.parse_args()
    if args.usb_root_auto and not args.usb_root_uuid:
        parser.error("--usb-root-auto requires --usb-root-uuid")
    if args.usb_root_uuid and (not re.fullmatch(UUID_PATTERN, args.usb_root_uuid)
                               or not args.module_tree or not (args.network_base or args.usb_update_base)):
        parser.error("--usb-root-uuid requires a lowercase UUID, --module-tree and a verified base archive")
    if (args.usb_state_uuid or args.usb_update_runtime or args.usb_update_key) and not (
            args.usb_root_auto and args.usb_state_uuid and re.fullmatch(UUID_PATTERN, args.usb_state_uuid)
            and args.usb_state_uuid != args.usb_root_uuid and args.usb_update_runtime and args.usb_update_key):
        parser.error("USB maintenance requires automatic USB boot, a distinct lowercase state UUID, runtime and trust key")
    if args.usb_update_base and (not args.usb_state_uuid or args.network_base):
        parser.error("an installed maintenance base replaces --network-base")
    if args.uart1_fan_bundle and (not args.usb_state_uuid or not args.network_base or args.usb_update_base):
        parser.error("UART1 fan support requires a new automatic USB maintenance profile")
    os.umask(0o077)
    legacy = runpy.run_path(str(ROOT / "recovery/nor-lab/simulate.py"))["legacy"]
    with tempfile.TemporaryDirectory(prefix="revival-direct-rootfs1-") as work:
        expanded = make_archive(args, Path(work), args.usb_root_auto)
    packed = gzip.compress(expanded, mtime=0)
    wrapped = legacy(packed, 3, 1, ROOTFS1_RAM + 64, b"Revival RootFS1")
    if len(wrapped) > ROOTFS1_SLOT or len(expanded) > 32 << 20:
        raise ValueError("initramfs exceeds NOR or active RAM budget")
    args.output.mkdir(mode=0o700)
    files = {
        "initramfs.cpio.gz": packed,
        "RootFS1-stock.bin": packed.ljust(ROOTFS1_SLOT, b"\0"),
        "revival.uInitrd": wrapped,
    }
    for name, data in files.items():
        (args.output / name).write_bytes(data)
    payload, load, entry = legacy_payload(args.output / "revival.uInitrd", 3, 1)
    if payload != packed or (load, entry) != (ROOTFS1_RAM + 64,) * 2:
        raise ValueError("uInitrd verification failed")
    stream = zlib.decompressobj(31)
    if stream.decompress(files["RootFS1-stock.bin"]) != expanded or not stream.eof or any(stream.unused_data):
        raise ValueError("stock slot must contain a complete gzip stream followed by zeros")
    if not expanded.startswith(b"070701"):
        raise ValueError("expected a newc archive")
    (args.output / "SHA256SUMS").write_text("".join(f"{sha256(data).hexdigest()}  {name}\n" for name, data in files.items()))
    print(f"CPIO {len(expanded):,} B, gzip {len(packed):,} B, uInitrd {len(wrapped):,} B")
    print(f"RootFS1 slot {ROOTFS1_SLOT:,} B, raw gzip slack {ROOTFS1_SLOT - len(packed):,} B")
    print("Legacy header/payload CRCs, raw gzip and zero padding verified.")


if __name__ == "__main__":
    main()
