#!/usr/bin/env python3
"""Exercise the pinned Buildroot dispatcher on host and an optional ARM926 guest."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
BR = HERE.parents[1]
AUDIT = HERE / "launch-audit.py"
TREE = HERE.parent / "apps/test-work-tree.c"
SERVICE = "S00orchard"
EXEC = "usr/libexec/revival-work-exec"


def run(*args, **kwargs):
    result = subprocess.run(args, capture_output=True, text=True, timeout=60, **kwargs)
    assert result.returncode == 0, (args, result.stderr[-2000:])
    return result.stdout


def install(path, content, mode=0o755):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(mode)


def verify(output, expected):
    rows = re.findall(r"^(service|child|grandchild|thread) (\d+) (\d+) (-?\d+)$", output, re.M)
    assert len(rows) == 4 * len(expected), output[-2000:]
    for i, value in enumerate(expected):
        tree = rows[i * 4:i * 4 + 4]
        assert [r[0] for r in tree] == ["service", "child", "grandchild", "thread"], tree
        assert tree[1][2] == tree[0][1] and tree[2][2] == tree[1][1] and tree[3][1] == tree[2][1], tree
        assert all(int(r[3]) == value for r in tree), tree


def negative(root):
    def rejected(path, reason="", *options):
        result = subprocess.run([AUDIT, root, *options], capture_output=True, text=True, timeout=10)
        assert result.returncode == 1 and f"/{path}:" in result.stderr and reason in result.stderr, result
        return result.stderr

    # S53 alone can receive the boot-only recovery flag. Neither half of
    # this overlay can be combined with the old dispatcher or a new target.
    init = root / "etc/init.d"
    stock = (init / "rcS").read_bytes()
    hook = init / "S53revival-rtorrent"
    for service in ("revival-rtorrent", "revival-raid-read-write"):
        install(root / "usr/sbin" / service, "#!/bin/sh\nexit 0\n")
    run("sh", HERE.parent / "install-rtorrent-service.sh", root)
    run(AUDIT, root)
    hook.unlink()
    rejected("etc/init.d/rcS")
    hook.symlink_to("/usr/sbin/revival-raid-read-write")
    rejected("etc/init.d/S53revival-rtorrent", "unexpected recipient")
    hook.unlink()
    hook.symlink_to("/usr/sbin/revival-rtorrent")
    (init / "rcS").write_bytes(stock)
    rejected("etc/init.d/rcS")
    hook.unlink()
    run(AUDIT, root)

    for path, action in (
        ("etc/inittab", "::respawn:/usr/sbin/unmanaged"),
        ("etc/init.d/rcS", "/usr/sbin/unmanaged &"),
        ("etc/init.d/local", "/usr/sbin/unmanaged"),
        ("usr/sbin/revival-supervise", "/usr/sbin/unmanaged &"),
        ("etc/cron/crontabs/root", "* * * * * /usr/sbin/unmanaged"),
        ("etc/default/syslogd", "/usr/sbin/unmanaged &"),
        ("etc/default/klogd", "/usr/sbin/unmanaged &"),
        ("etc/revival/network-carrier", "/usr/sbin/unmanaged &"),
        ("etc/revival/network-common", "/usr/sbin/unmanaged &"),
        ("etc/network/if-up.d/extra", "true"),
        ("etc/mdev.conf", ".* 0:0 600 @/usr/sbin/unmanaged"),
        ("usr/libexec/extra.cgi", "true"),
    ):
        target = root / path
        original = target.read_text() if target.exists() else None
        mode = target.stat().st_mode & 0o777 if original is not None else 0o755
        install(target, (original or "") + "\n" + action + "\n", mode)
        rejected(path)
        if original is None:
            target.unlink()
        else:
            target.write_text(original)
    hook = root / "etc/revival/network-event"
    hook.chmod(0o644)
    rejected("etc/revival/network-event", "non-executable")
    hook.chmod(0o755)
    for source in ("etc/revival/network-common", "etc/revival/network-carrier"):
        common = root / source
        contents = common.read_bytes()
        common.unlink()
        rejected(source, "missing shell functions")
        common.write_bytes(contents)
        common.chmod(0o644)
    # Optional hooks can be absent, but cannot be links or directories.
    path = "usr/share/udhcpc/default.script"
    target = root / path
    target.parent.mkdir(parents=True)
    outside = root.parent / "outside"
    install(outside, "#!/bin/sh\nexit 0\n")
    for link in ("missing", os.path.relpath(outside, target.parent)):
        target.symlink_to(link)
        rejected(path, "regular file inside the image")
        target.unlink()
    target.mkdir()
    rejected(path, "regular file inside the image")
    target.rmdir()
    target.parent.rmdir()
    target.parent.symlink_to(os.path.relpath(root.parent, target.parent.parent))
    rejected("usr/share/udhcpc", "real hook directory")
    target.parent.unlink()
    run(AUDIT, root)
    print("PASS bypasses and invalid hooks rejected with paths and reasons")

    # Stage the remaining launch files without needing the ARM compiler and
    # sysroot used by the storage automation and optional Media installers.
    path = "etc/cron/crontabs/root"
    table = root / path
    health = table.read_text()
    table.unlink()
    rejected(path, "missing required cron action")
    run("sh", HERE.parent / "storage-events/install-storage-events.sh", root)
    for source, directory in (
        (HERE.parent / "storage-maintenance/revival-storage-maintenance", "usr/sbin"),
        (HERE.parent / "storage-policy/S46revival-storage-maintenance", "etc/init.d"),
        (BR.parent / "apps/media/revival-media", "usr/sbin"),
        (BR.parent / "apps/media/S54revival-media", "etc/init.d"),
    ):
        install(root / directory / source.name, source.read_text())
    storage = (health + "* * * * * /usr/sbin/revival-storage-events sample\n"
               + "1-59/5 * * * * /usr/sbin/revival-storage-maintenance tick\n")
    media = "*/5 * * * * /usr/sbin/revival-media tick"
    full = storage + media + "\n"
    both = ("--require-overlay", "storage", "--require-overlay", "media")
    install(table, full, 0o600)
    run(AUDIT, root)
    run(AUDIT, root, *both)
    for duty in full.splitlines():
        table.write_text(full.replace(duty + "\n", ""))
        rejected(path, f"missing required cron action: {duty}")
    table.write_text(full + health)
    rejected(path, "duplicate cron action")
    table.write_text("")
    rejected(path, "missing required cron action")
    table.unlink()
    rejected(path, "missing required cron action")
    install(table, storage, 0o600)
    media_init = root / "etc/init.d/S54revival-media"
    media_command = root / "usr/sbin/revival-media"
    for marker in (media_init, media_command):
        contents = marker.read_text()
        marker.unlink()
        rejected(path, f"missing required cron action: {media}")
        install(marker, contents)
    media_init.unlink()
    media_command.unlink()
    run(AUDIT, root)
    run(AUDIT, root, "--require-overlay", "storage")
    rejected(path, f"missing required cron action: {media}", *both)
    # Explicit build requirements survive the loss of all overlay markers.
    table.unlink()
    for service in ("S43revival-storage-health", "S44revival-storage-events", "S46revival-storage-maintenance"):
        (root / "etc/init.d" / service).unlink()
        (root / "usr/sbin" / service[3:]).unlink()
    run(AUDIT, root)
    errors = rejected(path, "missing required cron action", *both)
    for duty in full.splitlines():
        assert f"missing required cron action: {duty}" in errors, errors
    print("PASS required storage and optional Media cron actions checked")


def host(tmp, upstream):
    root = tmp / "target"
    init = root / "etc/init.d"
    shutil.copytree(upstream / "package/initscripts/init.d", init)
    shutil.copy(upstream / "package/busybox/inittab", root / "etc")
    (root / "sbin").mkdir()
    (root / "sbin/init").symlink_to("../bin/busybox")
    (root / "bin").mkdir()
    shutil.copy(shutil.which("busybox"), root / "bin/busybox")
    tree = root / "bin/tree"
    helper = root / EXEC
    helper.parent.mkdir(parents=True)
    run("cc", "-Wall", "-Wextra", "-Werror", "-pthread", TREE, "-o", tree)
    run("cc", "-Wall", "-Wextra", "-Werror", HERE / "work-exec.c", "-o", helper)
    base = os.getpriority(os.PRIO_PROCESS, 0)
    # Exercise both branches of the upstream glob, including a non-executable
    # .sh sibling. Relocate only the absolute guest directory on the host.
    rc = (init / "rcS").read_text().replace("/etc/init.d/", f'"{init}/"')
    install(init / "S00peer.sh", f'exec "{tree}"\n', 0o644)
    for command, floor in ((f'"{tree}"', base), (f'"{helper}" background "{tree}"', 5), (f'"{tree}"', base)):
        install(init / SERVICE, f'#!/bin/sh\n[ "$1" = start ] && exec {command}\n')
        run("sh", BR / "phase5/service-defaults.sh", root)
        assert f"etc/init.d/{SERVICE} rcS/rcK ordinary inheritance" in run(AUDIT, root)
        verify(run("busybox", "sh", "-c", rc), [max(base, floor), base])
    verify(run("nice", "-n", "11", helper, "background", tree), [min(19, base + 11)])
    for args, code in ((("-5", tree), 2), (("background", "relative"), 2),
                       (("ordinary", root / "absent"), 126)):
        assert subprocess.run([helper, *args], capture_output=True).returncode == code
    # No test switches in the shipped binary. Fail the kernel calls at link time.
    fault = tmp / "fault.c"
    install(fault, """#include <errno.h>
