#!/usr/bin/env python3
"""Verify the admin writer, registry and restart using disposable ARM926 storage."""

import argparse
import json
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import tempfile
import time


HERE = Path(__file__).resolve().parent
VOLUMES = runpy.run_path(str(HERE / "test-storage-volumes-qemu.py"))
FIXTURE = VOLUMES["FIXTURE"]
SHELL = VOLUMES["SHELL"]
LAYOUT = "/usr/libexec/revival/storage-layout"
MARKER = "/var/lib/revival-state/writer-volume"
PROFILES = {"raid1-3": 3, "raid1-4": 4, "raid10-4": 4, "raid5-3": 3,
            "raid5-4": 4, "raid6-4": 4, "raid0-2": 2, "raid0-3": 3, "raid0-4": 4}


def action(guest, name, request=None, expected=0):
    payload = "" if request is None else f"printf '%s' {shlex.quote(json.dumps(request))} | "
    response = SHELL(guest, f"{payload}{LAYOUT} {name} >/run/writer-result; "
                     f"result=$?; cat /run/writer-result; test \"$result\" = {expected}")
    return json.loads(next(line for line in response.splitlines() if line.startswith("{")))


def plan(guest, mode, disks=(), expected=0, **fields):
    status = action(guest, "status")
    selected = [next(item["id"] for item in status["disks"] if item["device"] == dev) for dev in disks]
    return action(guest, "plan", {"revision": status["revision"], "mode": mode, "disks": selected, **fields}, expected)


def confirmed(guest, proposal, result="prepared"):
    request = {key: proposal[key] for key in ("plan_id", "confirmation")}
    action(guest, "commit", request)
    for _ in range(120):
        state = action(guest, "status")["job"]
        if state["phase"] in ("partial", "prepared"):
            assert state["id"] == proposal["plan_id"] and state["phase"] == result, state
            action(guest, "commit", request, 3)
            return state
        time.sleep(0.5)
    raise AssertionError(f"unfinished operation {proposal['mode']}")


def first_boot(guest):
    VOLUMES["primary"](guest)
    SHELL(guest, "sha256sum /srv/revival/data/kept >/run/primary-digest && "
          "cat /proc/mdstat /proc/swaps && command -v mdadm && "
          "ls -l /usr/libexec/revival/storage-volumes && /bin/busybox timeout -k 3 5 /usr/sbin/revival-state require")
    devices = ["/dev/sdd", "/dev/sde"]
    plan(guest, "create-raid1-2", ["/dev/sda", devices[1]], expected=2, name="Protected")
    plan(guest, "create-raid1-2", [devices[0], devices[0]], expected=2, name="Duplicate")
    creation = plan(guest, "create-raid1-2", devices, name="Archive", format_profile="quick")
    completed = confirmed(guest, creation)
    volume, = action(guest, "status")["volumes"]
    assert volume["name"] == "Archive" and not volume["mounted"] and not volume["pending"], volume
    assert volume["array_uuid"] == completed["array_uuid"] and volume["filesystem_uuid"] == completed["filesystem_uuid"]
    identity = volume["id"]
    target = shlex.quote(volume["mountpoint"])
    SHELL(guest, f"umask 077; printf '%s\n' {identity} >{MARKER}")
    confirmed(guest, plan(guest, "mount-volume", volume=identity))
    SHELL(guest, f"printf '%s\n' archive >{target}/marker && sha256sum -c /run/primary-digest")
    plan(guest, "format-volume", expected=4, volume=identity, format_profile="quick")
    stale = plan(guest, "unmount-volume", volume=identity)
    SHELL(guest, f"mkdir /run/writer-alias && mount --bind {target} /run/writer-alias")
    action(guest, "commit", {key: stale[key] for key in ("plan_id", "confirmation")}, 3)
    SHELL(guest, "grep -Fx archive /run/writer-alias/marker && umount /run/writer-alias")
    confirmed(guest, plan(guest, "unmount-volume", volume=identity))
    SHELL(guest, f"test ! -e {target}/marker && "
          f"ls -ldn {target} | awk '$1==\"d---------\" && $3==0 && $4==0 {{owned=1}} END{{exit !owned}}'")
    confirmed(guest, plan(guest, "mount-volume", volume=identity))
    SHELL(guest, f"grep -Fx archive {target}/marker && sha256sum -c /run/primary-digest")
    print("PASS native admin writer: selected-media validation, persisted UUIDs, mount and isolation", flush=True)


