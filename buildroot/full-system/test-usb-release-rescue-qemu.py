#!/usr/bin/env python3
"""Exercise the native p1 updater on files attached as virtual USB in ARM926."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import socket
import subprocess
import tempfile

import pexpect


HERE = Path(__file__).resolve().parent
CHECK = runpy.run_path(str(HERE / "usb-release-update.py"))
DISK = runpy.run_path(str(HERE / "test-release-qemu.py"))
SWU = runpy.run_path(str(HERE / "swupdate/make-system-bundle.py"))
ROOT_UUID = "758e9f09-9779-4cc7-98e9-b163e531a6ef"
STATE_UUID = "2621a091-1a73-4088-a520-3474efdb928e"
MIB = 1024**2


def command(argv, **kwargs):
    return subprocess.run(argv, check=True, **kwargs)


def filesystem(path, bytes_, uuid, content=None, label=None):
    with path.open("xb") as stream:
        stream.truncate(bytes_)
    args = ["mke2fs", "-q", "-F", "-t", "ext4", "-U", uuid, "-E", "lazy_itable_init=0,lazy_journal_init=0"]
    if label:
        args += ["-L", label]
    if content:
        command(["chmod", "-R", "go-w", content])
        command(["fakeroot", "--", "sh", "-ec", 'chown -R 0:0 "$1"; shift; exec "$@"', "stage",
                 content, *args, "-d", content, path])
    else:
        command([*args, path])


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def superblock_uuid(image):
    return subprocess.check_output(
        ["blkid", "-p", "-s", "UUID", "-o", "value", image], text=True
    ).strip()


def stage(args, work):
    bundle = work / "bundle"
    bundle.mkdir()
    root = work / "seed"
    root.mkdir()
    for binary in ("bin/busybox", "lib/ld-linux.so.3", "lib/libc.so.6", "lib/libresolv.so.2",
                   "usr/lib/libtirpc.so.3"):
        destination = root / binary
        destination.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy2(args.installed_root / binary, destination)
    for name in ("trust", "untrusted"):
        private, public = work / f"{name}.key", work / f"{name}.pub"
        command(["openssl", "genpkey", "-algorithm", "ED25519", "-out", private])
        command(["openssl", "pkey", "-in", private, "-pubout", "-out", public])
    if args.swupdate_runtime:
        for name in ("rsa", "untrusted-rsa"):
            key = work / f"{name}.key"
            command(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", key],
                    capture_output=True)
            command(["openssl", "pkey", "-in", key, "-pubout", "-out", root / f"{name}.pub"])
        shutil.copyfile(work / "trust.pub", root / "trust.pub")
        for name in ("proc", "sys", "dev", "run", "tmp", "state", "etc/revival", "usr/libexec/revival/swupdate/lib"):
            (root / name).mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.tool, root / "usb-release-rescue")
        for library in ("libatomic.so.1", "libgcc_s.so.1", "libm.so.6"):
            source = args.installed_root / f"lib/{library}"
            shutil.copy2(source, root / f"lib/{library}")
        for library in ("libcrypto.so.3", "libz.so.1"):
            shutil.copy2(args.runtime / library, root / f"usr/lib/{library}")
        prefix = root / "usr/libexec/revival/swupdate"
        shutil.copy2(args.swupdate_runtime / "bin/swupdate", prefix / "swupdate")
        for library in (args.swupdate_runtime / "lib").iterdir():
            shutil.copy2(library, prefix / "lib" / library.name)
        shutil.copyfile(HERE / "apps/app-swupdate.cfg", root / "etc/revival/app-swupdate.cfg")
    root_uuid = ROOT_UUID
    state_uuid = STATE_UUID
    if args.incumbent_image:
        for role, source in (("rollback", args.incumbent_image), ("candidate", args.candidate_image)):
            shutil.copyfile(source, bundle / f"{role}.ext4")
        root_uuid = superblock_uuid(args.incumbent_image)
        if superblock_uuid(args.candidate_image) != root_uuid:
            raise ValueError("The candidate changes the root UUID")
        state_uuid = subprocess.check_output(
            ["debugfs", "-R", "cat /etc/revival/state-uuid", args.incumbent_image],
            stderr=subprocess.DEVNULL, text=True,
        ).strip()
    else:
        (root / "marker").write_text("rollback fixture\n")
        filesystem(bundle / "rollback.ext4", 128 * MIB, root_uuid, root)
        (root / "marker").write_text("candidate fixture\n")
        filesystem(bundle / "candidate.ext4", 128 * MIB, root_uuid, root, label="revival-smb-v2")
    state = work / "state.ext4"
    state_tree = work / "state"
    if args.state_fixture:
        shutil.copytree(args.state_fixture, state_tree, symlinks=True)
    else:
        state_tree.mkdir()
    (state_tree / "marker").write_text("configuration must remain identical\n")
    filesystem(state, 256 * MIB, state_uuid, state_tree)
    disk = work / "system.raw"
    DISK["make_disk"](bundle / "rollback.ext4", state, disk)
    with CHECK["regular"](disk) as stream:
        layout = CHECK["layout"](stream)
    images = {role: digest(bundle / f"{role}.ext4") for role in ("candidate", "rollback")}
    manifest = bundle / "release.json"
    manifest.write_text(json.dumps({"format": 1, "platform": CHECK["PLATFORM"],
                                    "kernel_release": args.kernel_release, "root_uuid": root_uuid,
                                    "state_uuid": state_uuid, "layout": layout, "images": images}))
    command(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", work / "trust.key",
             "-in", manifest, "-out", bundle / "release.sig"])

    system_update = state_tree / "system-update"
    compressed = system_update / "bundle"
    compressed.mkdir(parents=True, mode=0o700)
    shutil.copyfile(manifest, compressed / "release.json")
    shutil.copyfile(bundle / "release.sig", compressed / "release.sig")
    for role in images:
        with (bundle / f"{role}.ext4").open("rb") as source, \
             gzip.open(compressed / f"{role}.ext4.gz", "wb", compresslevel=1) as output:
            shutil.copyfileobj(source, output)
    if not args.incumbent_image:
        wrong = system_update / "bad"
        wrong.mkdir(mode=0o700)
        for path in compressed.iterdir():
            shutil.copyfile(path, wrong / path.name)
        # Appending trailing bytes must be rejected even when the inflated SHA matches.
        with (wrong / "candidate.ext4.gz").open("ab") as output:
            output.write(b"unexpected bytes")
    if args.swupdate_runtime:
        SWU["build"](bundle, work / "trust.pub", work / "rsa.key", system_update / "input.swu")
        (system_update / "prepare").mkdir(mode=0o700)
    state.unlink()
    filesystem(state, 256 * MIB, state_uuid, state_tree)
    with disk.open("r+b") as destination, state.open("rb") as source:
        destination.seek(layout["p2"]["offset"])
        shutil.copyfileobj(source, destination)

    init = work / "init"
    init.write_text("""#!/bin/busybox sh
