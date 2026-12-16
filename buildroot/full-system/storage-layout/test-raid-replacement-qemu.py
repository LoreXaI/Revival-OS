#!/usr/bin/env python3
"""Exercise the administrator's degraded boot and blank replacement in ARM926."""
import argparse
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
WRITER = runpy.run_path(str(HERE / "test-storage-volume-writer-qemu.py"))
FIXTURE = WRITER["FIXTURE"]
SHELL, action, plan, confirmed = (WRITER[key] for key in ("SHELL", "action", "plan", "confirmed"))
MIB = FIXTURE["MIB"]
MEMBER_SECTORS = 63 * 1024 - 2048
SERIALS = FIXTURE["SERIALS"]
DATA_UUID = FIXTURE["DATA_UUID"]
NEW_SERIAL = "REVIVAL-REPLACEMENT"
STATE = "/var/lib/revival-state"
PAYLOAD = "/srv/revival/data/payload"
MD = "/sys/class/block/md0/md"
REPLACE = "/usr/libexec/revival/storage-raid-replace"
STARTUP = "/usr/sbin/revival-raid-startup"
INTENT = f"{STATE}/storage-raid-replacement-primary"
NATIVE = runpy.run_path(str(HERE / "test-native-raid-modes-qemu.py"))


def original_boot(guest):
    SHELL(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
          "--bitmap=internal --assume-clean --run /dev/sdb3 /dev/sdc3")
    SHELL(guest, f"mkfs.ext4 -q -U {DATA_UUID} /dev/md0 && mount /dev/md0 /srv/revival/data && "
          f"dd if=/dev/urandom of={PAYLOAD} bs=1M count=3 conv=fsync && "
          f"sha256sum {PAYLOAD} >{STATE}/replacement.sha && umount /srv/revival/data")
    SHELL(guest, f"array=$(mdadm --examine --export /dev/sdb3 | sed -n 's/^MD_UUID=//p') && "
          f'(umask 077; printf "readonly %s %s %s %s\\n" "$array" {DATA_UUID} {SERIALS[0]} {SERIALS[1]} '
          f'> {STATE}/raid-startup; printf "readwrite %s %s %s %s\\n" "$array" {DATA_UUID} '
          f'{SERIALS[0]} {SERIALS[1]} > {STATE}/raid-write) && mdadm --stop /dev/md0')


def replacement_limits(guest, uuid):
    # No request below may write to a candidate, even transiently.
    def no_writes():
        SHELL(guest, "awk '$5!=0 || $7!=0 {exit 1}' /sys/block/sd[defg]/stat")

    no_writes()
    minimum = MEMBER_SECTORS * 512
    for disk, mode, available in (("/dev/sdd", "prepare-replacement", 30 * MIB),
                                  ("/dev/sdf", "replace-member", minimum - 512)):
        refusal = plan(guest, mode, (disk,), expected=4, partition=3, array_uuid=uuid)
        assert refusal["reason"] == "insufficient_capacity" and refusal["minimum_bytes"] == minimum, refusal
        assert refusal["available_bytes"] == available and "plan_id" not in refusal, refusal
    sector = plan(guest, "prepare-replacement", ("/dev/sde",), expected=4, partition=3, array_uuid=uuid)
    assert sector["reason"] == "logical_sector_mismatch" and sector["required_logical_bytes"] == 512, sector
    assert sector["candidate_logical_bytes"] == 4096 and "plan_id" not in sector, sector
    exact = plan(guest, "replace-member", ("/dev/sdg",), partition=3, array_uuid=uuid)
    assert exact["layout"][0]["size_bytes"] == minimum
    no_writes()
    # Re-enumerate the exact-fit disk with the same name and serial but a
    # fresh kernel generation before submitting the signed plan.
    SHELL(guest, 'mount -o remount,rw /sys && old=$(cat /sys/block/sdg/diskseq) && '
          'port=$(basename "$(readlink -f /sys/block/sdg/device)") && echo 1 >/sys/block/sdg/device/delete && '
          'echo "- - -" >/sys/class/scsi_host/host${port%%:*}/scan && sleep 2 && '
          'test -b /dev/sdg3 && test "$old" != "$(cat /sys/block/sdg/diskseq)" && mount -o remount,ro /sys')
    stale = action(guest, "commit", {key: exact[key] for key in ("plan_id", "confirmation")}, expected=3)
    assert "nuovo piano" in stale["error"], stale
    no_writes()
    print("PASS replacement geometry, GPT reservations, exact fit, stale generation and zero writes", flush=True)