def second_boot(guest):
    volume, = action(guest, "status")["volumes"]
    identity = volume["id"]
    target = shlex.quote(volume["mountpoint"])
    assert volume["mounted"] and not volume["pending"], volume
    SHELL(guest, f"test \"$(cat {MARKER})\" = {identity} && grep -Fx archive {target}/marker && "
          "mdadm --assemble --readonly --run /dev/md0 /dev/sdb1 /dev/sdc1 && "
          "mount -t ext4 -o ro,noload /dev/md0 /srv/revival/data && "
          "grep -Fx primary /srv/revival/data/kept")
    confirmed(guest, plan(guest, "unmount-volume", volume=identity))
    formatted = confirmed(guest, plan(guest, "format-volume", volume=identity, format_profile="thorough"))
    changed, = action(guest, "status")["volumes"]
    assert changed["array_uuid"] == volume["array_uuid"] and changed["devices"] == volume["devices"], changed
    assert changed["filesystem_uuid"] == formatted["filesystem_uuid"] != volume["filesystem_uuid"], changed
    confirmed(guest, plan(guest, "mount-volume", volume=identity))
    SHELL(guest, f"test -d {target}/lost+found && test ! -e {target}/marker && grep -Fx primary /srv/revival/data/kept")
    print("PASS admin writer after reboot: automatic restore and ext4 format preserve the array and the primary", flush=True)
    if any(choice["mode"] == "recreate-volume" for choice in changed["choices"]):
        confirmed(guest, plan(guest, "unmount-volume", volume=identity))
        proposal = plan(guest, "recreate-volume", volume=identity, format_profile="quick")
        assert proposal["devices"] == changed["devices"], proposal
        recreated = confirmed(guest, proposal)
        current, = action(guest, "status")["volumes"]
        assert current["id"] == identity and current["devices"] == changed["devices"], current
        assert current["array_uuid"] != changed["array_uuid"], current
        assert current["filesystem_uuid"] == recreated["filesystem_uuid"] != changed["filesystem_uuid"], current
        confirmed(guest, plan(guest, "mount-volume", volume=identity))
        SHELL(guest, f"test -d {target}/lost+found && grep -Fx primary /srv/revival/data/kept")
        print("PASS RAID1 recreation reuses the confirmed members and retains the registry ID", flush=True)


