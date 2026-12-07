#!/usr/bin/env python3
"""Verify storage observation and scan admission without opening a media path."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--compiler", default="cc")
parser.add_argument("--jansson", type=Path, default=REPO / "out/revival-admin/jansson-host")
parser.add_argument("--qemu", type=Path)
parser.add_argument("--target", type=Path)
args = parser.parse_args()
if bool(args.qemu) != bool(args.target):
    parser.error("--qemu and --target must be supplied together")


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(value) + "\n")


with tempfile.TemporaryDirectory(prefix="revival-media-storage-") as directory:
    fixture = Path(directory)
    sysfs = fixture / "sys"
    proc = fixture / "proc"
    run = fixture / "run"
    binary = fixture / "media-storage"
    subprocess.run([
        args.compiler, "-O2", "-Wall", "-Wextra", "-Werror",
        f'-DMEDIA_PROC="{proc}"', f'-DMEDIA_SYS="{sysfs}"', f'-DMEDIA_RUN="{run}"',
        "-I", str(args.jansson / "include"), str(HERE / "media-storage.c"),
        str(args.jansson / "lib/libjansson.a"), "-o", str(binary),
    ], check=True)
    emulator = []
    if args.qemu:
        emulator = [str(args.qemu), "-cpu", "arm926", "-L", str(args.target)]

    def invoke(*parameters, code=0):
        response = subprocess.run(emulator + [str(binary), *parameters], text=True, capture_output=True)
        assert response.returncode == code, (parameters, response)
        report = json.loads(response.stdout)
        assert report["schema"] == 1
        return report

    def device(name, identifier):
        block = sysfs / "devices" / name
        block.mkdir(parents=True, exist_ok=True)
        entry = sysfs / "dev/block" / identifier
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.symlink_to(block)
        write(block / "stat", "10 0 640 0 21 0 1344 0 0 0 0 0 0 0 0 0 0")
        return block

    def disk(name, number, rotational):
        block = device(name, f"8:{number}")
        write(block / "queue/rotational", int(rotational))
        write(block / "diskseq", number + 10)
        return block

    mountinfo = proc / "self/mountinfo"
    root = "30 12 8:1 / / ro - ext4 /dev/boot ro"
    state_mount = "31 30 8:2 / /var/lib/revival-state rw - ext4 /dev/state rw"
    storage = r"40 30 9:17 / /media/Video\040Vault rw shared:1 - ext4 /dev/md17 rw"
    alternate = "41 30 8:32 / /volumes/ssd rw - ext4 /dev/sdc rw"
    write(mountinfo, "\n".join((root, state_mount, storage, alternate)))
    write(proc / "uptime", "120.0 110.0")
    write(proc / "meminfo", "MemAvailable: 246154 kB")
    write(proc / "loadavg", "0.12 0.14 0.21 1/47 72")
    library = "/media/Video Vault/approved"
    array = device("md17", "9:17")
    first = disk("sda", 16, True)
    second = disk("sdb", 48, True)
    disk("sdc", 32, False)
    (array / "slaves").mkdir()
    for role, drive in enumerate((first, second)):
        part = drive / (drive.name + "3")
        write(part / "partition", 3)
        write(part / "stat", "10 0 640 0 21 0 1344 0 0 0 0 0 0 0 0 0 0")
        (array / "slaves" / part.name).symlink_to(part)
        write(array / "md" / ("dev-" + part.name) / "state", "in_sync")
        write(array / "md" / ("dev-" + part.name) / "slot", role)
    for attr, value in (("level", "raid1"), ("raid_disks", 2), ("degraded", 0), ("sync_action", "idle")):
        write(array / "md" / attr, value)
    cache = run / "revival-storage-health/thermal"
    rotating = "110\n0 sda 26 spinning 38 90\n1 sdb 58 spinning 39 90"
    write(cache, rotating)

    report = invoke("gate", "adaptive", library)
    assert report["allowed"] and report["media"] == "rotational"
    assert report["volumes"] == [{"path": library, "mountpoint": "/media/Video Vault",
                                  "mount_id": 40, "device": "9:17", "filesystem": "ext4"}]
    assert report["arrays"][0]["level"] == "raid1"
    assert sorted(member["slot"] for member in report["arrays"][0]["member_states"]) == [0, 1]
    assert {disk["device"] for disk in report["disks"]} == {"sda", "sdb"}
    assert invoke("inspect", library, "/volumes/ssd")["media"] == "mixed"

    write(cache, rotating.replace("58 spinning", "58 standby"))
    assert invoke("gate", "adaptive", library, code=3)["reason"] == "standby"
    assert invoke("gate", "adaptive-wake", library)["allowed"]
    assert invoke("gate", "manual", library)["allowed"]
    write(cache, rotating.replace("110\n", "30\n"))
    assert invoke("gate", "adaptive", library, code=3)["reason"] == "power-unknown"
    write(cache, rotating.replace("sdb 58", "sdb 99"))
    assert invoke("gate", "adaptive", library, code=3)["reason"] == "power-unknown"
    write(cache, rotating)
    power = second / "device/power/runtime_status"
    write(power, "suspended")
    assert invoke("gate", "adaptive", library, code=3)["reason"] == "standby"
    power.unlink()

    active = run / "revival-storage-maintenance/active"
    write(active, "smart-long")
    assert invoke("gate", "manual", library, code=3)["reason"] == "maintenance"
    active.unlink()
    write(array / "md/sync_action", "check")
    assert invoke("gate", "manual", library, code=3)["reason"] == "raid-busy"
    write(array / "md/sync_action", "idle")
    write(array / "md/degraded", 1)
    assert invoke("gate", "manual", library, code=3)["reason"] == "raid-degraded"
    write(array / "md/degraded", 0)
    write(array / "md/level", "raid5")
    assert invoke("inspect", library)["arrays"][0]["level"] == "raid5"
    write(first / "stat", "10 0 640 0 21 0 1344 0 2 0 0 0 0 0 0 0 0")
    assert invoke("gate", "adaptive", library, code=3)["reason"] == "load"
    assert invoke("gate", "adaptive-wake", library, code=3)["reason"] == "load"
    assert invoke("gate", "adaptive", "/volumes/ssd/catalog")["media"] == "solid-state"
    write(proc / "meminfo", "MemAvailable: 25000 kB")
    assert invoke("gate", "manual", "/volumes/ssd/catalog", code=3)["reason"] == "memory"

    write(mountinfo, "\n".join((root, state_mount, alternate)))
    assert invoke("inspect", library, code=4)["reason"] == "mount-unavailable"
    pseudo = r"42 40 0:52 / /media/Video\040Vault/approved rw - tmpfs tmpfs rw"
    write(mountinfo, "\n".join((root, state_mount, storage, pseudo)))
    assert invoke("inspect", library, code=4)["reason"] == "unsupported-mount"
    alias = "43 30 8:2 / /var/media rw - ext4 /dev/state rw"
    write(mountinfo, "\n".join((root, state_mount, alias)))
    assert invoke("inspect", "/var/media/vault", code=4)["reason"] == "mount-unavailable"
    assert invoke("inspect", "/var/lib/revival-state/apps", code=4)["reason"] == "invalid-library"
    assert invoke("inspect", "/volumes/ssd/../private", code=4)["reason"] == "invalid-library"

    probe = fixture / "enter-probe.c"
    write(probe, """\