def restoration_boot(guest):
    SHELL(guest, "dmesg -n 1 && test ! -e /sys/class/block/md0")
    status = action(guest, "status")
    recovery, = status["recoveries"]
    uuid = recovery["array_uuid"]
    assert recovery["assemble"] and not recovery["replace"], recovery
    proposal = plan(guest, "assemble-degraded", array_uuid=uuid)
    assert proposal["available_members"] == 1 and proposal["expected_members"] == 2, proposal
    assert proposal["filesystem"] is None and proposal["partition_table"] == "unchanged", proposal
    confirmed(guest, proposal)
    SHELL(guest, f'test "$(cat {MD}/array_state)" = readonly && test "$(cat {MD}/degraded)" = 1 && '
          "! grep -q ' /srv/revival/data ' /proc/mounts")
    plan(guest, "replace-member", ("/dev/sdb",), expected=2, partition=3, array_uuid=uuid)
    replacement_limits(guest, uuid)
    proposal = plan(guest, "prepare-replacement", ("/dev/sdc",), partition=3, array_uuid=uuid)
    assert proposal["filesystem"] is None and proposal["partition_table"] == "gpt", proposal
    confirmed(guest, proposal)
    SHELL(guest, f'test -b /dev/sdc3 && test "$(cat {MD}/array_state)" = readonly')
    proposal = plan(guest, "replace-member", ("/dev/sdc",), partition=3, array_uuid=uuid)
    assert proposal["member"] == "/dev/sdc3" and proposal["slot"] == 1, proposal
    assert proposal["filesystem"] is None and proposal["partition_table"] == "unchanged", proposal
    confirmed(guest, proposal)
    SHELL(guest, f'if test -d {MD}; then '
          f'(mdadm --wait /dev/md0 || test "$(cat {MD}/sync_action)" = idle) && '
          f'test "$(cat {MD}/degraded)" = 0; fi && '
          '! grep -q " /srv/revival/data " /proc/mounts')
    ready = action(guest, "status").get("recoveries", [])
    for entry in ready:
        if entry["array_uuid"] == uuid and entry.get("replacement_pending"):
            assert entry["reconcile"], entry
            confirmed(guest, plan(guest, "reconcile-replacement", array_uuid=uuid))
    SHELL(guest, f"grep -q ' {SERIALS[0]} {NEW_SERIAL}$' {STATE}/raid-startup && "
          f"grep -q ' {SERIALS[0]} {NEW_SERIAL}$' {STATE}/raid-write && "
          f"! test -e {STATE}/storage-raid-replacement-primary")
    SHELL(guest, f"/usr/sbin/revival-raid-startup start && sha256sum -c {STATE}/replacement.sha && "
          "/usr/sbin/revival-raid-startup stop && test ! -e /sys/class/block/md0")
    print("PASS degraded boot, read-only assembly, GPT preparation, replacement and data digest", flush=True)


def final_boot(guest):
    SHELL(guest, f"test \"$(cat {MD}/degraded)\" = 0 && "
          f"grep -q '^/dev/md0 /srv/revival/data ext4 ro,[^ ]*norecovery' /proc/mounts && "
          f"sha256sum -c {STATE}/replacement.sha && /usr/sbin/revival-raid-startup stop")
    print("PASS recovered membership survives another cold boot", flush=True)