def rejoin_profile(guest, volume):
    # Keep kernel logs in the ring buffer so they cannot split JSON on the serial console.
    SHELL(guest, "dmesg -n 1")
    status = action(guest, "status")
    array, = status["arrays"]
    assert array["degraded"] in (0, None) and not array.get("rejoin"), array
    if volume["level"] == "raid0":
        action(guest, "plan", {"revision": status["revision"], "mode": "rejoin-member",
                               "array_uuid": array["uuid"], "disks": []}, 3)
        print("PASS RAID0 recovery request refused", flush=True)
        return
    array_node = shlex.quote(array["device"])
    member = max(array["members"], key=lambda item: item["slot"])
    member_node = shlex.quote(member["device"])
    target = shlex.quote(volume["mountpoint"])
    SHELL(guest, f"test \"$(cat /sys/block/{Path(array['device']).name}/md/consistency_policy)\" = bitmap || "
          f"mdadm --grow {array_node} --bitmap=internal")
    SHELL(guest, f"dd if=/dev/urandom of={target}/payload bs=1M count=2 && "
          f"sha256sum {target}/payload >/tmp/rejoin.sha && sync && "
          f"dd if={member_node} of=/tmp/rejoin-member bs=1M")
    SHELL(guest, f"mdadm --manage {array_node} --fail {member_node} --remove {member_node} && "
          f"test ! -e /sys/block/{Path(array['device']).name}/slaves/{Path(member['device']).name} && "
          f"dd if=/tmp/rejoin-member of={member_node} bs=1M conv=fsync && sha256sum -c /tmp/rejoin.sha")
    degraded, = action(guest, "status")["arrays"]
    assert degraded["degraded"] == 1 and degraded["rejoin_volume"] == volume["id"], degraded
    proposal = plan(guest, "rejoin-member", array_uuid=degraded["uuid"])
    assert proposal["member"] == member["device"] and proposal["slot"] == member["slot"], proposal
    assert proposal["filesystem"] is None and proposal["partition_table"] == "unchanged", proposal
    assert proposal["volume"] == volume["id"], proposal
    md = f"/sys/block/{Path(array['device']).name}/md"
    try:
        confirmed(guest, proposal)
    except AssertionError:
        SHELL(guest, f"mdadm --detail {array_node}; mdadm --examine {member_node}; "
              f"cat {md}/bitmap/location {md}/sync_action {md}/degraded")
        raise
    SHELL(guest, f'(mdadm --wait {array_node} || test "$(cat {md}/sync_action)" = idle) && '
          f'test "$(cat {md}/degraded)" = 0 && sha256sum -c /tmp/rejoin.sha')
    mounted, = action(guest, "status")["volumes"]
    for key in ("id", "array_uuid", "filesystem_uuid", "devices"):
        assert mounted[key] == volume[key], mounted
    confirmed(guest, plan(guest, "unmount-volume", volume=volume["id"]))
    confirmed(guest, plan(guest, "mount-volume", volume=volume["id"]))
    SHELL(guest, "sha256sum -c /tmp/rejoin.sha")
    print(f"PASS {volume['level'].upper()} verified plan, rejoin, unchanged registry and remount digest", flush=True)


