#!/usr/bin/env python3
"""Verify first-use storage plan, mount and persistence on blank ARM926 fixture disks."""

import argparse
import json
from pathlib import Path
import runpy
import shlex
import shutil
import tempfile
import time


HERE = Path(__file__).resolve().parent
VOLUMES = runpy.run_path(str(HERE / "test-storage-volumes-qemu.py"))
BANK = VOLUMES["FIXTURE"]
SHELL = VOLUMES["SHELL"]
LAYOUT = "/usr/libexec/revival/storage-layout"
STATE = "/var/lib/revival-state"


def action(guest, name, request=None, expected=0):
    payload = "" if request is None else f"printf '%s' {shlex.quote(json.dumps(request))} | "
    response = SHELL(guest, f"{payload}{LAYOUT} {name} >/run/primary-result; "
                     f"result=$?; cat /run/primary-result; test \"$result\" = {expected}")
    return json.loads(next(line for line in response.splitlines() if line.startswith("{")))


def choice(state, mode):
    return next(row for row in state["choices"] if row["mode"] == mode)


def confirmation(plan):
    return {key: plan[key] for key in ("plan_id", "confirmation")}


def commit(guest, plan):
    action(guest, "commit", confirmation(plan))
    for _ in range(90):
        state = action(guest, "status")
        if state["job"]["phase"] in ("partial", "prepared"):
            assert state["job"]["id"] == plan["plan_id"] and state["job"]["phase"] == "prepared", state["job"]
            return state
        time.sleep(0.5)
    raise AssertionError(f"unfinished {plan['mode']}")


def first_boot(guest):
    SHELL(guest, "/usr/sbin/revival-state require && /bin/busybox timeout -k 3 5 /usr/sbin/revival-state require")
    status = action(guest, "status")
    disks = {disk["device"]: disk["id"] for disk in status["disks"]}
    selected = [disks["/dev/sdb"], disks["/dev/sdc"]]
    provision = "create-primary-raid1"
    assert choice(status, provision)["available"], choice(status, provision)
    assert set(choice(status, provision)["candidates"]) == set(selected)
    payload = {"revision": status["revision"], "mode": provision, "disks": selected}
    action(guest, "plan", {**payload, "disks": [disks["/dev/sda"], selected[1]]}, expected=2)
    action(guest, "plan", {**payload, "disks": [selected[0], selected[0]]}, expected=2)
    action(guest, "plan", {**payload, "revision": "0"*64}, expected=3)
    proposal = action(guest, "plan", payload)
    assert proposal["activation"] == "mount-managed" and proposal["filesystem"] == "ext4"
    assert all(row["partition"] == 3 and row["role"] == "raid1-member" for row in proposal["layout"])
    action(guest, "commit", {**confirmation(proposal), "confirmation": "0"*12}, expected=3)
    SHELL(guest, f"test ! -b /dev/sdb3 && test ! -f {STATE}/raid-startup")
    prepared = commit(guest, proposal)
    assert prepared["managed"]["access"] == prepared["managed"]["state"] == "unmounted", prepared
    assert not choice(prepared, provision)["available"] and choice(prepared, "mount-managed")["available"]
    SHELL(guest, f"test ! -e /sys/class/block/md0 && test -f {STATE}/storage-layout-hold && "
          f"grep -qx enable {STATE}/raid-write-autostart && test ! -e /run/revival-raid-write.owner")
    action(guest, "commit", confirmation(proposal), expected=3)
    mount = action(guest, "plan", {"revision": prepared["revision"], "mode": "mount-managed", "disks": []})
    mounted = commit(guest, mount)
    assert mounted["managed"]["access"] == "read-write", mounted
    SHELL(guest, f"test ! -e {STATE}/storage-layout-hold && /usr/sbin/revival-raid-read-write status && "
          "test \"$(/bin/busybox stat -c '%u:%g:%a' /srv/revival/data)\" = 1000:1000:755 && "
          "/bin/busybox su -s /bin/sh -c 'echo data-from-first-boot >/srv/revival/data/first-volume' revival && sync && "
          "/usr/sbin/revival-raid-read-write disable && /usr/sbin/revival-raid-startup stop")
    print("PASS blank disks, stale and invalid plans, explicit mount in write mode", flush=True)


def second_boot(guest):
    status = action(guest, "status")
    assert status["managed"]["access"] == "read-write", status
    SHELL(guest, "/usr/sbin/revival-raid-read-write status && "
          "grep -qx data-from-first-boot /srv/revival/data/first-volume && "
          "/usr/sbin/revival-raid-read-write disable && /usr/sbin/revival-raid-startup stop")
    print("PASS primary boot persistence and stored payload", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--console", required=True, type=Path)
    parser.add_argument("--layout-helper", required=True, type=Path)
    parser.add_argument("--libcrypto", required=True, type=Path)
    parser.add_argument("--busybox", required=True, type=Path, help="ARM926 release BusyBox with timeout")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-first-storage-") as temp, args.console.open("x") as log:
        work = Path(temp)
        system = VOLUMES["stage_system"](args.images, work, args.layout_helper, args.libcrypto)
        root = work / "root.ext4"
        fixture_thermal = work / "thermal"
        fixture_thermal.write_text('#!/bin/sh\n# Fixture supplies the sensor readiness predicate.\n[ "$*" = ready ]\n')
        files = {
            args.busybox.resolve(): "/bin/busybox",
            HERE / "storage-layout-managed": "/usr/libexec/revival/storage-layout-managed",
            HERE.parent / "revival-raid-read-write": "/usr/sbin/revival-raid-read-write",
            HERE.parent / "S38revival-raid-read-write": "/etc/init.d/S38revival-raid-read-write",
            fixture_thermal: "/usr/sbin/revival-thermal",
        }
        for source, target in files.items():
            BANK["debugfs"](root, f"rm {target}", write=True)
            BANK["debugfs"](root, f"write {source} {target}", write=True)
            BANK["debugfs"](root, f"set_inode_field {target} mode 0100755", write=True)
        for name, account in (("passwd", "revival:x:1000:1000:Revival data owner:/:/bin/false"), ("group", "revival:x:1000:")):
            target = f"/etc/{name}"
            records = BANK["debugfs"](root, f"cat {target}").stdout.splitlines()
            if not any(record.startswith("revival:") for record in records):
                path = work / name
                path.write_text("\n".join([*records, account]) + "\n")
                BANK["debugfs"](root, f"rm {target}", write=True)
                BANK["debugfs"](root, f"write {path} {target}", write=True)
                BANK["debugfs"](root, f"set_inode_field {target} mode 0100644", write=True)
        with system.open("r+b") as output, root.open("rb") as source:
            output.seek(1024**2)
            shutil.copyfileobj(source, output)
        command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
                   "-kernel", str(args.images / "zImage"), "-dtb", str(args.images / "versatile-pb.dtb"),
                   "-drive", f"file={system},if=scsi,format=raw", "-audio", "none", "-nic", "none",
                   "-append", "root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200",
                   "-device", "lsi53c895a,id=fixture"]
        for index in range(2):
            disk = work / f"blank-{index}.raw"
            with disk.open("xb") as stream:
                stream.truncate(80 * 1024**2)
            command.extend(["-drive", f"id=md{index},file={disk},format=raw,if=none",
                            "-device", f"scsi-hd,bus=fixture.0,drive=md{index},serial=REVIVAL-FIRST-{index}"])
        BANK["boot"](args.qemu, command, log, first_boot)
        BANK["boot"](args.qemu, command, log, second_boot)


if __name__ == "__main__":
    main()
