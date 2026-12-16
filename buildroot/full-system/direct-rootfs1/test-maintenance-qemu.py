#!/usr/bin/env python3
"""Exercise the RootFS1 update latch on disposable ARM926 USB disk images."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

import pexpect

from pack import UPDATE_DIRECTORY, UPDATE_RUNTIME


HERE = Path(__file__).resolve().parent
DISK = runpy.run_path(str(HERE.parent / "test-release-qemu.py"))
CHECK = runpy.run_path(str(HERE.parent / "usb-release-update.py"))
ROOT_UUID = "758e9f09-9779-4cc7-98e9-b163e531a6ef"
STATE_UUID = "2621a091-1a73-4088-a520-3474efdb928e"
MIB = 1024**2


def command(argv, **kwargs):
    return subprocess.run(argv, check=True, **kwargs)


def text(path, content, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(mode)
    return path


def filesystem(path, size, uuid, content):
    with path.open("xb") as stream:
        stream.truncate(size)
    command(["mke2fs", "-q", "-F", "-t", "ext4", "-U", uuid, "-E", "root_owner=0:0",
             "-d", content, path])
    if uuid == STATE_UUID:
        edits = ["set_inode_field / mode 040700"]
        for entry in content.rglob("*"):
            name = "/" + str(entry.relative_to(content))
            edits.extend(f"set_inode_field {name} {field} 0" for field in ("uid", "gid"))
        command(["debugfs", "-w", "-f", "/dev/stdin", path], input="\n".join(edits) + "\n", text=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def archive(args, work, key):
    init = text(work / "init", """#!/bin/busybox sh
export PATH=/bin:/sbin
bb=/bin/busybox
"$bb" mount -t proc -o ro,nosuid,nodev,noexec proc /proc
"$bb" mount -t sysfs -o ro,nosuid,nodev,noexec sysfs /sys
"$bb" mount -t devtmpfs -o ro,nosuid,noexec devtmpfs /dev
. /sbin/revival-usb-root
. /sbin/revival-usb-maintenance-state
( while [ ! -f /run/revival-usb-maintenance ]; do "$bb" sleep 1; done
  printf 'FIXTURE_RESCUE_SHELL\\n'; "$bb" sh -i ) </dev/console >/dev/console 2>&1 &
"$bb" sleep 7200 &
: >/run/revival-usb-root.request
revival_usb_root "$!"
""", 0o755)
    modules = text(work / "fixture-modules", "#!/bin/busybox sh\nexit 0\n", 0o755)
    roots = text(work / "root-uuid", ROOT_UUID + "\n")
    states = text(work / "state-uuid", STATE_UUID + "\n")
    directories = ("bin", "sbin", "proc", "sys", "dev", "tmp", "run", "etc", "etc/revival", "newroot",
                   "state-maintenance", "usr", "usr/lib", "usr/lib/revival", UPDATE_DIRECTORY)
    entries = [f"dir /{name} 0755 0 0" for name in directories]
    entries += ["nod /dev/console 0600 0 0 c 5 1", "nod /dev/null 0666 0 0 c 1 3",
                f"file /init {init} 0755 0 0", f"file /bin/busybox {args.busybox} 0755 0 0",
                f"file /sbin/revival-usb-root {HERE / 'usb-root'} 0755 0 0",
                f"file /sbin/revival-modules {modules} 0755 0 0",
                f"file /sbin/revival-usb-maintenance-state {HERE / 'maintenance-state'} 0644 0 0",
                f"file /sbin/revival-usb-maintenance {HERE / 'maintenance-worker'} 0755 0 0",
                f"file /etc/revival/usb-root-uuid {roots} 0644 0 0",
                f"file /etc/revival/usb-state-uuid {states} 0644 0 0",
                f"file /{UPDATE_DIRECTORY}/release-key.pem {key} 0644 0 0"]
    entries += [f"file /{UPDATE_DIRECTORY}/{name} {args.runtime / name} 0755 0 0" for name in UPDATE_RUNTIME]
    spec = text(work / "initramfs.spec", "\n".join(entries) + "\n")
    with gzip.open(work / "initramfs.gz", "wb", compresslevel=1) as output:
        with subprocess.Popen([args.gen_init_cpio, spec], stdout=subprocess.PIPE) as cpio:
            shutil.copyfileobj(cpio.stdout, output)
            assert cpio.wait() == 0
    return work / "initramfs.gz"


def fixtures(args, work):
    old, new = (work / f"{role}.ext4" for role in ("rollback", "candidate"))
    seed = work / "root"
    (seed / "dev").mkdir(parents=True)
    (seed / "bin").mkdir()
    shutil.copy2(args.busybox, seed / "bin/busybox")
    text(seed / f"lib/modules/{args.kernel_release}/modules.dep", "fixture\n")
    for role, image in (("rollback", old), ("candidate", new)):
        check_trial = ('test ! -e /dev/.revival-usb-maintenance-trial' if role == "rollback" else '''
IFS= read -r trial </dev/.revival-usb-maintenance-trial || exit 1
/bin/busybox mount -t proc proc /proc || exit 1
test "$trial" = "$(/bin/busybox cat /proc/sys/kernel/random/boot_id)" || exit 1
printf 'FIXTURE_TRIAL %s\\n' "$trial"
''')
        (seed / "proc").mkdir(exist_ok=True)
        text(seed / "sbin/init", f"""#!/bin/busybox sh
