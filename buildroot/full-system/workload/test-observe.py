#!/usr/bin/env python3
"""Replay synthetic counter windows on the host or with qemu-arm -cpu arm926."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile


SOURCE = Path(__file__).with_name("observe.c")
ARGS = ("md0", "sdb", "sdc", "1", "2", "3")


def exercise(root, command):
    def write(path, value):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"{value}\n")

    runtime = root / "run/revival-storage-maintenance"
    runtime.mkdir(mode=0o755, parents=True)
    state = runtime / "workload.previous"
    write("proc/sys/kernel/random/boot_id", "00000000-0000-4000-8000-000000000001")
    write("sys/block/md0/diskseq", 1)
    write("sys/block/sdb/diskseq", 2)
    write("sys/block/sdc/diskseq", 3)
    write("sys/block/md0/md/sync_action", "idle")
    write("sys/block/md0/md/sync_speed", 12345)

    def memory(kib):
        write("proc/meminfo", f"MemTotal:    512000 kB\nMemFree:   8000 kB\nMemAvailable: {kib} kB")

    def stat(busy, weighted, inflight=0):
        return f"1 0 42 100 0 0 0 0 {inflight} {busy} {weighted} 0 0 0 0 0 0"

    memory(300000)
    write("sys/block/sdb/stat", stat(3000, 9000))
    write("sys/block/sdc/stat", stat(0, 0))

    current = ARGS

    def observe(expected, args=None):
        if args is None:
            args = current
        raw = subprocess.check_output([*command, *args], timeout=10)
        assert len(raw) <= 2048 and b"sdb" not in raw and b"md0" not in raw and b"00000000-" not in raw
        obj = json.loads(raw)
        assert obj["schema"] == 1 and obj["signal"] == expected, obj
        assert obj["attribution"] == "unknown"
        return obj

    def sample(index, expected, cpu=10, **kwargs):
        write("proc/uptime", f"{100 + index * 300}.17 22000.21")
        write("proc/stat", f"cpu  {index*cpu*300} 0 0 {index*(100-cpu)*300} 0 0 0 0 0 0\ncpu0 123")
        return observe(expected, **kwargs)

    first = sample(0, "unknown")
    assert first["window_s"] is first["cpu_pct"] is first["members"][0]["busy_pct"] is None
    assert first["md_speed_kib_s"] is None and first["md_action"] == "idle"
    assert state.stat().st_mode & 0o777 == 0o600
    normal = sample(1, "quiet")
    assert normal["cpu_pct"] == 10 and normal["iowait_pct"] == 0 and normal["window_s"] == 300
    assert normal["available_kib"] == 300000 and normal["psi_cpu_pct"] is None

    write("sys/block/sdb/stat", stat(153000, 309000, 2))
    io = sample(2, "io")
    assert io["members"][0] == {"busy_pct": 50, "queue_milli": 1000, "in_flight": 2}
    write("sys/block/md0/md/sync_action", "check")
    write("sys/block/sdb/stat", stat(453000, 909000))
    active = sample(3, "maintenance")
    assert active["md_speed_kib_s"] == 12345 and active["md_action"] == "check"
    write("sys/block/md0/md/sync_speed", 4294967295)
    assert sample(4, "maintenance")["md_speed_kib_s"] is None
    write("sys/block/md0/md/sync_action", "idle")
    write("sys/block/sdb/stat", stat(753000, 1509000))
    sample(5, "unknown")  # Transition from check must not look like client demand.
    write("sys/block/sdb/diskseq", 4)
    assert observe("unknown", args=ARGS)["members"] == []
    current = (*ARGS[:4], "4", "3")
    assert sample(6, "unknown")["members"][0]["queue_milli"] is None
    write("sys/block/sdb/stat", stat(1, 1))
    sample(7, "unknown")  # 32-bit block counter wrap or reset.
    sample(8, "quiet")
    sample(9, "unknown", args=())
    sample(10, "unknown", args=("../md0", *current[1:]))
    sample(11, "unknown")
    sample(12, "quiet")
    write("sys/block/md0/md/sync_action", 'check"bad')
    assert sample(13, "unknown")["md_action"] is None
    write("sys/block/md0/md/sync_action", "idle")
    write("sys/block/sdb/stat", "1 2 -1")
    assert sample(14, "unknown")["members"] == []
    write("sys/block/sdb/stat", stat(10, 20))

    sample(15, "unknown", cpu=95)  # idle ticks decreased
    sample(16, "cpu", cpu=95)
    memory(50000)
    sample(17, "mixed", cpu=95)
    sample(18, "memory", cpu=10)
    memory(300000)
    for resource in ("io", "memory", "cpu"):
        write(f"proc/pressure/{resource}", "some avg10=0.00 avg60=0.00 avg300=0.00 total=9007199254740993")
    sample(19, "quiet")
    write("proc/pressure/io", "some avg10=0.00 avg60=0.00 avg300=0.00 total=9007199284740993")
    assert sample(20, "io")["psi_io_pct"] == 10
    write("proc/pressure/io", "some total=18446744073709551616")
    assert sample(21, "quiet")["psi_io_pct"] is None

    assert sample(24, "unknown")["window_s"] is None
    write("proc/sys/kernel/random/boot_id", "00000000-0000-4000-8000-000000000002")
    assert sample(25, "unknown")["window_s"] is None
    state.write_bytes(b"partial")
    assert sample(26, "unknown")["window_s"] is None
    state.unlink()
    sentinel = root / "untouched"
    sentinel.write_bytes(b"unchanged")
    state.symlink_to(sentinel)
    sample(27, "unknown")
    assert sentinel.read_bytes() == b"unchanged" and not state.is_symlink()
    write("sys/block/md0/md/sync_action", "recover")
    assert observe("unknown", args=("md0", "2"))["md_action"] is None
    degraded = sample(28, "maintenance", args=("md0", "1"))
    assert degraded["members"] == [] and degraded["md_action"] == "recover"
    write("sys/block/md0/md/sync_action", "idle")
    sample(29, "unknown")
    write("proc/uptime", "9100.21 4.2")
    write("proc/stat", "cpu  90000 0 0 783000 27000 0 0 0 90000 0")
    waiting = observe("unknown")
    assert waiting["cpu_pct"] == 10 and waiting["iowait_pct"] == 90
    write("proc/uptime", "9400.31 4.2")
    write("proc/stat", "cpu  1 2 bogus")
    assert observe("unknown")["cpu_pct"] is None
    write("proc/uptime", "invalid")
    assert subprocess.run(command, capture_output=True, timeout=10).returncode != 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="cc")
    parser.add_argument("--qemu", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        command = []
        if args.qemu:
            sysroot = subprocess.check_output([args.cc, "-print-sysroot"], text=True).strip()
            command.extend([args.qemu, "-cpu", "arm926", "-L", sysroot])
        binary = root / "observe"
        subprocess.run([args.cc, "-std=c11", "-Os", "-Wall", "-Wextra", "-Werror",
                        f'-DROOT="{root}"', SOURCE, "-o", binary], check=True)
        exercise(root, [*command, binary])
        print("Workload counter replay passed", "(ARM926 user mode)" if args.qemu else "(native)")


if __name__ == "__main__":
    main()
