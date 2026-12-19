#!/usr/bin/env python3
"""Check a disposable ARM926 RAID1 while an ext4 client reads and writes."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
FIXTURE = runpy.run_path(str(HERE.parent / "test-raid-startup-qemu.py"))
MIB = FIXTURE["MIB"]
shell = FIXTURE["shell"]

WORKLOAD = r"""
set -eu
. /mnt/admission
proc=/proc sys=/sys runtime=/run array=/sys/block/md0 md=/sys/block/md0/md
array_name=md0 array_mountpoint=/srv/revival/data
disks="/sys/block/sdb /sys/block/sdc" job=raid-check admission=overdue level=raid1 shared_runtime=/run
cd /srv/revival/data
umask 077
snapshot() {
    awk '$5=="/sys"{print $1,$6,$NF}' /proc/self/mountinfo
}
mode=${2:-$1}
step=setup
diagnose() {
    echo "FAILED $mode $step"
    snapshot
    cat "$md"/sync_action "$md"/sync_completed "$md"/sync_min
    ls -l /run/observation
}
trap 'rc=$?; if [ "$rc" != 0 ]; then diagnose; fi; exit "$rc"' EXIT
if [ "$1" = verify ]; then
    cd /
    umount /srv/revival/data
    mount -o ro,noload /dev/md0 /srv/revival/data
    cd /srv/revival/data
    sha256sum -c /run/digest
    cmp source copy
    cd /
    umount /srv/revival/data
    mdadm --stop /dev/md0
    exit 0
fi
if [ "$1" = replace ] || [ "$1" = timeout ]; then
    # Hold the watcher while another writer stops and replaces its check.
    # Even a pending cancellation must leave that new check untouched.
    step=$1
    rm /run/observation
    : >/run/observation
    md_control start "$md" /run/observation /run/control
    owner=$(pidof observer)
    kill -STOP "$owner"
    if [ "$1" = timeout ]; then
        # The writer has already closed by the time the watcher resumes.
        if /mnt/observer cancel /run/control; then exit 1; fi
        kill -CONT "$owner"
        sleep .25
        if /mnt/observer running /run/observation; then exit 1; fi
    else
        echo idle >"$md/sync_action"
        grep -qx idle "$md/sync_action"
        until grep -qx none "$md/sync_completed"; do sleep .1; done
        echo 0 >"$md/sync_min"
        echo check >"$md/sync_action"
        /mnt/observer cancel /run/control &
        caller=$!
        sleep .1
        kill -CONT "$owner"
        wait "$caller"
    fi
    grep -qx check "$md/sync_action"
    test ! -s /run/observation
    while grep -qx check "$md/sync_action"; do sleep .25; done
    grep -qx idle "$md/sync_action"
    grep -qx 0 "$md/sync_min"
    test ! -s /run/observation
    echo "FINISHED $1"
    exit 0
fi
if [ "$1" = cancel ]; then
    step=mount
    # Each owned cancellation must leave the next full-range check eligible.
    grep -qx 0 "$md/sync_min"
    mount -o remount,"${mode#*:}",nosuid,nodev,noexec,relatime /sys
    mount -o remount,bind,"${mode%:*}",nosuid,nodev,noexec,relatime /sys
    snapshot >/run/sys-before
    grep -Eq " ${mode%:*},[^ ]+ ${mode#*:}$" /run/sys-before
    rm /run/observation
    : >/run/observation
    step=start
    md_control start "$md" /run/observation /run/control
    snapshot | cmp /run/sys-before -
    step=duplicate
    : >/run/other
    mkfifo /run/other-control
    if md_control start "$md" /run/other /run/other-control; then exit 1; fi
    test ! -s /run/other
    rm /run/other-control
    snapshot | cmp /run/sys-before -
    grep -qx check "$md/sync_action"
    step=ownership
    while :; do
        /mnt/observer running /run/observation
        read -r position separator total <"$md/sync_completed"
        if [ "$separator" = / ] && [ "$position" -gt 0 ]; then break; fi
        sleep .1
    done
    echo "OWNED $mode $position / $total"
    step=cancel
    md_control cancel /run/control
    step=idle
    grep -qx 0 "$md/sync_min"
    grep -qx idle "$md/sync_action"
    test ! -s /run/observation
    step=restore
    snapshot | cmp /run/sys-before -
    echo "RESTORED $mode"
    exit 0