def begin_interrupted(guest, prepare):
    SHELL(guest, "dmesg -n 1")
    status = action(guest, "status")
    recovery, = status["recoveries"]
    uuid = recovery["array_uuid"]
    assert recovery["assemble"], recovery
    confirmed(guest, plan(guest, "assemble-degraded", array_uuid=uuid))
    if prepare:
        confirmed(guest, plan(guest, "prepare-replacement", ("/dev/sdc",), partition=3, array_uuid=uuid))
    SHELL(guest, f'test -b /dev/sdc3 && test "$(cat {MD}/array_state)" = readonly')
    return uuid


def before_add(guest):
    uuid = begin_interrupted(guest, prepare=True)
    # Stop at the registration boundary, before any submission to Linux MD.
    SHELL(guest, f"sed '$d' {REPLACE} >/tmp/journal-only")
    line = ('main probe "$@" && save_record "$intent" "$planned_header" "$previous" '
            '"$next" "$previous_write" "$next_write" "$live_proof"')
    SHELL(guest, f"printf '%s\\n' {shlex.quote(line)} >>/tmp/journal-only && sh /tmp/journal-only {uuid} primary /dev/sdc3")
    SHELL(guest, f"test -s {INTENT} && ! test -e {MD}/dev-sdc3")
    print("PASS intent written with candidate still blank", flush=True)


def stop_rebuild(guest):
    SHELL(guest, f"! test -e {INTENT} && grep -q ' {SERIALS[0]} {SERIALS[1]}$' {STATE}/raid-startup")
    print("PASS next boot withdrew unused intent and retained original membership", flush=True)
    uuid = begin_interrupted(guest, prepare=False)
    SHELL(guest, f"echo 1 >{MD}/sync_speed_min && echo 1 >{MD}/sync_speed_max")
    confirmed(guest, plan(guest, "replace-member", ("/dev/sdc",), partition=3, array_uuid=uuid))
    SHELL(guest, f'test -s {INTENT} && test -e {MD}/dev-sdc3 && test "$(cat {MD}/degraded)" = 1')
    SHELL(guest, "runtime_owner=/run/revival-raid-replacement-primary && "
          "startup_owner=/run/revival-raid-startup.owner && "
          "cp -p \"$runtime_owner\" /tmp/replacement-owner && cp -p \"$startup_owner\" /tmp/startup-owner")
    SHELL(guest, f"{STARTUP} stop && test -s {INTENT} && ! test -e /sys/class/block/md0")
    # Model interruption after the kernel stop, before removal of both markers.
    SHELL(guest, 'cp -p /tmp/replacement-owner "$runtime_owner" && cp -p /tmp/startup-owner "$startup_owner" && '
          f'{STARTUP} stop && test -s {INTENT} && ! test -e "$runtime_owner" && ! test -e "$startup_owner"')
    print("PASS shutdown during native rebuild retains intent and releases array", flush=True)


def resume_rebuild(guest):
    SHELL(guest, f"test -s {INTENT} && test -e /sys/class/block/md0 && ! grep -q ' /srv/revival/data ' /proc/mounts")
    SHELL(guest, f'(mdadm --wait /dev/md0 || test "$(cat {MD}/sync_action)" = idle) && test "$(cat {MD}/degraded)" = 0')
    # Model interruption between the two persistent policy renames.
    SHELL(guest, f"sed -n '3p' {INTENT} >{STATE}/raid-startup && sync")
    SHELL(guest, f"{REPLACE} reconcile primary && ! test -e {INTENT} && grep -q ' {SERIALS[0]} {NEW_SERIAL}$' {STATE}/raid-write")
    SHELL(guest, f"{STARTUP} start && sha256sum -c {STATE}/replacement.sha && {STARTUP} stop")
    print("PASS next boot continued rebuild offline and reconciled a partial primary policy transaction", flush=True)


def load_modules(guest, modules):
    SHELL(guest, "mkdir -p /tmp/modules && mount -o ro,noload /dev/sdf /tmp/modules")
    for module in modules:
        SHELL(guest, f"insmod /tmp/modules/{Path(module).name}")
    SHELL(guest, "umount /tmp/modules && dmesg -n 1")