test "$(/bin/busybox cat /dev/.revival-usb-maintenance-supported)" = revival-system-update-v1 || exit 1
if test -f /dev/.revival-usb-maintenance-images; then
    printf 'FIXTURE_IMAGES %s\\n' "$(/bin/busybox cat /dev/.revival-usb-maintenance-images)"
fi
{check_trial}
printf 'FIXTURE_SWITCHED {role}\\n'
exec /bin/busybox sleep 7200
""", 0o755)
        filesystem(image, 128 * MIB, ROOT_UUID, seed)
    state = work / "state.ext4"
    state_dir = work / "state"
    state_dir.mkdir(mode=0o700)
    disk = work / "base.raw"
    filesystem(state, 256 * MIB, STATE_UUID, state_dir)
    DISK["make_disk"](old, state, disk)
    with CHECK["regular"](disk) as stream:
        layout = CHECK["layout"](stream)
    bundle = state_dir / "system-update/bundle"
    bundle.mkdir(parents=True, mode=0o700)
    bundle.parent.chmod(0o700)
    for image in (old, new):
        with image.open("rb") as source, gzip.open(bundle / (image.name + ".gz"), "wb", compresslevel=1) as target:
            shutil.copyfileobj(source, target)
        (bundle / (image.name + ".gz")).chmod(0o600)
    key, public = work / "signing.key", work / "trusted.pem"
    command(["openssl", "genpkey", "-algorithm", "ED25519", "-out", key])
    command(["openssl", "pkey", "-in", key, "-pubout", "-out", public])
    images = {"candidate": digest(new), "rollback": digest(old)}
    manifest = text(bundle / "release.json", json.dumps({"format": 1, "platform": CHECK["PLATFORM"],
                    "kernel_release": args.kernel_release, "root_uuid": ROOT_UUID,
                    "state_uuid": STATE_UUID, "layout": layout, "images": images}))
    signature = bundle / "release.sig"
    command(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", key, "-in", manifest, "-out", signature])
    signature.chmod(0o600)
    return archive(args, work, public), disk, layout, images, state_dir


def boot(args, ramdisk, disk, log, first, final=None):
    argv = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
            "-monitor", "none", "-audio", "none", "-nic", "none", "-kernel", str(args.kernel),
            "-dtb", str(args.dtb), "-initrd", str(ramdisk), "-append", "console=ttyAMA0 rdinit=/init rootfstype=ramfs panic=-1",
            "-device", "usb-ehci,id=usb", "-device", "usb-storage,bus=usb.0,drive=drive",
            "-drive", f"file={disk},format=raw,if=none,id=drive"]
    guest = pexpect.spawn(str(args.qemu), argv, encoding="utf-8", codec_errors="replace", timeout=210)
    guest.logfile_read = log
    try:
        if first == "FIXTURE_SWITCHED rollback":
            assert guest.expect_exact([first, "FIXTURE_IMAGES"]) == 0
        else:
            guest.expect_exact(first)
        if final == "manual-rollback":
            guest.expect_exact("# ")
            guest.sendline("/sbin/revival-usb-maintenance rollback")
            guest.expect_exact("REVIVAL_USB_MAINTENANCE rolled-back")
            guest.expect_exact("# ")
            guest.sendline(": >/run/revival-usb-root.request")
            guest.expect_exact("FIXTURE_IMAGES rollback " + args.receipt)
            guest.expect_exact("FIXTURE_SWITCHED rollback")
        elif final == "trial":
            guest.expect_exact("FIXTURE_IMAGES install " + args.receipt)
            guest.expect(r"FIXTURE_TRIAL ([0-9a-f-]{36})\r*\n")
            generation = guest.match[1]
            guest.expect_exact("FIXTURE_SWITCHED candidate")
            return generation
        elif final:
            if final == "FIXTURE_SWITCHED rollback":
                guest.expect_exact("FIXTURE_IMAGES rollback " + args.receipt)
            guest.expect_exact(final)
    finally:
        guest.close(force=True)


def volumes(disk, layout, work):
    state = work / "readback.ext4"
    with disk.open("rb") as source, state.open("wb") as target:
        source.seek(layout["p2"]["offset"])
        remainder = layout["p2"]["bytes"]
        while remainder:
            data = source.read(min(remainder, MIB))
            assert data
            target.write(data)
            remainder -= len(data)
    with CHECK["regular"](disk) as source:
        root_hash = CHECK["digest"](source, layout["p1"]["offset"], layout["p1"]["bytes"])
    return root_hash, state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "kernel", "dtb", "gen-init-cpio", "busybox", "runtime", "log"):
        parser.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--kernel-release", required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-maintenance-") as temporary, args.log.open("w") as log:
        work = Path(temporary)
        ramdisk, disk, layout, images, state_dir = fixtures(args, work)
        args.receipt = f"{args.kernel_release} {images['candidate']} {images['rollback']}"
        before = digest(disk)
        boot(args, ramdisk, disk, log, "FIXTURE_SWITCHED rollback")
        assert digest(disk) == before
        print("PASS normal root handoff and capability marker, disk unchanged", flush=True)

        def place_state(marker=None, dirty=False):
            for name in ("request", "held"):
                (state_dir / "system-update" / name).unlink(missing_ok=True)
            if marker:
                text(state_dir / "system-update" / marker, "revival-system-update-v1\n")
            state = work / "next.ext4"
            filesystem(state, 256 * MIB, STATE_UUID, state_dir)
            if dirty:
                command(["debugfs", "-w", "-R", "set_super_value state 2", state],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with state.open("rb") as source, disk.open("r+b") as target:
                target.seek(layout["p2"]["offset"])
                shutil.copyfileobj(source, target)
            state.unlink()

        def assert_updated(role, result):
            root_hash, state = volumes(disk, layout, work)
            assert root_hash == images[role]
            cat = command(["debugfs", "-R", "cat /system-update/result", state], text=True, capture_output=True)
            assert cat.stdout == result + "\n", cat
            for name in ("trial", "held"):
                record = command(["debugfs", "-R", f"stat /system-update/{name}", state], text=True, capture_output=True)
                assert "File not found" in record.stderr, record

        place_state(dirty=True)
        before = digest(disk)
        boot(args, ramdisk, disk, log, "FIXTURE_SWITCHED rollback")
        assert digest(disk) == before
        place_state("held", dirty=True)
        before = digest(disk)
        boot(args, ramdisk, disk, log, "REVIVAL_USB_MAINTENANCE blocked held-state-dirty",
             "REVIVAL_USB_ROOT_RESCUE retained")
        assert digest(disk) == before
        print("PASS dirty p2 without latch defers to normal boot; dirty held p2 stays in rescue", flush=True)

        place_state("request")
        trial = boot(args, ramdisk, disk, log, "REVIVAL_USB_MAINTENANCE awaiting-boot-confirmation", "trial")
        root_hash, state = volumes(disk, layout, work)
        assert root_hash == images["candidate"]
        for name, value in (("trial", trial), ("held", "revival-system-update-v1")):
            record = command(["debugfs", "-R", f"cat /system-update/{name}", state], text=True, capture_output=True)
            assert record.stdout == value + "\n", record
        held_digest = digest(disk)
        boot(args, ramdisk, disk, log, "REVIVAL_USB_MAINTENANCE retained held", "FIXTURE_RESCUE_SHELL")
        assert digest(disk) == held_digest
        print("PASS signed install and same-boot trial; reset before confirmation retains rescue", flush=True)

        with disk.open("r+b") as stream:
            stream.seek(layout["p1"]["offset"] + 1024)
            stream.write(b"\0" * 1024)
        held_digest = digest(disk)
        boot(args, ramdisk, disk, log, "REVIVAL_USB_MAINTENANCE retained held", "FIXTURE_RESCUE_SHELL")
        assert digest(disk) == held_digest
        boot(args, ramdisk, disk, log, "REVIVAL_USB_MAINTENANCE retained held", "manual-rollback")
        assert_updated("rollback", "rolled-back")
        print("PASS interrupted p1 retains latch across boot; explicit signed rollback then handoff", flush=True)

        with (state_dir / "system-update/bundle/candidate.ext4.gz").open("r+b") as compressed:
            compressed.write(b"corrupt")
        place_state("request")
        boot(args, ramdisk, disk, log, "REVIVAL_USB_MAINTENANCE attempting-rollback", "FIXTURE_SWITCHED rollback")
        assert_updated("rollback", "rolled-back")
        print("PASS failed candidate staging drains p2 mount and falls back to signed rollback", flush=True)


if __name__ == "__main__":
    main()