def new_profile(guest, profile, modules, rejoin=False):
    if modules:
        SHELL(guest, "mkdir -p /tmp/modules && mount -o ro,noload /dev/sdf /tmp/modules")
        for module in modules:
            SHELL(guest, f"insmod /tmp/modules/{Path(module).name}")
        SHELL(guest, "umount /tmp/modules")
    level = profile.split("-", 1)[0]
    status = action(guest, "status")
    choice = next(choice for choice in status["choices"] if choice["mode"] == "create-" + profile)
    assert len(status["candidate_sets"][choice["candidate_set"]]) == 4, status
    if "drivers/md/raid0.ko" in modules and "drivers/md/raid456.ko" in modules:
        assert sum(choice["mode"].startswith("create-") for choice in status["choices"]) == len(PROFILES) + 1
    disks = [f"/dev/sd{letter}" for letter in "bcde"[:PROFILES[profile]]]
    proposal = plan(guest, "create-" + profile, disks, name="Test-" + profile, format_profile="quick")
    assert proposal["raid_level"] == level, proposal
    result = confirmed(guest, proposal)
    volume, = action(guest, "status")["volumes"]
    assert volume["level"] == level and len(volume["devices"]) == len(disks), volume
    assert volume["array_uuid"] == result["array_uuid"] and volume["filesystem_uuid"] == result["filesystem_uuid"]
    confirmed(guest, plan(guest, "mount-volume", volume=volume["id"]))
    target = shlex.quote(volume["mountpoint"])
    SHELL(guest, f"printf 'qualified\n' >{target}/marker && grep -Fx qualified {target}/marker")
    print(f"PASS admin creation, persistent identity and mount for {profile}", flush=True)
    if rejoin:
        rejoin_profile(guest, volume)
        return
    if level == "raid1":
        confirmed(guest, plan(guest, "unmount-volume", volume=volume["id"]))
        proposal = plan(guest, "recreate-volume", volume=volume["id"], format_profile="quick")
        assert proposal["devices"] == volume["devices"], proposal
        confirmed(guest, proposal)
        current, = action(guest, "status")["volumes"]
        assert current["id"] == volume["id"] and current["devices"] == volume["devices"], current
        assert current["array_uuid"] != volume["array_uuid"], current
        assert current["filesystem_uuid"] != volume["filesystem_uuid"], current
        print(f"PASS recreation with the same members for {profile}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--console", required=True, type=Path)
    parser.add_argument("--layout-helper", required=True, type=Path)
    parser.add_argument("--libcrypto", required=True, type=Path)
    parser.add_argument("--busybox", required=True, type=Path, help="BusyBox extracted from the release image")
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--module-tree", type=Path, help="optional personalities built for the fixture kernel")
    parser.add_argument("--all-personalities", action="store_true")
    parser.add_argument("--rejoin", action="store_true", help="test original-member rejoin after creating the profile")
    args = parser.parse_args()
    if args.rejoin and not args.profile:
        parser.error("--rejoin requires --profile")
    with tempfile.TemporaryDirectory(prefix="revival-volume-writer-") as temp, args.console.open("w") as log:
        work = Path(temp)
        system = VOLUMES["stage_system"](args.images, work, args.layout_helper, args.libcrypto)
        root = work / "root.ext4"
        debugfs = FIXTURE["debugfs"]
        debugfs(root, "rm /bin/busybox", write=True)
        debugfs(root, f"write {args.busybox.resolve()} /bin/busybox", write=True)
        debugfs(root, "set_inode_field /bin/busybox mode 0100755", write=True)
        if args.rejoin:
            target = "/usr/libexec/revival/storage-raid-rejoin"
            debugfs(root, f"write {HERE / 'storage-raid-rejoin'} {target}", write=True)
            debugfs(root, f"set_inode_field {target} mode 0100755", write=True)
        with system.open("r+b") as disk, root.open("rb") as filesystem:
            disk.seek(VOLUMES["MIB"])
            shutil.copyfileobj(filesystem, disk)
        command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
                   "-kernel", str(args.images / "zImage"), "-dtb", str(args.images / "versatile-pb.dtb"),
                   "-drive", f"file={system},if=scsi,format=raw", "-audio", "none",
                   "-append", "root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200",
                   "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile=",
                   "-device", "lsi53c895a,id=fixture"]
        for index in range(4):
            disk = work / f"writer-member-{index}.raw"
            with disk.open("xb") as stream:
                stream.truncate(80 * VOLUMES["MIB"])
            if not args.profile and index < 2:
                subprocess.run(["sgdisk", "-n", "1:2048:0", "-t", "1:fd00", str(disk)],
                               check=True, stdout=subprocess.DEVNULL)
            command.extend(["-drive", f"id=member{index},file={disk},format=raw,if=none",
                            "-device", f"scsi-hd,bus=fixture.0,drive=member{index},serial=REVIVAL-WRITER-{index}"])
        if args.profile:
            level = args.profile.split("-", 1)[0]
            modules_for = runpy.run_path(str(HERE / "test-native-raid-modes-qemu.py"))["modules_for"]
            modules = modules_for(level)
            if args.all_personalities:
                modules = modules_for("raid0") + modules_for("raid10") + modules_for("raid6")
            if modules:
                if not args.module_tree:
                    parser.error("--module-tree is required for this profile")
                directory = work / "modules"
                directory.mkdir()
                for module in modules:
                    shutil.copyfile(args.module_tree / module, directory / Path(module).name)
                disk = work / "modules.raw"
                subprocess.run(["mke2fs", "-Fq", "-d", directory, disk, "16M"], check=True, stdout=subprocess.DEVNULL)
                command.extend(["-drive", f"id=modules,file={disk},format=raw,if=none,readonly=on", "-device",
                                "scsi-hd,bus=fixture.0,drive=modules,serial=REVIVAL-MODULES"])
            FIXTURE["boot"](args.qemu, command, log, lambda guest: new_profile(guest, args.profile, modules, args.rejoin))
        else:
            FIXTURE["boot"](args.qemu, command, log, first_boot)
            FIXTURE["boot"](args.qemu, command, log, second_boot)


if __name__ == "__main__":
    main()