def original_volume(guest, profile, modules, saved):
    SHELL(guest, "dmesg -n 1")
    WRITER["new_profile"](guest, profile, modules)
    volume, = action(guest, "status")["volumes"]
    saved.update(volume)
    target = shlex.quote(volume["mountpoint"])
    SHELL(guest, f"dd if=/dev/urandom of={target}/payload bs=1M count=3 conv=fsync && "
          f"sha256sum {target}/payload >{STATE}/replacement.sha")
    confirmed(guest, plan(guest, "unmount-volume", volume=volume["id"]))


def restore_volume(guest, modules, saved, replacement_disk):
    load_modules(guest, modules)
    status = action(guest, "status")
    recovery, = status["recoveries"]
    uuid = recovery["array_uuid"]
    assert recovery["volume"] == saved["id"] and recovery["assemble"], recovery
    proposal = plan(guest, "assemble-degraded", array_uuid=uuid)
    expected = len(saved["devices"])
    assert proposal["available_members"] == expected - 1 and proposal["expected_members"] == expected, proposal
    confirmed(guest, proposal)
    state, = action(guest, "status")["arrays"]
    assert state["state"] == "readonly" and state["degraded"] == 1 and not state["mounted"], state
    confirmed(guest, plan(guest, "prepare-replacement", (replacement_disk,), partition=1, array_uuid=uuid))
    confirmed(guest, plan(guest, "replace-member", (replacement_disk,), partition=1, array_uuid=uuid))
    node = shlex.quote(state["device"])
    md = f"/sys/class/block/{Path(state['device']).name}/md"
    SHELL(guest, f'if test -d {md}; then (mdadm --wait {node} || test "$(cat {md}/sync_action)" = idle) && '
          f'test "$(cat {md}/degraded)" = 0; fi')
    for entry in action(guest, "status").get("recoveries", []):
        if entry["array_uuid"] == uuid and entry.get("replacement_pending"):
            confirmed(guest, plan(guest, "reconcile-replacement", array_uuid=uuid))
    volume, = action(guest, "status")["volumes"]
    for key in ("id", "array_uuid", "filesystem_uuid"):
        assert volume[key] == saved[key], volume
    assert len(set(saved["devices"]) - set(volume["devices"])) == 1, volume
    assert len(set(volume["devices"]) - set(saved["devices"])) == 1, volume
    confirmed(guest, plan(guest, "mount-volume", volume=volume["id"]))
    SHELL(guest, f"sha256sum -c {STATE}/replacement.sha && /usr/libexec/revival/storage-volumes shutdown")
    print(f"PASS {saved['level'].upper()} degraded assembly, replacement, registry update and remount digest", flush=True)


def normal_volume(guest, modules, level):
    load_modules(guest, modules)
    SHELL(guest, f"/usr/libexec/revival/storage-volumes boot && sha256sum -c {STATE}/replacement.sha && "
          "/usr/libexec/revival/storage-volumes shutdown")
    print(f"PASS {level.upper()} recovered membership and data after another cold boot", flush=True)