#define main media_enter
#include "enter.c"
#undef main
int main(int argc, char **argv)
{
    if (argc != 3)
        return 2;
    FILE *mounts = fopen(argv[1], "re");
    if (!mounts)
        return 2;
    bool clear = mount_tree_is_clear(mounts, argv[2]);
    fclose(mounts);
    return clear ? 0 : 3;
}""")
    enter = fixture / "enter-probe"
    subprocess.run([
        args.compiler, "-O2", "-Wall", "-Wextra", "-Werror",
        "-I", str(HERE), str(probe), "-o", str(enter),
    ], check=True)
    mount_probe = emulator + [str(enter), str(mountinfo), library]
    sibling = r"42 40 0:52 / /media/Video\040Vault/approved-extra/hidden rw - tmpfs tmpfs rw"
    nested = r"43 40 0:53 / /media/Video\040Vault/approved/private\040folder rw - tmpfs tmpfs rw"
    write(mountinfo, "\n".join((root, state_mount, storage, sibling)))
    assert subprocess.run(mount_probe).returncode == 0
    write(mountinfo, "\n".join((root, state_mount, storage, sibling, nested)))
    assert subprocess.run(mount_probe).returncode == 3

print("PASS media storage identity, disk power, MD scan gates, and escaped submount exclusion")
