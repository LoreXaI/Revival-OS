#!/usr/bin/env python3
"""Audit the launch surfaces in a trusted, unpacked Revival services root."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import sys


# Pinned Buildroot dispatchers. Review changes to the glob, .sh subshells,
# argument passing and reverse shutdown order when upgrading Buildroot.
NATIVE = "usr/libexec/revival/supervise-native"
NATIVE_SHA256 = "78cc266fba8afdd201ae1991eaef9ffceff3baaf388206ec58080b4488a1e2eb"
NATIVE_DISPATCH = {
    "etc/init.d/S58revival-supervise": "290187591f594c5e717211ca069ef89bf4bf7d22ac4ccbe0b3ee503aa25c508a",
    "usr/sbin/revival-supervise": "a0c0b1e9a2edd296b673aee5dd1609d2af6222e4841db2ebb5a764c0c0ac903a",
}
DISPATCH = {
    "etc/init.d/rcS": "fe972753ee864f1276a2242be93b45ef5854ce54ce828b0c68f51f833b92ae9f",
    "etc/init.d/rcK": "5219dbe517144b4330bbe7c4af184bee47c141849459ac5f3c03c09af3644779",
    # BusyBox crond must continue using the rootfs crontabs. The existing
    # recovery loop owns retry budgets, shutdown holds and protection checks.
    "etc/init.d/S50crond": "f95a35e05520a86da3770cb051eab3ad411385bb8ae505cb5ec4c7821821aa8a",
    # In normal mode only, drain pending protection input without inheriting
    # either supervisor lock. No worker is started for an empty queue.
    "usr/sbin/revival-supervise": "313dfe956fca8536f8ebf1ee65e8ee9730d61bdf25a43e0c443898bc3979d2d9",
    # fs/cpio/init mounts devtmpfs and execs BusyBox init.
    "init": "b2b964a5b67f90fece2c83dad0986ae44189fc1b7128c5ed9a38c0ca38e89c90",
}
BOOT = """::sysinit:/bin/mount -t proc proc /proc
::sysinit:/bin/mkdir -p /dev/pts /dev/shm
::sysinit:/bin/mount -a
::sysinit:/bin/mkdir -p /run/lock/subsys
::sysinit:/sbin/swapon -a
null::sysinit:/bin/ln -sf /proc/self/fd /dev/fd
null::sysinit:/bin/ln -sf /proc/self/fd/0 /dev/stdin
null::sysinit:/bin/ln -sf /proc/self/fd/1 /dev/stdout
null::sysinit:/bin/ln -sf /proc/self/fd/2 /dev/stderr
::sysinit:/bin/hostname -F /etc/hostname
::sysinit:/etc/init.d/rcS
::shutdown:/etc/init.d/rcK
::shutdown:/sbin/swapoff -a
::shutdown:/bin/umount -a -r""".splitlines()
OPTIONAL_BOOT = {
    "::sysinit:/bin/mount -o remount,rw /": "writable services profile",
    "ttyAMA0::respawn:/sbin/getty -L  ttyAMA0 0 vt100 # GENERIC_SERIAL": "QEMU console",
    "ttyS0::respawn:/sbin/getty -L  ttyS0 0 vt100 # GENERIC_SERIAL": "services console",
}
# Base services images can ship crond alone. Late overlays install a command
# and a SysV script for each duty, either of which makes the job mandatory.
CRONTAB = "etc/cron/crontabs/root"
TICKS = {
    "*/5 * * * * /usr/sbin/revival-storage-health sample": (
        "health cache", "S43revival-storage-health", "storage"),
    "* * * * * /usr/sbin/revival-storage-events sample": (
        "event sampler", "S44revival-storage-events", "storage"),
    "1-59/5 * * * * /usr/sbin/revival-storage-maintenance tick": (
        "maintenance scheduler", "S46revival-storage-maintenance", "storage"),
    "*/5 * * * * /usr/sbin/revival-media tick": (
        "Media lifecycle", "S54revival-media", "media"),
}
HOOKS = {
    "etc/network/if-pre-up.d/wait_iface": "ifup link wait",
    "etc/network/nfs_check": "ifup NFS root guard",
    "usr/share/udhcpc/default.script": "BusyBox DHCP",
    "usr/share/zcip/default.script": "BusyBox link-local",
    "etc/revival/network-event": "native network",
    "etc/revival/network-event-lan": "firstboot LAN",
}
# The scripts below are sourced, even without execute permission. Pin the
# reviewed shell content instead of trying to interpret shell syntax here.
SOURCED = {
    "etc/default/syslogd": "49f62f8f89a4d97331471c95a7dd757ee9f562ecc4ba51cba6cff0de586d468a",
    "etc/default/seedrng": "219dd4213a76fbf210bb8597c338fbec6b61b5b1ae1d680f0d773ffd349643d0",
    "etc/revival/network-carrier": "cc7f32b6fc750e68e5879bafd62cd3d2ceb9a9adb6ff05bda6f285a1df1837e6",
    "etc/revival/network-common": "673f50e31a4e7394eff84d77b6ee37519d07f6a9bfa16f8955c6b00ca8eee550",
    "etc/profile": "82aaa6819e07689a9ff2f1bf7fdb306e91bc9fac89dd650d214996b937cf49c6",
    "etc/profile.d/umask.sh": "9b7dae25ad0e172974b7d845a5d3d76e2f62a06b6556fd9c523031419c78d16a",
}
RULES = {
    # Rules are packaged but the services profiles use devtmpfs without udevd.
    "lib/udev/rules.d/62-nut-usbups.rules": "inactive NUT device rules",
    "usr/lib/udev/rules.d/99-nfs.rules": "inactive NFS readahead rule",
}
ALTERNATE = (
    "etc/cron", "var/spool/cron", "etc/init/", "etc/init.d/", "etc/rc.", "etc/rc.d/",
    "etc/inetd", "etc/xinetd", "etc/mdev", "etc/hotplug", "etc/udev/", "lib/udev/rules.d/",
    "usr/lib/udev/rules.d/", "etc/network/", "etc/revival/network-event", "usr/share/udhcpc/",
    "usr/share/zcip/", "etc/profile.d/", "etc/service/", "etc/sv/", "etc/runit/", "etc/systemd/",
    "lib/systemd/system/", "usr/lib/systemd/system/", "etc/supervisor", "etc/default/",
    "etc/periodic/", "etc/anacrontab", "etc/smartd_warning.d/", "usr/lib/revival/manual-init/",
)


def production_worker(data):
    # ELF32, little-endian ARM executable without an interpreter or dynamic section.
    if (len(data) < 52 or data[:7] != b"\x7fELF\x01\x01\x01" or
            data[16:20] != b"\x02\x00\x28\x00" or b"SN_CYCLE" in data):
        return False
    offset = int.from_bytes(data[28:32], "little")
    size = int.from_bytes(data[42:44], "little")
    count = int.from_bytes(data[44:46], "little")
    if offset < 52 or size != 32 or offset + size * count > len(data):
        return False
    types = {int.from_bytes(data[i:i+4], "little") for i in range(offset, offset + size * count, size)}
    return 1 in types and not types.intersection({2, 3})


def audit(root, required_overlays=(), native_pin=None):
    errors = []

    def fail(path, reason):
        errors.append(f"/{path}: {reason}")

    def entries(path):
        source = root / path
        if source.is_symlink() or not source.is_file():
            fail(path, "expected a regular file")
            return
        for line, text in enumerate(source.read_text().splitlines(), 1):
            if text.strip() and not text.lstrip().startswith("#"):
                yield f"{path}:{line}", text.strip()

    def service_target(path, sourced=False):
        source = root / path
        if source.is_symlink():
            link = os.readlink(source)
            source = root / link.lstrip("/") if link.startswith("/") else source.parent / link
        # Absolute target links refer to the image, never the build host.
        if (not source.resolve().is_relative_to(root) or not source.is_file()
                or (not sourced and not source.stat().st_mode & 0o111)):
            fail(path, "missing, escaping or non-executable service target")

    def walk_error(exc):
        raise exc

    files = set()
    optional_files = HOOKS.keys() | SOURCED.keys() | RULES.keys()
    for parent, directories, names in os.walk(root, onerror=walk_error):
        relative = Path(parent).relative_to(root)
        files.update(str(relative / name) for name in names)
        for name in directories:
            target = Path(parent) / name
            path = str(target.relative_to(root))
            if target.is_symlink() or path in optional_files or path == NATIVE:
                files.add(path)

    # A linked hook directory would hide its contents from the walk.
    parents = {str(parent) for path in optional_files for parent in Path(path).parents}
    for path in sorted(files & parents):
        fail(path, "expected a real hook directory inside the image")
    if (files & {"etc/revival/network-event", "etc/revival/network-event-lan"}
            and "etc/revival/network-common" not in files):
        fail("etc/revival/network-common", "missing shell functions sourced by network event hook")

    if "etc/revival/network-event" in files and "etc/revival/network-carrier" not in files:
        fail("etc/revival/network-carrier", "missing shell functions sourced by network supervisor")

    # Only the S53 profile carries the boot-only recovery hook. Do not
    # allow the old dispatcher to pass the audit on a composed image.
    dispatch = DISPATCH.copy()
    if NATIVE in files or native_pin is not None:
        # A separate build may provide its pre-installation receipt. A release
        # audit without overrides always checks the independently reviewed pin.
        dispatch.update(NATIVE_DISPATCH)
        dispatch[NATIVE] = NATIVE_SHA256 if native_pin is None else native_pin
        for path in (NATIVE, *NATIVE_DISPATCH):
            if path not in files:
                fail(path, "incomplete native supervisor profile")
        worker = root / NATIVE
        if (NATIVE in files and not worker.is_symlink() and worker.is_file()
                and not production_worker(worker.read_bytes())):
            fail(NATIVE, "expected production static ARM supervisor")
    s53 = "etc/init.d/S53revival-rtorrent"
    if s53 in files:
        dispatch["etc/init.d/rcS"] = "c202d087452aa5b47cf63732bd68257e89c74d440aa944b1a0e26026c60a17ce"
        if not (root / s53).is_symlink() or os.readlink(root / s53) != "/usr/sbin/revival-rtorrent":
            fail(s53, "unexpected recipient of the boot-only recovery flag")
    for path, digest in dispatch.items():
        if path not in files and path not in {"etc/init.d/rcS", "etc/init.d/rcK"}:
            continue
        target = root / path
        if (path not in files or target.is_symlink() or not target.is_file()
                or sha256(target.read_bytes()).hexdigest() != digest):
            fail(path, "missing or changed launch dispatcher")
        else:
            service_target(path)
    init = root / "sbin/init"
    if not init.is_symlink() or os.readlink(init) != "../bin/busybox":
        fail("sbin/init", "expected BusyBox init")
    else:
        service_target("sbin/init")

    boot, optional = [], set()
    for location, line in entries("etc/inittab"):
        if line in OPTIONAL_BOOT and line not in optional:
            optional.add(line)
            print(location, OPTIONAL_BOOT[line])
        elif line in BOOT:
            boot.append(line)
        else:
            fail(location, "unreviewed BusyBox action outside rcS/rcK")
    if boot != BOOT:
        fail("etc/inittab", "missing, duplicate or reordered init action")

    aliases = set()
    for path in files & {"usr/share/revival-observer/lighttpd.conf", "usr/share/revival-observer/lighttpd-web.conf"}:
        for location, line in entries(path):
            if line.startswith("alias.url"):
                match = re.fullmatch(r'alias.url = \("[^"]+" => "/(usr/libexec/revival-observer/[\w-]+\.cgi)"\)', line)
                if match:
                    aliases.add(match[1])
                else:
                    fail(location, "alias outside observer CGI dispatch")
            elif (line.startswith(("include", "fastcgi.", "scgi."))
                  or (line.startswith("cgi.assign") and line != 'cgi.assign = (".cgi" => "")')):
                fail(location, "unreviewed lighttpd execution path")

    for path in sorted(aliases - files):
        # The observer-only profile omits the admin CGI set, and the aMule
        # gateway needs the optional curl sysroot even in admin images.
        if (("usr/share/revival-observer/lighttpd-web.conf" not in files
             and not path.endswith("/telemetry.cgi")) or path.endswith("/amule-gateway.cgi")):
            print(path, "optional CGI absent")
        else:
            fail(path, "observer CGI alias has no target")

    ticks = set()
    targets = {line: line.split()[5][1:] for line in TICKS}
    for path in sorted(files):
        if path in DISPATCH and path != "etc/init.d/S50crond":
            continue
        if re.fullmatch(r"(etc/init[.]d|usr/lib/revival/manual-init)/S[0-9]{2}[\w.+-]+", path):
            service_target(path, sourced=path.endswith(".sh"))
            owner = "rcS/rcK" if path.startswith("etc/") else "parked, manual only"
            print(path, owner, "ordinary inheritance")
        elif path == CRONTAB:
            for location, line in entries(path):
                if line not in TICKS or line in ticks:
                    fail(location, "unreviewed or duplicate cron action")
                else:
                    ticks.add(line)
                    service_target(targets[line])
                    print(location, TICKS[line][0])
        elif path == "etc/network/interfaces":
            for location, line in entries(path):
                if line not in {"auto lo", "iface lo inet loopback", "auto eth0", "iface eth0 inet dhcp",
                                "pre-up /etc/network/nfs_check", "wait-delay 15", "hostname $(hostname)"}:
                    fail(location, "unreviewed ifup/down action")
        elif path in optional_files:
            # os.walk never follows directory symlinks. The installers place
            # regular files at these paths, so do not follow leaf links either.
            target = root / path
            if target.is_symlink() or not target.is_file():
                fail(path, "expected a regular file inside the image")
            elif path in SOURCED:
                if sha256(target.read_bytes()).hexdigest() != SOURCED[path]:
                    fail(path, "changed sourced shell configuration")
                else:
                    print(path, "reviewed shell configuration")
            elif path in HOOKS:
                service_target(path)
                print(path, HOOKS[path])
            else:
                print(path, RULES[path])
        elif path.endswith(".cgi"):
            if path not in aliases:
                fail(path, "outside observer CGI dispatch")
            else:
                service_target(path)
                print(path, "ordinary observer child")
        elif (path + "/").startswith(ALTERNATE) or re.match(r"etc/rc\d\.d/", path + "/"):
            fail(path, "outside standard service dispatch and reviewed hooks")
    for line, (_, service, overlay) in TICKS.items():
        installed = targets[line] in files or f"etc/init.d/{service}" in files
        if line not in ticks and (installed or overlay in required_overlays):
            fail(CRONTAB, f"missing required cron action: {line}")
    if ticks and "etc/init.d/S50crond" not in files:
        fail(CRONTAB, "jobs present without BusyBox crond")
    if "etc/init.d/S58revival-supervise" in files:
        service_target("usr/sbin/revival-supervise")
        print("usr/sbin/revival-supervise", "guarded recovery, ordinary inheritance")
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--native-supervisor-sha256",
                        help="require the native profile with this independent build digest")
    parser.add_argument("--require-overlay", action="append", choices=("storage", "media"), default=[],
                        help="require this overlay's cron jobs even if the entire overlay is absent (repeatable)")
    args = parser.parse_args()
    raise SystemExit(audit(args.root.resolve(strict=True), args.require_overlay, args.native_supervisor_sha256))