fi
step=load
dd if=/dev/urandom of=source bs=64K count=8 conv=fsync
sha256sum source >/run/digest
settings() {
    cat "$md"/sync_speed_min "$md"/sync_speed_max "$md"/sync_min "$md"/sync_max
}
settings >/run/before
cat /run/before
grep -qx 0 "$md/sync_min"
grep -qx max "$md/sync_max"
# Direct transfers ensure the repeated reads and writes reach MD.
(
    while [ ! -e /run/finish ]; do
        dd if=source of=copy bs=64K iflag=direct oflag=direct conv=fsync 2>/run/dd.log || exit 1
        cmp source copy || exit 1
        echo ok >> /run/completed
    done
) &
client=$!
until test -s /run/completed; do
    kill -0 "$client" || { cat /run/dd.log; exit 1; }
    sleep .1
done
# Exercise the scheduler's actual overdue I/O sample and ext4 checks.
# The guest uses SCSI fixtures, so ATA probes and calendar run separately.
before=$(wc -l </run/completed)
quiet_load || { echo "LOAD BLOCKED $reason"; exit 1; }
check_volume || { echo "VOLUME BLOCKED $reason"; exit 1; }
after=$(wc -l </run/completed)
echo "ADMISSION $admission $before $after"
test "$after" -gt "$before"
: >/run/observation
mkfifo /run/control
mount -o remount,ro,relatime /sys
mount -o remount,bind,rw,relatime /sys
snapshot >/run/sys-before
cat /run/sys-before
grep -Eq ' rw,[^ ]+ ro$' /run/sys-before
# The original direct invocation fails before any check starts on the
# appliance's writable VFS mount over a read-only sysfs superblock.
if /mnt/observer start "$md" /run/observation /run/control </dev/null >/dev/null 2>&1; then exit 1; fi
grep -qx idle "$md/sync_action"
test ! -s /run/observation
echo DIRECT_START_BLOCKED
md_control start "$md" /run/observation /run/control
snapshot | cmp /run/sys-before -
grep -qx check "$md/sync_action"
# md0/stat counts foreground requests separately from the member I/O
# that Linux MD issues to compare mirror data.
while grep -qx check "$md/sync_action"; do
    snapshot | cmp /run/sys-before -
    settings >/run/during
    cmp /run/before /run/during
    read -r position separator total <"$md/sync_completed"
    read -r _ _ reads _ _ _ writes _ </sys/block/md0/stat
    if [ "$separator" = / ] && grep -qx check "$md/sync_action"; then
        if ! /mnt/observer running /run/observation && grep -qx check "$md/sync_action"; then exit 1; fi
        echo "PROGRESS $position $total $reads $writes $(wc -l </run/completed)"
    fi
    sleep .25
done
touch /run/finish
wait "$client"
while /mnt/observer running /run/observation; do sleep .1; done
grep -qx idle "$md/sync_action"
grep -qx check "$md/last_sync_action"
grep -qx 0 "$md/mismatch_cnt"
grep -qx 0 "$md/degraded"
grep -qx 0 /sys/fs/ext4/md0/errors_count
settings >/run/after
cmp /run/before /run/after
# The final sync_completed value may retire before the observer reads it.
if [ -s /run/observation ]; then
    grep -qx 'passed 0' /run/observation
    echo OBSERVED passed
else
    echo OBSERVED unverified
