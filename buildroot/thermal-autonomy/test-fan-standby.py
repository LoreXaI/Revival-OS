#!/usr/bin/env python3
"""Replay guest lookup ages and synthetic missed publications on the real fan policy.

No device, production sampler or PIC is used.  The 57 pairs (lookup, publication)
are from SYS-01 thermal-v1/thermal.json, boots.standby-both.lookups, SHA-256
816e1a477964cee3a457c68668214aa57c82bb831551bcb3a98414e4f339e0a5.
They do not represent every PIC action or the time of lock acquisition.
"""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
STABLE = HERE / "stable"

# Publication stamp followed by all lookup times using that snapshot.
GROUPS = (
    (19, (35, 40, 49)),
    (48, (55, 60, 65, 70, 75)),
    (80, (84, 89, 94, 99, 104, 109, 115, 120, 129, 134, 139)),
    (139, (144, 149, 154, 159, 164, 169, 174, 179, 184, 189, 194, 199)),
    (199, (204, 209, 214, 219, 224, 229, 234, 239, 244, 253, 258, 263)),
    (264, (268, 273, 278, 283, 288, 293, 298, 303, 308, 313, 318, 323)),
    (324, (328, 333)),
)

CHECK = r'''
set -eu
. "$1"
. "$2"
run=$PWD sys=$PWD/sys md=$PWD/sys/class/block/md0/md production=0
stop=70000 pic_fan=normal
soc=$sys/class/thermal/thermal_zone0/temp
sample_chassis() { command_level=$1; }
reset() {
    fan_level=low fan_pending= fan_since=0 next_disk=0 next_disk_cache=0
    hdd0= hdd1= command_level=unset
}
publish() {
    printf '%s\n0 sdb 20 standby null null -\n1 sdc 21 %s %s %s -\n' \
        "$1" "${2-standby}" "${3-null}" "${4-null}" > revival-storage-health/thermal
}
tick() {
    printf '%s.00 0.00\n' "$1" > uptime
    command_level=unset
    adaptive_sample
    if [ "$command_level" != "$2" ]; then
        echo "t=$1 expected=$2 got=$command_level" >&2
        exit 1
    fi
}
reset
expected_poll=0
while read -r instant publication; do
    publish "$publication"
    tick "$instant" medium
    if [ "$instant" -ge "$expected_poll" ]; then expected_poll=$((instant + 30)); fi
    test "$next_disk" = "$expected_poll"
    test "$next_disk_cache" = "$((instant + 5))"
    test "$hdd0:$hdd1" = 30:30
done <<'OBS'
@LOOKUPS@
OBS

# Hold back further publications. Freshness is checked at lookup, not every tick.
tick 399 medium
tick 400 medium
test "$next_disk_cache" = 404
tick 404 full
test "$hdd0:$hdd1" = :
publish 405
tick 408 full
tick 409 full
test "$fan_pending:$fan_since" = high:409
for instant in 414 419 424 429 434 439 444 449 454 459 464 468; do
    tick "$instant" full
done
tick 469 high
reset
publish 424
tick 500 full  # 76 seconds at first lookup
reset
publish 506
tick 505 full  # future publication
test "$hdd0:$hdd1" = :
reset
publish 510 unknown
tick 510 full
test "$hdd0:$hdd1" = :
reset
publish 515 standby 41 1
tick 515 full
reset
publish 520 spinning 24 220
tick 520 medium
publish 525 spinning 24 224
tick 525 full
test "$hdd0:$hdd1" = :

# The following interlocks must override a still-valid five-second cache.
for fault in pic soc raid cooling; do
    reset
    publish 600
    tick 600 medium
    case "$fault" in
        pic) pic_fan=fault ;;
        soc) rm "$soc" ;;
        raid) echo 1 > "$md/degraded" ;;
        cooling) echo full > revival-storage-protection/cooling ;;
    esac
    tick 601 full
    pic_fan=normal
    echo 33000 > "$soc"
    echo 0 > "$md/degraded"
    rm -f revival-storage-protection/cooling
done
'''


def verify(shell, sensors):
    readings = [(now, stamp) for stamp, times in GROUPS for now in times]
    if len(readings) != 57 or max(now - stamp for now, stamp in readings) != 64:
        raise ValueError("unexpected standby coverage")
    source = (STABLE / "thermal-checkpoint.sh").read_text()
    thermal = source[source.index("thermal_sample() {"):source.index("submit_fan() {")]
    adaptive = source[source.index("adaptive_sample() {"):source.index("\nprevious_ok=0")]
    if adaptive.count("</proc/uptime") != 1:
        raise ValueError("unexpected clock source")
    script = thermal + adaptive.replace("</proc/uptime", '<"$run/uptime"')
    script += CHECK.replace("@LOOKUPS@", "\n".join(f"{n} {p}" for n, p in readings))
    with tempfile.TemporaryDirectory(prefix="fan-standby-") as directory:
        root = Path(directory)
        runpy.run_path(str(HERE / "test-fan-sensors.py"))["fixture"](root)
        (root / "revival-storage-protection").mkdir()
        zone = root / "sys/class/thermal/thermal_zone0"
        zone.mkdir(parents=True)
        (zone / "type").write_text("kirkwood_thermal\n")
        (zone / "temp").write_text("33000\n")
        subprocess.run([*shell, "-s", "--", sensors, STABLE / "fan-policy.sh"],
                       cwd=root, input=script, text=True, check=True, timeout=30)
    print("PASS 57 standby lookups, stale data, recovery, PIC/SoC/RAID/cooling")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reference", type=lambda p: Path(p).resolve())
    cli.add_argument("--shell", nargs=argparse.REMAINDER, default=["sh"])
    args = cli.parse_args()
    if args.reference:
        verify(args.shell, args.reference)
    verify(args.shell, STABLE / "fan-sensors.sh")