/bin/busybox mount -t proc -o ro,nosuid,nodev,noexec proc /proc
/bin/busybox mount -t sysfs -o ro,nosuid,nodev,noexec sysfs /sys
/bin/busybox mount -t devtmpfs -o ro,nosuid,noexec devtmpfs /dev
exec /bin/busybox sh -i
""")
    config = work / "usb-root-uuid"
    config.write_text(root_uuid + "\n")
    listing = [f"dir /{name} 0755 0 0" for name in ("bin", "lib", "proc", "sys", "dev", "tmp", "newroot", "bundle", "etc", "etc/revival")]
    listing += ["dir /staged 0700 0 0", "dir /state 0700 0 0"]
    listing += [f"file /init {init} 0755 0 0",
                f"file /etc/revival/usb-root-uuid {config} 0644 0 0",
                "nod /dev/console 0600 0 0 c 5 1", "nod /dev/null 0666 0 0 c 1 3"]
    listing.append(f"file /bin/busybox {args.busybox} 0755 0 0")
    for library in ("ld-linux.so.3", "libc.so.6", "libcrypto.so.3", "libatomic.so.1", "libgcc_s.so.1", "libz.so.1"):
        listing.append(f"file /lib/{library} {args.runtime / library} 0755 0 0")
    for name in ("release.json", "release.sig"):
        listing.append(f"file /bundle/{name} {bundle / name} 0600 0 0")
    for name in ("trust", "untrusted"):
        listing.append(f"file /{name}.pub {work / f'{name}.pub'} 0600 0 0")
    archives = {}
    for role in images:
        payload = f"{role}.ext4"
        specification = work / f"{role}.list"
        mode = "0600" if role == "candidate" and not args.incumbent_image else "0700"
        entries = [*listing, f"file /tmp/usb-release-rescue {args.tool} {mode} 0 0"]
        if not args.incumbent_image:
            entries.append(f"file /bundle/{payload} {bundle / payload} 0600 0 0")
        specification.write_text("\n".join(entries) + "\n")
        archive = work / f"{role}.cpio.gz"
        with gzip.open(archive, "wb", compresslevel=1) as output:
            with subprocess.Popen([args.gen_init_cpio, specification], stdout=subprocess.PIPE) as cpio:
                shutil.copyfileobj(cpio.stdout, output)
                assert cpio.wait() == 0
        archives[role] = archive
    return archives, disk, layout, images


def usb_hotplug(sock, drive):
    def exchange(stream, message):
        stream.write(json.dumps(message).encode() + b"\n")
        stream.flush()
        while True:
            response = json.loads(stream.readline())
            if "return" in response or "error" in response:
                assert "return" in response, response
                return

    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(15)
        connection.connect(str(sock))
        with connection.makefile("rwb") as stream:
            assert "QMP" in json.loads(stream.readline())
            exchange(stream, {"execute": "qmp_capabilities"})
            exchange(stream, {"execute": "device_add", "arguments": {
                "driver": "usb-storage", "bus": "usb.0", "drive": drive, "id": "test-stick"}})


def boot(args, archive, disk, sock, log, rollback, prepare=False):
    argv = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
            "-monitor", "none", "-audio", "none", "-nic", "none", "-kernel", str(args.kernel),
            "-dtb", str(args.dtb), "-initrd", str(archive), "-append", "console=ttyAMA0 rdinit=/init rootfstype=ramfs panic=-1",
            "-qmp", f"unix:{sock},server=on,wait=off", "-device", f"{args.usb_controller},id=usb",
            "-drive", f"file={disk},format=raw,if=none,id=target"]
    guest = pexpect.spawn(str(args.qemu), argv, encoding="utf-8", codec_errors="replace", timeout=60)
    guest.logfile_read = log
    tool = "/tmp/usb-release-rescue"

    def shell(text):
        guest.sendline(text + "; printf '\\nRESCUE_STATUS_%d\\n' $?")
        guest.expect(r"\r*\nRESCUE_STATUS_(\d+)\r*\n", timeout=120)
        output = guest.before
        assert guest.match[1] == "0", (text, output)
        guest.expect_exact("# ")
        return output

    try:
        guest.expect_exact("# ")
        shell("test ! -e /sys/class/block/sda && test ! -e /proc/mdstat")
        usb_hotplug(sock, "target")
        shell("for i in 1 2 3 4 5; do test -e /sys/class/block/sda2 && break; /bin/busybox sleep 1; done && test -e /sys/class/block/sda2")
        shell("test ! -e /dev/sda && test ! -e /dev/sda1 && test ! -e /dev/sda2")
        if prepare:
            shell('for path in sda1 sda2; do IFS=: read -r major minor </sys/class/block/$path/dev && '
                  '/bin/busybox mknod /tmp/$path b "$major" "$minor" || break; done && '
                  '/bin/busybox mount -t ext4 -o ro,noload,nosuid,nodev /tmp/sda1 /newroot && '
                  '/bin/busybox mount -t ext4 -o rw,nosuid,nodev,noexec /tmp/sda2 /newroot/state')
            shell('for path in proc sys dev; do /bin/busybox mount --bind /$path /newroot/$path || break; done && '
                  '/bin/busybox mount -t tmpfs -o mode=0755 tmpfs /newroot/tmp && '
                  '/bin/busybox mount -t tmpfs -o mode=0755 tmpfs /newroot/run')
            change_root = "/newroot/lib/ld-linux.so.3 --inhibit-cache --library-path /newroot/lib:/newroot/usr/lib /newroot/bin/busybox chroot /newroot"
            staging = "/state/system-update/prepare"
            inputs = f"/usb-release-rescue prepare /state/system-update/input.swu {staging}"
            assert "RSA signature failed" in shell(f"! {change_root} {inputs} /untrusted-rsa.pub /trust.pub")
            for operation in (f"{inputs} /rsa.pub /trust.pub", f"/usb-release-rescue preflight {staging} /trust.pub"):
                result = shell(f"{change_root} {operation}")
                assert "signed system manifest" in result and "REVIVAL_SAMBA_FORMATS 2 1" in result, result
                assert args.receipt in result, result
            shell("/bin/busybox umount /newroot/state && /bin/busybox umount /newroot/run && "
                  "/bin/busybox umount /newroot/tmp && /bin/busybox umount /newroot/dev && "
                  "/bin/busybox umount /newroot/sys && /bin/busybox umount /newroot/proc && /bin/busybox umount /newroot")
            return
        if rollback and not args.incumbent_image:
            shell("/bin/busybox rm /bundle/rollback.ext4")
        if not rollback and not args.incumbent_image:
            shell('IFS=: read -r major minor </sys/class/block/sda1/dev && '
                  '/bin/busybox mknod /tmp/test-p1 b "$major" "$minor"')
            shell("/bin/busybox mount -t ext4 -o ro,noload,nosuid,nodev /tmp/test-p1 /newroot")
            launcher = "/newroot/lib/ld-linux.so.3 --inhibit-cache --library-path /newroot/lib:/newroot/usr/lib /newroot/bin/busybox"
            shell(f"test ! -x {tool} && {launcher} mkdir -m 700 /tmp/stage && {launcher} chmod 700 {tool}")
            assert "in use" in shell(f"! {tool} install /bundle /trust.pub")
            shell("/bin/busybox umount /newroot && /bin/busybox rm /tmp/test-p1")
            assert "signature" in shell(f"! {tool} check /bundle /untrusted.pub")
            shell("/bin/busybox rm /bundle/candidate.ext4")
        shell('IFS=: read -r major minor </sys/class/block/sda2/dev && '
              '/bin/busybox mknod /tmp/test-p2 b "$major" "$minor" && '
              '/bin/busybox mount -t ext4 -o ro,noload,nosuid,nodev,noexec /tmp/test-p2 /state')
        role = "rollback" if rollback else "install"
        if not rollback and not args.incumbent_image:
            assert "signed manifest" in shell(f"! {tool} stage install /state/system-update/bad /staged /trust.pub")
            shell("test ! -e /staged/candidate.ext4 && test ! -e /staged/release.json")
        assert "staged in RAM" in shell(f"{tool} stage {role} /state/system-update/bundle /staged /trust.pub")
        assert "in use" in shell(f"! {tool} {role} /staged /trust.pub")
        shell("/bin/busybox umount /state && /bin/busybox rm /tmp/test-p2")
        if not rollback:
            shell(f"{tool} check /staged /trust.pub")
        result = shell(f"{tool} {role} /staged /trust.pub")
        assert "PASS p1 readback" in result and args.receipt in result, result
        shell("test ! -e /dev/sda1 && test ! -e /dev/sda2 && test ! -e /proc/mdstat")
    finally:
        guest.close(force=True)
        sock.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "kernel", "dtb", "gen-init-cpio", "busybox", "installed-root", "tool", "runtime", "log"):
        parser.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--kernel-release", required=True)
    parser.add_argument("--swupdate-runtime", type=lambda s: Path(s).resolve())
    parser.add_argument("--incumbent-image", type=lambda s: Path(s).resolve())
    parser.add_argument("--candidate-image", type=lambda s: Path(s).resolve())
    parser.add_argument("--state-fixture", type=lambda s: Path(s).resolve())
    parser.add_argument("--usb-controller", choices=("usb-ehci", "pci-ohci"), default="usb-ehci")
    args = parser.parse_args()
    if bool(args.incumbent_image) != bool(args.candidate_image):
        parser.error("--incumbent-image and --candidate-image must be provided together")
    with tempfile.TemporaryDirectory(prefix="revival-rescue-") as temporary, args.log.open("w") as log:
        work = Path(temporary)
        archives, disk, layout, images = stage(args, work)
        args.receipt = f"REVIVAL_IMAGES {args.kernel_release} {images['candidate']} {images['rollback']}"
        original = digest(disk)
        p1 = layout["p1"]

        def intervals():
            with CHECK["regular"](disk) as stream:
                return [CHECK["digest"](stream, start, length) for start, length in (
                    (0, p1["offset"]), (p1["offset"], p1["bytes"]),
                    (p1["offset"] + p1["bytes"], layout["bytes"] - p1["offset"] - p1["bytes"]))]

        head, previous, tail = intervals()
        assert previous == images["rollback"]
        if args.swupdate_runtime:
            prepared_disk = work / "prepare.raw"
            command(["cp", "--sparse=always", disk, prepared_disk])
            boot(args, archives["candidate"], prepared_disk, work / "qmp", log, False, prepare=True)
            with CHECK["regular"](prepared_disk) as stream:
                assert CHECK["layout"](stream) == layout
                assert CHECK["digest"](stream, p1["offset"], p1["bytes"]) == previous
        boot(args, archives["candidate"], disk, work / "qmp", log, False)
        assert intervals() == [head, images["candidate"], tail]
        if not args.incumbent_image:
            with disk.open("r+b") as stream:
                stream.seek(p1["offset"] + 1024)
                stream.write(b"\0" * 1024)
        boot(args, archives["rollback"], disk, work / "qmp", log, True)
        assert digest(disk) == original
    if args.incumbent_image:
        print("PASS exact release images installed and rolled back by ARM926 rescue, with identical p2 and GPT")
    else:
        print("PASS rescue RAM, signed compressed p1, mounted-partition refusal, independent readback and interrupted-p1 rollback")
    if args.swupdate_runtime:
        print("PASS SWUpdate prepare and authenticated Samba format of both images with read-only incumbent root")


if __name__ == "__main__":
    main()
