#!/usr/bin/env python3
"""Exercise the evaluator on synthetic SMART, kernel and mount observations."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile


DISK_ID = "a" * 64
SECOND_ID = "b" * 64
PRIMARY = "/srv/revival/data"
EXTRA = "/srv/revival/volumes/2e2f1e4e-9ef7-4240-aaf3-4fdb2ad359f8"
OTHER = "/srv/revival/volumes/2e2f1e4e-9ef7-4240-aaf3-4fdb2ad359f9"


class Fixture:
    def __init__(self, path, command):
        self.path = Path(path)
        self.command = command
        self.write("var/lib/revival-state/raid-startup", "configured\n")
        self.write("proc/self/mountinfo",
                   f"30 21 9:17 / {PRIMARY} rw,noatime - ext4 /dev/md17 rw\n"
                   f"31 21 9:72 / {EXTRA} rw - ext4 /dev/md72 rw\n")
        self.write("run/revival-supervision/snapshot", "mode=normal\n")
        self.write("run/revival-media/published-mountpoint", f"{EXTRA}\n")
        self.write("sys/class/block/sdb/diskseq", "40\n")
        self.write("sys/class/block/sdc/diskseq", "41\n")
        self.write("sys/fs/ext4/md17/errors_count", "0\n")
        self.write("sys/fs/ext4/md72/errors_count", "0\n")
        self.array("md17", "raid1", 2, 0, "9:17", ["sdb3", "sdc3"])
        self.array("md72", "raid6", 4, 2, "9:72", ["sdd1", "sde1"])

    def write(self, name, text, mode=0o644):
        path = self.path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)

    def array(self, name, level, count, missing, dev, members):
        prefix = f"sys/class/block/{name}/"
        for filename, value in (("md/level", level), ("md/raid_disks", count), ("md/degraded", missing),
                                ("md/sync_action", "idle"), ("md/array_state", "clean"), ("dev", dev),
                                ("diskseq", 90)):
            self.write(prefix + filename, f"{value}\n")
        for disk in members:
            self.write(prefix + "slaves/" + disk, "")

        if level == "raid1" and count == 2:
            self.write(prefix + "md/component_size", "65536\n")
            self.write(prefix + "md/reshape_position", "none\n")
            for n, disk in enumerate(members):
                base = prefix + f"md/rd{n}/"
                self.write(base + "slot", f"{n}\n")
                self.write(base + "offset", "0\n")
                self.write(base + "state", "in_sync\n")
                self.write(base + "bad_blocks", "")
                self.write(base + "unacknowledged_bad_blocks", "")
                block = self.path / "sys/class/block" / disk
                block.mkdir(exist_ok=True)
                link = self.path / base / "block"
                if not link.exists():
                    link.symlink_to(block)

    def policy(self, enable=False, overrides="- - - -"):
        self.write("var/lib/revival-state/storage-protection",
                   f"v1 {str(enable).lower()} 55 {overrides}\n", 0o600)

    def disk(self, at, temp="28", fw="passed", health="good", power="spinning", index=0):
        seq, name, identity, bay = (40, "sdb", DISK_ID, 1) if index == 0 else (41, "sdc", SECOND_ID, 2)
        return f"{seq} {name} {power} {at} {temp} {fw} {health} {bay} {identity}"

    def evaluate(self, now, disks):
        self.write("proc/uptime", f"{now}.00 0.00\n")
        if disks is not None:
            self.write("run/revival-storage-health/protection-input",
                       "\n".join([str(now), *disks]) + "\n")
        subprocess.run(self.command + ["evaluate", "--fixture", str(self.path)], check=True, umask=0o077)
        assert (self.path / "run/revival-storage-protection").stat().st_mode & 0o777 == 0o755
        assert (self.path / "run/revival-storage-events").stat().st_mode & 0o777 == 0o755
        data = json.loads((self.path / "run/revival-storage-protection/status.json").read_text())
        flags = (self.path / "run/revival-storage-protection/gate").read_text().split()[2:]
        alert = self.path / "run/revival-storage-events/active-alert"
        return data, flags, alert.read_text().split() if alert.exists() else []


def recovery_gate(f):
    # The unmounted primary blocks maintenance while cold recovery remains
    # eligible. A simultaneous SMART failure still excludes that generation.
    recovery = f.path / "run/revival-storage-protection/recovery-gate"
    f.write("proc/self/mountinfo", "")
    _, flags, _ = f.evaluate(101, [f.disk(101), f.disk(101, index=1)])
    assert flags[2] == "1" and recovery.read_text().split() == ["v1", "101", "0", "40", "41"]
    _, _, _ = f.evaluate(102, [f.disk(102, fw="failed"), f.disk(102, index=1)])
    assert recovery.read_text().split() == ["v1", "102", "0", "41"]


def scenarios(f):
    healthy, flags, _ = f.evaluate(100, [f.disk(100), f.disk(100, index=1)])
    assert flags == ["0"] * 5 and not healthy["shutdown_armed"], (healthy, flags)
    arrays = {a["name"]: a for a in healthy["arrays"]}
    assert arrays["md17"]["tolerance_remaining"] == 1
    assert arrays["md72"]["tolerance_remaining"] == 0
    assert next(v for v in healthy["volumes"] if v["mountpoint"] == EXTRA)["services"] == ["media"]

    recovery = f.path / "run/revival-storage-protection/recovery-gate"
    f.write("sys/class/block/md72/md/degraded", "0\n")
    data, flags, alert = f.evaluate(105, [f.disk(105, fw="failed", health="critical")])
    assert flags[0] == "0" and alert[3] == "smart-failure", (data, flags, alert)
    data, flags, worse = f.evaluate(110, [f.disk(110, fw="failed", health="critical"),
                                          f.disk(110, fw="failed", health="critical", index=1)])
    assert flags[0] == "1" and worse[5] != alert[5], (data, flags, worse)
    array = next(a for a in data["arrays"] if a["name"] == "md17")
    assert array["smart_failed_members"] == 2

    f.write("sys/class/block/md17/md/degraded", "1\n")
    data, flags, alert = f.evaluate(120, [f.disk(120, fw="failed", health="critical")])
    assert flags[0] == "1" and alert[3] == "smart-failure", (data, flags, alert)
    _, flags, sleeping = f.evaluate(425, [f.disk(120, fw="failed", health="critical", power="standby")])
    assert flags[0] == "1" and sleeping[3] == "smart-failure"
    _, flags, recovered = f.evaluate(430, [f.disk(430), f.disk(430, index=1)])
    assert flags[0] == "1" and recovered[3] == "raid-degraded"
    _, flags, recovered = f.evaluate(460, [f.disk(460), f.disk(460, index=1)])
    assert flags[0] == "0" and recovered[3] == "raid-degraded"

    f.write("run/revival-storage-events/protection-capacity", "90 465 99\n")
    data, flags, _ = f.evaluate(465, [f.disk(465)])
    assert data["mode"] == "limited" and flags[0] == "0" and flags[3] == "1"
    f.write("run/revival-storage-events/protection-capacity", "89 470 99\n")
    _, flags, _ = f.evaluate(470, [f.disk(470)])
    assert flags[3] == "0"

    f.write("proc/self/mountinfo", f"30 21 9:17 / {PRIMARY} ro - ext4 /dev/md17 ro\n")
    data, flags, _ = f.evaluate(480, [f.disk(480)])
    assert data["reason"] == "filesystem-unavailable" and flags[:3] == ["1"] * 3
    f.write("proc/self/mountinfo", f"30 21 9:17 / {PRIMARY} rw - ext4 /dev/md17 rw\n")

    data, flags, _ = f.evaluate(500, [f.disk(500, temp="61")])
    assert recovery.read_text().split()[:3] == ["v1", "500", "1"]
    assert data["mode"] == "paused" and flags[-1] == "0"
    _, flags, _ = f.evaluate(550, [f.disk(550, temp="61")])
    assert flags[-1] == "0"
    f.policy(True, f"{DISK_ID}:56 - - -")
    _, flags, _ = f.evaluate(560, [f.disk(560, temp="56")])
    assert flags[-1] == "0"
    _, flags, _ = f.evaluate(625, [f.disk(560, temp="56")])
    assert flags[-1] == "0", "Rereading the same sample must not authorize shutdown"
    data, flags, event = f.evaluate(630, [f.disk(630, temp="56")])
    assert data["mode"] == "shutdown" and flags[-1] == "1" and event[3] == "protective-shutdown"
    _, flags, event = f.evaluate(950, None)
    assert flags[:3] == ["1"] * 3 and flags[-1] == "0" and event[3] == "heat"
    _, flags, _ = f.evaluate(960, [f.disk(960, temp="49")])
    assert flags[0] == "1", "Small temperature swings preserve the pause"
    _, flags, _ = f.evaluate(965, [f.disk(965, temp="47")])
    assert flags[0] == "1"

    f.write("run/revival-thermal/chassis", "REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=fault power=0 fan_last=fault uptime_s=970\n")
    data, flags, alert = f.evaluate(975, [f.disk(975)])
    assert data["mode"] == "paused" and alert[3] == "fan-fault" and flags[-1] == "0"
    f.write("sys/class/block/sdb/diskseq", "45\n")
    _, flags, alert = f.evaluate(1200, [f.disk(1200, temp="63", fw="failed")])
    assert flags[0] == "1" and flags[-1] == "0" and alert[3] == "fan-fault"
    f.write("run/revival-thermal/chassis", "REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=normal power=0 fan_last=normal uptime_s=1210\n")
    _, flags, alert = f.evaluate(1210, [f.disk(1210, temp="63", fw="failed")])
    assert flags[0] == "1" and flags[-1] == "0" and alert[3] == "raid-degraded"
    _, flags, alert = f.evaluate(1240, [f.disk(1240, temp="63", fw="failed")])
    assert flags[0] == "0" and flags[-1] == "0" and alert[3] == "raid-degraded"
    print("PASS MD redundancy, simultaneous SMART failures, capacity, readonly, fan fault, stale readings, replacement and confirmed shutdown gate")


def volume_capacity(f):
    f.array("md72", "raid6", 4, 0, "9:72", ["sdd1", "sde1"])
    f.array("md73", "raid1", 2, 0, "9:73", ["sdb3", "sdc3"])
    mounts = (f"30 21 9:17 / {PRIMARY} rw - ext4 /dev/md17 rw\n"
              f"31 21 9:72 / {EXTRA} rw - ext4 /dev/md72 rw\n"
              f"32 21 9:73 / {OTHER} rw - ext4 /dev/md73 rw\n")
    f.write("proc/self/mountinfo", mounts)
    history = "run/revival-storage-protection/history"
    f.evaluate(499, [])

    def sample(now, used):
        path = f.path / history
        data = json.loads(path.read_text()) if path.exists() else {}
        data["capacity_warning"] = 90
        for mount, mid, percent in ((EXTRA, 31, used), (OTHER, 32, 63)):
            data[mount] = dict(data.get(mount, {}), sequence=90, mount_id=mid, sampled=now, used=percent)
        f.write(history, json.dumps(data) + "\n", 0o600)
        return f.evaluate(now, [f.disk(now), f.disk(now, index=1)])

    def volume(data, mount):
        return next(v for v in data["volumes"] if v["mountpoint"] == mount)

    for now, used, level, code in ((500, 89, "normal", None), (600, 90, "warning", "space-low"),
                                   (700, 89, "warning", "space-low"), (800, 88, "normal", None),
                                   (900, 99, "critical", "volume-full")):
        data, flags, alert = sample(now, used)
        assert volume(data, EXTRA)["space"] == level, data
        assert volume(data, OTHER)["space"] == "normal", data
        assert data["reason"] == code and data["reason_volume"] == (EXTRA if code else None), data
        assert flags == (["0", "1", "0", "0", "0"] if level == "critical" else ["0"] * 5), flags
        assert not alert or alert[3] == code, alert

    data, flags, _ = f.evaluate(4510, [f.disk(4510)])
    assert volume(data, EXTRA)["space"] is None and volume(data, EXTRA)["used_percent"] is None, data
    assert data["reason"] is None and flags == ["0"] * 5, (data, flags)

    sample(4520, 99)
    f.write("proc/self/mountinfo", "\n".join(line for line in mounts.splitlines() if EXTRA not in line) + "\n")
    data, _, _ = f.evaluate(4530, [f.disk(4530)])
    assert data["reason"] is None, data
    f.write("proc/self/mountinfo", mounts.replace("31 21", "33 21"))
    data, _, _ = f.evaluate(4540, [f.disk(4540)])
    assert volume(data, EXTRA)["space"] is None, data

    f.write("proc/self/mountinfo", mounts)
    sample(4550, 99)
    f.write("sys/class/block/md72/diskseq", "91\n")
    data, _, _ = f.evaluate(4560, [f.disk(4560)])
    assert volume(data, EXTRA)["space"] is None and volume(data, OTHER)["space"] == "normal", data
    assert data["reason"] is None, data

    f.write("sys/class/block/md72/diskseq", "90\n")
    sample(4570, 99)
    data, flags, _ = f.evaluate(4580, [f.disk(4580, temp="64")])
    assert data["reason"] == "heat" and data["reason_volume"] is None and flags[0] == "1", (data, flags)
    assert volume(data, EXTRA)["space"] == "critical", data
    print("PASS independent capacity episodes, hysteresis, stale samples, mount and device generations, and thermal priority")


def residual(f):
    prefix = "sys/class/block/md17/md/"
    f.write(prefix + "mismatch_cnt", "0\n")
    f.write("sys/class/block/md72/md/degraded", "0\n")
    def check(now, code, remaining, overlap=0):
        status, flags, alert = f.evaluate(now, [f.disk(now), f.disk(now, index=1)])
        array = next(a for a in status["arrays"] if a["name"] == "md17")
        assert array["availability"] == "read-write" and not array["missing"]
        assert array["tolerance_remaining"] == remaining and array["bbl"]["overlap"] == overlap
        assert status["reason"] == code and flags == ["0"] * 5, (status, flags)
        return alert[-1] if alert else None

    check(100, None, 1)
    # G13 before and after the metadata round-trip, in 512-byte sectors.
    f.write(prefix + "rd0/bad_blocks", "".join(f"{32768+i*128} 128\n" for i in range(15)))
    first = check(101, "raid-bbl", 0)
    f.write(prefix + "rd0/bad_blocks", "32768 512\n33280 512\n33792 512\n34304 384\n")
    assert first and first == check(102, "raid-bbl", 0)
    f.write(prefix + "rd1/bad_blocks", "34688 8\n")
    check(103, "raid-bbl", 0)
    f.write(prefix + "rd1/bad_blocks", "34684 8\n")
    check(104, "raid-bbl-overlap", 0, 4)
    for n in range(2):
        f.write(prefix + f"rd{n}/bad_blocks", "")
    (f.path / prefix / "rd0/unacknowledged_bad_blocks").unlink()
    check(105, "raid-bbl-unknown", None)
    f.write(prefix + "rd0/unacknowledged_bad_blocks", "")
    check(106, None, 1)
    print("PASS G13, SMART passed, mismatch 0, overlap, missing list, return")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-bbl-") as directory:
        residual(Fixture(directory, args.command))
    with tempfile.TemporaryDirectory(prefix="revival-protection-") as directory:
        scenarios(Fixture(directory, args.command))
    with tempfile.TemporaryDirectory(prefix="revival-recovery-") as directory:
        recovery_gate(Fixture(directory, args.command))
    with tempfile.TemporaryDirectory(prefix="revival-capacity-") as directory:
        volume_capacity(Fixture(directory, args.command))


if __name__ == "__main__":
    main()