int __wrap_getpriority(int which, unsigned who) { errno = ENOSYS; return -1; }
int __wrap_setpriority(int which, unsigned who, int value) { errno = EPERM; return -1; }
""", 0o644)
    for symbol in ("getpriority", "setpriority"):
        run("cc", "-Wl,--wrap=" + symbol, HERE / "work-exec.c", fault, "-o", tmp / "denied")
        result = subprocess.run([tmp / "denied", "background", tree], text=True, capture_output=True, check=True)
        if symbol == "getpriority" or base < 5:
            assert "retaining inherited priority" in result.stderr
        verify(result.stdout, [base])
    assert os.getpriority(os.PRIO_PROCESS, 0) == base
    # Audit actual late-installed cron and supervision entries, including
    # the packaged BusyBox dispatcher, before mutating this tree.
    shutil.copy(upstream / "package/busybox/S50crond", init)
    (init / "S50crond").chmod(0o755)
    run(AUDIT, root)  # Services images can ship crond without late overlays.
    run("sh", HERE.parent / "install-supervision.sh", root)
    run("sh", HERE.parent / "install-storage-health.sh", root)
    run("sh", HERE.parent / "install-network.sh", root)
    install(root / "etc/default/syslogd", (HERE.parent / "syslogd.conf").read_text(), 0o644)
    assert "health cache" in run(AUDIT, root)
    print("PASS host rcS, isolated background, inheritance, rollback and exec errors")
    negative(root)


def guest(tmp, images, cc, qemu):
    root = tmp / "guest"
    root.mkdir()
    run("debugfs", "-R", f"rdump / {root}", images / "rootfs.ext4")
    run(AUDIT, root)
    run(cc, "-pthread", TREE, "-o", root / "bin/orchard")
    # Start before any networking. Run the new service as nobody, then
    # restart the same identity from the isolated sibling with a new class.
    init = root / "etc/init.d"
    install(init / SERVICE, f"""#!/bin/sh
