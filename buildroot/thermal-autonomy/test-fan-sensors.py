#!/usr/bin/env python3
"""Exercise the actual RAID and member checks with the adaptive fallback."""
import argparse
from pathlib import Path
import subprocess
import tempfile

STABLE = Path(__file__).resolve().parent / "stable"


def fixture(root):
    sys = root / "sys"
    md = sys / "class/block/md0/md"
    attrs = {md / "level": "raid1", md / "raid_disks": "2",
             md / "degraded": "0", md / "sync_action": "idle"}
    (sys / "block").mkdir(parents=True)
    for role, name in enumerate(("sdb", "sdc")):
        disk = sys / f"devices/pci/ata{role}/host/block/{name}"
        part = disk / f"{name}3"
        rd = md / f"rd{role}"
        rd.mkdir(parents=True)
        (rd / "block").symlink_to(part)
        (sys / "block" / name).symlink_to(disk)
        attrs.update({rd / "state": "in_sync", part / "partition": "3",
                      disk / "queue/rotational": "1", disk / "diskseq": str(20 + role)})
    for path, value in attrs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value + "\n")
    (root / "uptime").write_text("240.00 10.00\n")
    (root / "revival-raid-write.owner").write_text("verified\n")
    (root / "revival-storage-health").mkdir()
    (root / "revival-storage-health/thermal").write_text(
        "240\n0 sdb 20 spinning 24 240 -\n1 sdc 21 standby 26 240 -\n")
    return [str(path.relative_to(root)) for path in attrs]


CHECK = r'''
set -eu
. "$1"
. "$2"
shift 2
run=$PWD sys=$PWD/sys md=$PWD/sys/class/block/md0/md production=0
pic_fan=normal
thermal_sample() { status=ok; reading=33000; }
sample_chassis() { command_level=$1; }
check() {
    fan_level=low fan_pending= fan_since=0 next_disk=0 next_disk_cache=0
    hdd0=24 hdd1=26 command_level=unset
    adaptive_sample
    test "$command_level:$hdd0:$hdd1" = "$1"
    test "$next_disk" = 270
}
check low:24:26
test "$next_disk_cache" = 245
for path do
    IFS= read -r original < "$path"
    mv "$path" "$path.saved"
    check full::
    : > "$path"
    check full::
    printf '%s\n' "${original%?}" > "$path"
    check full::
    printf '%s\n' faulty > "$path"
    check full::
    printf '%s \n' "$original" > "$path"
    check full::
    printf '%s\nextra\n' "$original" > "$path"
    check full::
    printf '%s\nextra' "$original" > "$path"
    check full::
    # Only ordinary attributes switch to strict single-line reads.
    case "$path" in
        */state|*/sync_action) ordinary=no ;;
        *) ordinary=yes ;;
    esac
    if test "$strict:$ordinary" = yes:yes; then
        printf '%s' "$original" > "$path"
        check full::
        printf '%s\n\n' "$original" > "$path"
        check full::
    fi
    mv "$path.saved" "$path"
    check low:24:26
done
# A change to a member invalidates its cached reading at the existing refresh.
printf '22\n' > sys/block/sdc/diskseq
printf '244.00 20.00\n' > uptime
adaptive_sample
test "$command_level:$next_disk_cache" = low:245
printf '245.00 20.00\n' > uptime
adaptive_sample
test "$command_level:$hdd0:$hdd1:$next_disk_cache" = full:::250
# An array fault is checked even before the next refresh.
printf '21\n' > sys/block/sdc/diskseq
printf '240.00 20.00\n' > uptime
check low:24:26
printf '1\n' > "$md/degraded"
adaptive_sample
test "$command_level:$hdd0:$hdd1:$next_disk_cache" = full:::0
'''


def verify(shell, sensors, strict):
    checkpoint = (STABLE / "thermal-checkpoint.sh").read_text()
    sample = checkpoint[checkpoint.index("adaptive_sample() {"):checkpoint.index("\nprevious_ok=0")]
    sample = sample.replace("</proc/uptime", '<"$run/uptime"')
    with tempfile.TemporaryDirectory(prefix="fan-sensors-") as directory:
        attrs = fixture(Path(directory))
        script = f"strict={strict}\n" + sample + "\n" + CHECK
        result = subprocess.run([*shell, "-s", "--", sensors, STABLE / "fan-policy.sh", *attrs],
                                cwd=directory, input=script, text=True, timeout=30,
                                stderr=subprocess.PIPE)
        if result.returncode:
            raise RuntimeError(f"sensor check failed with {result.returncode}\n{result.stderr}")
    print(f"PASS {len(attrs)} attributes, full on faults, recovery and cache cadence, strict={strict}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reference", type=lambda p: Path(p).resolve(),
                     help="also check historical fan-sensors.sh on the common input domain")
    cli.add_argument("--shell", nargs=argparse.REMAINDER, default=["sh"],
                     help="shell with optional prefix, e.g. --shell busybox sh")
    args = cli.parse_args()
    if args.reference:
        verify(args.shell, args.reference, "no")
    verify(args.shell, STABLE / "fan-sensors.sh", "yes")
