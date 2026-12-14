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
proc=/proc sys=/sys array=/sys/block/md0 md=/sys/block/md0/md
array_name=md0 array_mountpoint=/srv/revival/data
disk0=/sys/block/sdb disk1=/sys/block/sdc job=raid-check admission=overdue
cd /srv/revival/data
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
umask 077
: >/run/observation
mkfifo /run/control
/mnt/observer start "$md" /run/observation /run/control </dev/null >/dev/null 2>&1
# md0/stat counts foreground requests separately from the member I/O
# that Linux MD issues to compare mirror data.
while grep -qx check "$md/sync_action"; do
    settings >/run/during
    cmp /run/before /run/during
    read -r position separator total <"$md/sync_completed"
    read -r _ _ reads _ _ _ writes _ </sys/block/md0/stat
    if [ "$separator" = / ] && grep -qx check "$md/sync_action"; then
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
# A missed final notification is allowed. Report it separately from
# the assertions about concurrent progress and data integrity.
if [ -s /run/observation ]; then
    grep -qx 'passed 0' /run/observation
    echo OBSERVED passed
else
    echo OBSERVED unverified
fi
cd /
umount /srv/revival/data
mount -o ro,noload /dev/md0 /srv/revival/data
cd /srv/revival/data
sha256sum -c /run/digest
cmp source copy
cd /
umount /srv/revival/data
mdadm --stop /dev/md0
"""


def check(guest):
    shell(guest, "uname -r && mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
          "--assume-clean --run /dev/sdb3 /dev/sdc3 && mkfs.ext4 -q /dev/md0 && "
          "mount -o rw,noatime,errors=remount-ro /dev/md0 /srv/revival/data && mount -o ro,noload /dev/sdd /mnt")
    result = shell(guest, "sh /mnt/load")
    shell(guest, "umount /mnt")
    rows = [list(map(int, row.split()[1:])) for row in result.splitlines() if row.startswith("PROGRESS ")]
    # Restrict the comparison to samples strictly inside the active range.
    rows = [row for row in rows if 0 < row[0] < row[1]]
    assert len(rows) >= 2, result
    assert len({row[1] for row in rows}) == 1, rows
    for field in (0, 2, 3, 4):
        assert rows[0][field] < rows[-1][field], rows
    observed = next(row for row in result.splitlines() if row.startswith("OBSERVED "))
    print(f"PASS RAID1 {rows[0][0]} to {rows[-1][0]} / {rows[0][1]} sectors, "
          f"{rows[-1][4] - rows[0][4]} verified ext4 copies under load, unchanged MD limits. {observed}")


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
        (files / "admission").write_text(
            topology + scheduler[scheduler.index("\nnumber() {"):scheduler.index("\njob_name() {")]
            + scheduler[scheduler.index("\narray_writable() {"):scheduler.index("\ndisk_power() {")])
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