def run(args, work, log):
    system = WRITER["VOLUMES"]["stage_system"](args.images, work, args.layout_helper, args.libcrypto)
    root = work / "root.ext4"
    debugfs = FIXTURE["debugfs"]
    debugfs(root, "rm /bin/busybox", write=True)
    debugfs(root, f"write {args.busybox.resolve()} /bin/busybox", write=True)
    debugfs(root, "set_inode_field /bin/busybox mode 0100755", write=True)
    for name in ("storage-raid-assemble", "storage-raid-replace"):
        target = f"/usr/libexec/revival/{name}"
        debugfs(root, f"write {HERE / name} {target}", write=True)
        debugfs(root, f"set_inode_field {target} mode 0100755", write=True)
    with system.open("r+b") as output, root.open("rb") as filesystem:
        output.seek(MIB)
        shutil.copyfileobj(filesystem, output)
    command = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
        "-kernel", str(args.images / "zImage"), "-dtb", str(args.images / "versatile-pb.dtb"),
        "-drive", f"file={system},if=scsi,format=raw", "-audio", "none",
        "-append", "root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200",
        "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile=",
        "-device", "lsi53c895a,id=fixture",
    ]
    for index in range(2):
        member = work / f"member-{index}.raw"
        FIXTURE["mbr_disk"](member, 32 * MIB, [(0, 0, 0), (0, 0, 0), (0xfd, 2048, MEMBER_SECTORS)])
    blank = work / "replacement.raw"
    with blank.open("xb") as disk:
        disk.truncate(80 * MIB)

    def device(image, index, serial):
        return ["-drive", f"id=md{index},file={image},format=raw,if=none",
                "-device", f"scsi-hd,bus=fixture.0,drive=md{index},serial={serial}"]

    if args.module_tree:
        level, count = args.profile.split("-")
        replaced = int(count) - 1
        replacement_disk = f"/dev/sd{'bcde'[replaced]}"
        modules = NATIVE["modules_for"](level)
        payload = work / "modules"
        payload.mkdir()
        for module in modules:
            shutil.copyfile(args.module_tree / module, payload / Path(module).name)
        modules_image = work / "modules.ext4"
        subprocess.run(["mkfs.ext4", "-Fq", "-d", payload, modules_image, "16M"], check=True)
        disks = []
        for index in range(4):
            image = work / f"secondary-{index}.raw"
            with image.open("xb") as disk:
                disk.truncate(40 * MIB)
            disks.append(device(image, index, f"REVIVAL-SECONDARY-{index}"))
        with_modules = device(modules_image, 5, "REVIVAL-MODULES")
        saved = {}
        FIXTURE["boot"](args.qemu, command + sum(disks, []) + with_modules,
                        log, lambda guest: original_volume(guest, args.profile, modules, saved))
        disks[replaced] = device(blank, replaced, NEW_SERIAL)
        recovered = command + sum(disks, []) + with_modules
        FIXTURE["boot"](args.qemu, recovered, log, lambda guest: restore_volume(guest, modules, saved, replacement_disk))
        FIXTURE["boot"](args.qemu, recovered, log, lambda guest: normal_volume(guest, modules, level))
        return
    surviving = device(work / "member-0.raw", 0, SERIALS[0])
    failed = device(work / "member-1.raw", 1, SERIALS[1])
    replacement = device(blank, 2, NEW_SERIAL)
    FIXTURE["boot"](args.qemu, command + surviving + failed, log, original_boot)
    recovered = command + surviving + replacement
    if args.interrupt:
        for check in (before_add, stop_rebuild, resume_rebuild):
            FIXTURE["boot"](args.qemu, recovered, log, check)
    else:
        limits = []
        for index, sectors in enumerate((None, None, MEMBER_SECTORS - 1, MEMBER_SECTORS), start=3):
            disk = work / f"limit-{index}.raw"
            with disk.open("xb") as image:
                image.truncate((32 if index == 3 else 40) * MIB)
            if sectors:
                subprocess.run(["sfdisk", "--quiet", str(disk)], text=True, check=True,
                               input=f"label: gpt\n3 : start=2048, size={sectors}, type=raid\n")
            limits.extend(device(disk, index, f"REVIVAL-LIMIT-{index}"))
            if index == 4:
                limits[-1] += ",logical_block_size=4096,physical_block_size=4096"
        FIXTURE["boot"](args.qemu, recovered + limits, log, restoration_boot)
    FIXTURE["boot"](args.qemu, recovered, log, final_boot)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--console", required=True, type=Path)
    parser.add_argument("--layout-helper", required=True, type=Path)
    parser.add_argument("--libcrypto", required=True, type=Path)
    parser.add_argument("--busybox", required=True, type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--module-tree", type=Path, help="qualify a registered volume with the guest kernel modules")
    parser.add_argument("--profile", default="raid5-3", choices=("raid5-3", "raid6-4", "raid10-4"))
    modes.add_argument("--interrupt", action="store_true", help="qualify interrupted RAID1 replacement")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-raid-replacement-") as directory, args.console.open("w") as log:
        run(args, Path(directory), log)


if __name__ == "__main__":
    main()