fi
"""


def check(guest):
    shell(guest, "uname -r && mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
          "--assume-clean --run /dev/sdb3 /dev/sdc3 && mkfs.ext4 -q /dev/md0 && "
          "mount -o rw,noatime,errors=remount-ro /dev/md0 /srv/revival/data && mount -o ro,noload /dev/sdd /mnt")
    result = shell(guest, "sh /mnt/load load")
    for mode in ("rw:ro", "ro:ro", "ro:rw", "rw:rw"):
        run = shell(guest, f"sh /mnt/load cancel {mode}")
        assert f"OWNED {mode}" in run and f"RESTORED {mode}" in run, run
    for case in ("replace", "timeout"):
        assert f"FINISHED {case}" in shell(guest, f"sh /mnt/load {case}")
    shell(guest, "sh /mnt/load verify")
    shell(guest, "umount /mnt")
    rows = [list(map(int, row.split()[1:])) for row in result.splitlines() if row.startswith("PROGRESS ")]
    # Restrict the comparison to samples strictly inside the active range.
    rows = [row for row in rows if 0 < row[0] < row[1]]
    assert len(rows) >= 2, result
    assert len({row[1] for row in rows}) == 1, rows
    for field in (0, 2, 3, 4):
        assert rows[0][field] < rows[-1][field], rows
    observed = next(row for row in result.splitlines() if row.startswith("OBSERVED "))
    assert "DIRECT_START_BLOCKED" in result
    print(f"PASS RAID1 {rows[0][0]} to {rows[-1][0]} / {rows[0][1]} sectors, "
          f"{rows[-1][4] - rows[0][4]} verified ext4 copies under load, unchanged MD limits. {observed}. "
          "Verified sysfs restoration during check, refused start and cancellation for all four mount modes. "
          "Four owned checkpoints cleared. Replacement and expired stop left to finish without attribution.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--cc", required=True)
    parser.add_argument("--console", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-md-load-") as temp, args.console.open("w", buffering=1) as log:
        work = Path(temp)
        system = FIXTURE["make_system"](args.images, work)
        files = work / "files"
        files.mkdir()
        (files / "load").write_text(WORKLOAD)
        scheduler = (HERE / "revival-storage-maintenance").read_text()
        topology = (HERE.parent / "storage-policy/storage-topology.sh").read_text()
        common = HERE.parent / "storage-layout/storage-raid-common.sh"
        (files / "storage-raid-common.sh").write_bytes(common.read_bytes())
        control = scheduler[scheduler.index("\nsysfs_ready() {"):scheduler.index("\nmd_command() {")]
        control = control.replace("/usr/libexec/revival/storage-raid-common.sh", "/mnt/storage-raid-common.sh")
        control = control.replace("/usr/libexec/revival/storage-maintenance-md", "/mnt/observer")
        (files / "admission").write_text(
            topology + scheduler[scheduler.index("\nnumber() {"):scheduler.index("\njob_name() {")]
            + scheduler[scheduler.index("\narray_writable() {"):scheduler.index("\ndisk_power() {")] + control)
        subprocess.run([args.cc, "-std=c11", "-Os", "-Wall", "-Wextra", "-Werror",
                        HERE / "observe-md.c", "-o", files / "observer"], check=True)
        payload = work / "payload.raw"
        subprocess.run(["mkfs.ext4", "-Fq", "-d", files, payload, "16M"], check=True)
        command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
                   "-kernel", str(args.images / "zImage"), "-dtb", str(args.images / "versatile-pb.dtb"),
                   "-drive", f"file={system},if=scsi,format=raw", "-audio", "none",
                   "-append", "root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200",
                   "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile=",
                   "-device", "lsi53c895a,id=fixture"]
        for index, serial in enumerate(FIXTURE["SERIALS"]):
            disk = work / f"member-{index}.raw"
            size = 256 * MIB
            FIXTURE["mbr_disk"](disk, size, [(0, 0, 0), (0, 0, 0), (0xfd, 2048, size // 512 - 2048)])
            # Bound virtual disks so a fast host still provides multiple progress samples.
            command += ["-drive", f"id=md{index},file={disk},format=raw,if=none,throttling.bps-total={32 * MIB}",
                        "-device", f"scsi-hd,bus=fixture.0,drive=md{index},serial={serial}"]
        command += ["-drive", f"id=payload,file={payload},if=none,format=raw,readonly=on",
                    "-device", "scsi-hd,bus=fixture.0,drive=payload,serial=OBSERVER"]
        FIXTURE["boot"](args.qemu, command, log, check)


if __name__ == "__main__":
    main()