set -eu
[ "$1" = start ] || exit 0
if [ "$#" = 1 ]; then
    exec start-stop-daemon -S -c 65534:65534 -x /bin/orchard
fi
exec start-stop-daemon -S -c 65534:65534 -x /{EXEC} -- "$2" /bin/orchard
""")
    install(init / "S00peer.sh", f"""set -eu
/etc/init.d/{SERVICE} start background
nice -n 11 /etc/init.d/{SERVICE} start background
/etc/init.d/{SERVICE} start
echo ORCHARD_DONE
reboot -f
""", 0o644)
    # Invoke exactly the hooks configured for the services build.
    config = (BR / "configs/revival_services_qemu_armv5_defconfig").read_text()
    hooks = re.search(r'^BR2_ROOTFS_POST_BUILD_SCRIPT="([^"]+)"', config, re.M)[1]
    host_bin = cc.absolute().parent
    if cc.name != "arm-linux-gcc":
        host_bin = tmp / "host/bin"
        host_bin.mkdir(parents=True)
        (host_bin / "arm-linux-gcc").symlink_to(cc.absolute())
    for hook in hooks.split():
        result = run(hook.replace("$(BR2_EXTERNAL_REVIVAL_PATH)", str(BR)), root,
                     env=dict(os.environ, HOST_DIR=str(host_bin.parent)))
    assert f"etc/init.d/{SERVICE} rcS/rcK" in result
    disk = tmp / "fixture.ext4"
    run("mkfs.ext4", "-q", "-F", "-d", root, disk, "192M")
    output = run(qemu, "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic",
                 "-no-reboot", "-audio", "none", "-nic", "none", "-kernel", images / "zImage",
                 "-dtb", images / "versatile-pb.dtb", "-append", "console=ttyAMA0,115200 root=/dev/sda rootwait panic=-1",
                 "-drive", f"file={disk},if=scsi,format=raw", "-snapshot", errors="replace")
    assert "ORCHARD_DONE" in output, output[-2000:]
    verify(output, [0, 5, 11, 0])
    print("PASS ARM926 BusyBox init -> rcS -> unprivileged service, child, grandchild and thread at 0/5/11/0")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("buildroot", type=Path, help="unpacked pinned Buildroot source")
    parser.add_argument("--images", type=Path, help="QEMU services images directory")
    parser.add_argument("--arm-cc", type=Path)
    parser.add_argument("--qemu", default="qemu-system-arm")
    args = parser.parse_args()
    if bool(args.images) != bool(args.arm_cc):
        parser.error("--images and --arm-cc must be supplied together")
    with TemporaryDirectory() as work:
        host(Path(work), args.buildroot)
        if args.images:
            guest(Path(work), args.images, args.arm_cc, args.qemu)
