#!/usr/bin/env python3
"""Exercise storage layout only on disposable virtual drives behind QEMU's SCSI controller."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import tempfile
import time

import pexpect

REPO = Path(__file__).resolve().parents[3]
shell = runpy.run_path(str(REPO / "buildroot/phase5/test-services-qemu.py"))["shell"]

# Replace only the policy/consumer lifecycle for these writer tests. The MD
# assembly, signatures, ext4, metadata removal and partition writes are real.
MANAGED_FIXTURE = """#!/bin/sh
set -eu
state=/var/lib/revival-state
hold=$state/storage-layout-hold
pending=$state/storage-layout-integrity-pending
owner=/run/revival-raid-startup.owner
data=/srv/revival/data
umask 077
read -r _ old_md old_fs _ < "$state/raid-startup"
[ "$2:$3" = "$old_md:$old_fs" ]
case "$1" in
mount)
    [ ! -e "$pending" ]
    if [ -e "$hold" ]; then
        read -r _ _ _ a _ b _ < "$hold"
    else
        a=sdd b=sde
    fi
    mdadm --assemble --readonly --uuid="$old_md" /dev/md0 "/dev/${a}3" "/dev/${b}3"
    mount -t ext4 -o ro,noload /dev/md0 "$data"
    printf '%s %s %s %s\\n' "$(cat /sys/class/block/md0/diskseq)" "$(cat /sys/class/block/md0/dev)" "$old_md" \\
        "$(awk -v path="$data" '$5==path {print $1}' /proc/self/mountinfo)" > "$owner"
    rm -f "$hold"
    ;;
unmount)
    set -- /sys/class/block/md0/slaves/*
    a=${1##*/} b=${2##*/}
    a=${a%3} b=${b%3}
    { umount /run/side-view || ! grep -q ' /run/side-view ' /proc/self/mountinfo; }
    umount "$data"
    mdadm --stop /dev/md0
    printf '%s %s %s %s %s %s %s\\n' "$old_md" "$old_fs" "$(cat /proc/sys/kernel/random/boot_id)" \\
        "$a" "$(cat "/sys/class/block/$a/diskseq")" "$b" "$(cat "/sys/class/block/$b/diskseq")" > "$hold"
    rm -f "$owner"
    ;;
adopt)
    [ -s "$pending" ]
    read -r _ _ boot a seq_a b seq_b < "$hold"
    if [ "$#" -eq 7 ]; then
        a=$6 b=$7
        seq_a=$(cat "/sys/class/block/$a/diskseq")
        seq_b=$(cat "/sys/class/block/$b/diskseq")
    fi
    printf 'readonly %s %s test-a test-b\\n' "$4" "$5" > "$state/raid-startup"
    printf '%s %s %s %s %s %s %s\\n' "$4" "$5" "$boot" "$a" "$seq_a" "$b" "$seq_b" > "$hold"
    ;;
*) exit 2 ;;
esac
"""


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def test(args, work):
    before = digest(args.disk)
    dtb = work / "seeded.dtb"
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    assert tree.count("\tchosen {") == 1 and "rng-seed" not in tree
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"],
                   input=tree, text=True, check=True)

    content = work / "fixture"
    content.mkdir()
    shutil.copy(args.binary, content / "storage-layout")
    (content / "storage-layout").chmod(0o755)
    (content / "storage-layout-managed").write_text(MANAGED_FIXTURE)
    (content / "storage-layout-managed").chmod(0o755)
    fixture = work / "tool-disk.raw"
    subprocess.run(["mke2fs", "-q", "-F", "-t", "ext4", "-d", content, fixture, "32M"], check=True)
    cli = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
           "-audio", "none", "-monitor", "none", "-snapshot", "-kernel", str(args.kernel),
           "-dtb", str(dtb), "-drive", f"file={args.disk},if=scsi,format=raw",
           "-drive", f"file={fixture},if=scsi,format=raw",
           "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
           "-nic", "none"]
    for name in ("single", "pair-a", "pair-b", "standalone", "failing-tool", "replacement-a", "replacement-b"):
        member = work / name
        with member.open("xb") as stream:
            stream.truncate(80 * 1024**2)
        cli += ["-drive", f"file={member},if=scsi,format=raw"]

    with args.log.open("w") as log:
        guest = pexpect.spawn(str(args.qemu), cli, timeout=45, encoding="utf-8", codec_errors="replace")
        guest.logfile_read = log

        def operation(action, body=None, code=0):
            request = "" if body is None else "(printf '%s' " + shlex.quote(json.dumps(body)) + ") | "
            response = shell(guest, f"{request}/run/storage-layout {action} >/run/result; "
                             f"result=$?; cat /run/result; test \"$result\" = {code}")
            return json.loads(next(line for line in response.splitlines() if line.startswith("{")))

        def find(status, name):
            return next(disk for disk in status["disks"] if disk["device"] == f"/dev/{name}")

        def choice(status, mode):
            return next(item for item in status["choices"] if item["mode"] == mode)

        def md_array(status, device):
            return next(array for array in status["arrays"] if array["device"] == device)

        def plan(mode, *disks, code=0, **other):
            state = operation("status")
            return operation("plan", {"revision": state["revision"], "mode": mode,
                                      "disks": [find(state, disk)["id"] for disk in disks], **other}, code=code)

        def commit(plan_ready):
            signed = {key: plan_ready[key] for key in ("plan_id", "confirmation")}
            accepted = operation("commit", signed)
            assert accepted["job"]["id"] == signed["plan_id"], accepted
            for _ in range(50):
                job = operation("status")["job"]
                if job["phase"] in ("partial", "prepared"):
                    assert job["phase"] == "prepared", job
                    operation("commit", signed, code=3)
                    return job
                time.sleep(0.35)
            raise AssertionError("storage job did not finish")

        try:
            guest.expect(r"# $")
            shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && "
                  "mount -t tmpfs tmpfs /run && /usr/sbin/revival-state start && "
                  "mkdir /run/tools && mount -t ext4 -o ro,noload /dev/sdb /run/tools && "
                  "cp /run/tools/storage-layout /run/storage-layout && chmod 0755 /run/storage-layout && "
                  "command -v mke2fs && command -v e2fsck && command -v mdadm && "
                  "test -x /sbin/modprobe && test -b /dev/sdi")
            initial = operation("status")
            assert initial["controller"] == "ready", initial
            assert initial["arrays"] == [] and not initial["arrays_truncated"], initial
            assert find(initial, "sda")["protection"] == "system", initial
            assert find(initial, "sdb")["protection"] == "mounted", initial
            assert not find(initial, "sdc")["protection"], initial
            raw_ids = [find(initial, f"sd{disk}")["id"] for disk in "cdefghi"]
            for mode in ("partition-only", "single-ext4", "raid1-pair"):
                assert choice(initial, mode)["candidates"] == raw_ids, initial
            assert choice(initial, "raid1-pair")["raid"] == {"level": "raid1", "metadata": "1.0",
                "tolerated_failures": 1, "matching": "logical_sector_bytes"}, initial
            assert choice(initial, "format-partition")["candidates"] == [], initial
            shell(guest, "printf 'md_lab\\n' > /sys/module/md_mod/parameters/new_array && test -d /sys/block/md_lab/md")
            reserved = operation("status")
            assert all(mode["reason"] == "active_md_or_swap" and not mode["available"] for mode in reserved["choices"]), reserved
            plan("partition-only", "sdc", code=4)
            shell(guest, "printf 'clear\\n' > /sys/block/md_lab/md/array_state && "
                  "for attempt in 1 2 3 4 5; do test ! -d /sys/block/md_lab/md && break; sleep 1; done && "
                  "test ! -d /sys/block/md_lab/md")
            print("PASS named Linux MD device blocks preparation just like numbered MD devices")
            inspect = operation("inspect", {"revision": initial["revision"], "disk": find(initial, "sdc")["id"]})
            assert inspect["signatures"] == [], inspect
            plan("partition-only", "sda", code=2)
            operation("inspect", {"revision": "a" * 64, "disk": find(initial, "sdc")["id"]}, code=3)
            proposed = plan("partition-only", "sdc")
            operation("commit", {"plan_id": proposed["plan_id"], "confirmation": "a" * 12}, code=3)
            shell(guest, "test ! -b /dev/sdc1 && umask 077 && exec 7>/run/revival-storage-layout-power.lock && flock -n 7")
            operation("commit", {key: proposed[key] for key in ("plan_id", "confirmation")}, code=3)
            shell(guest, "flock -u 7 && exec 7>&-")
            commit(proposed)
            shell(guest, "test -b /dev/sdc1 && test ! -b /dev/sdc2")
            after_partition = operation("status")
            assert choice(after_partition, "partition-only")["candidates"] == raw_ids[1:], after_partition
            assert choice(after_partition, "format-partition")["candidates"] == raw_ids[:1], after_partition
            assert find(after_partition, "sdc")["format_partitions"] == [[1, proposed["layout"][0]["size_bytes"]]], after_partition
            prepared = commit(plan("format-partition", "sdc", partition=1))
            assert prepared["filesystem_uuid"], prepared
            shell(guest, "mkdir /run/result-fs && mount -o ro,noload /dev/sdc1 /run/result-fs && "
                  "test -d /run/result-fs/lost+found && umount /run/result-fs")
            plan("format-partition", "sdc", partition=1, code=3)
            print("PASS protected media, stale inventory/token, GPT p1 and separate ext4 formatting")

            one_step = commit(plan("single-ext4", "sdf"))
            assert one_step["filesystem_uuid"], one_step
            shell(guest, "test -b /dev/sdf1 && e2fsck -fn /dev/sdf1")
            print("PASS single-step GPT + verified ext4 on a distinct virtual disk")

            mirrored = plan("raid1-pair", "sdd", "sde")
            assert all(part["partition"] == 3 for part in mirrored["layout"]), mirrored
            result = commit(mirrored)
            assert result["array_uuid"] and result["filesystem_uuid"], result
            shell(guest, "test -b /dev/sdd3 && test -b /dev/sde3 && test ! -b /dev/sdd1 && "
                  "mdadm --examine /dev/sdd3 | grep -q 'Version : 1.0' && "
                  "mdadm --examine /dev/sde3 | grep -q 'Raid Level : raid1' && "
                  "! grep -Eq '^md[0-9].*:' /proc/mdstat && "
                  "mdadm --assemble --readonly /dev/md0 /dev/sdd3 /dev/sde3 && "
                  "mount -o ro,noload /dev/md0 /run/result-fs && test -d /run/result-fs/lost+found && "
                  "umount /run/result-fs && mdadm --stop /dev/md0")
            shell(guest, "test ! -e /var/lib/revival-state/raid-startup")
            print("PASS RAID1 p3 / metadata 1.0, initial sync, ext4 and explicit no automatic adoption")

            shell(guest, "touch /var/lib/revival-state/raid-startup")
            policy = operation("status")
            assert all(mode["reason"] == "existing_data_policy" for mode in policy["choices"]), policy
            assert all(not mode["candidates"] for mode in policy["choices"]), policy
            plan("partition-only", "sdg", code=4)
            shell(guest, "rm /var/lib/revival-state/raid-startup")
            shell(guest, "printf '#!/bin/sh\nexit 8\n' >/run/fail-mke2fs && "
                  "chmod 0700 /run/fail-mke2fs && mount --bind /run/fail-mke2fs /sbin/mke2fs")
            failing = plan("single-ext4", "sdg")
            signed = {key: failing[key] for key in ("plan_id", "confirmation")}
            operation("commit", signed)
            for _ in range(30):
                partial = operation("status")["job"]
                if partial["phase"] == "partial":
                    break
                time.sleep(0.35)
            assert partial["phase"] == "partial" and partial["failed_stage"] == "formatting", partial
            assert "filesystem_uuid" not in partial, partial
            operation("commit", signed, code=3)
            shell(guest, "umount /sbin/mke2fs && test -b /dev/sdg1")
            print("PASS preserved old data policy, shutdown exclusion and recorded partial format failure")

            old_md, old_fs = result["array_uuid"], result["filesystem_uuid"]
            shell(guest, "mkdir /run/lifecycle /run/side-view && "
                  "cp -a /usr/libexec/revival/. /run/lifecycle && cp /run/tools/storage-layout-managed /run/lifecycle/ && "
                  "mount --bind /run/lifecycle /usr/libexec/revival && umask 077 && "
                  f"printf 'readonly {old_md} {old_fs} test-a test-b\\n' > /var/lib/revival-state/raid-startup && "
                  f"/usr/libexec/revival/storage-layout-managed mount {old_md} {old_fs} && "
                  "mount --bind /srv/revival/data /run/side-view")
            mounted = operation("status")
            assert mounted["managed"]["state"] == "mounted" and choice(mounted, "unmount-managed")["available"], mounted
            array = md_array(mounted, "/dev/md0")
            assert array["uuid"].replace("-", "") == old_md.replace(":", "") and array["level"] == "raid1", array
            assert array["member_count"] == 2 and array["degraded"] == 0, array
            assert array["sync_action"] == "idle" and array["mounted"], array
            assert set(array["mountpoints"]) == {"/srv/revival/data", "/run/side-view"}, array
            assert {member["device"] for member in array["members"]} == {"/dev/sdd3", "/dev/sde3"}, array
            assert {member["slot"] for member in array["members"]} == {0, 1}, array
            assert all(member["state"] == "in_sync" for member in array["members"]), array
            wrong_md = "11111111:22222222:33333333:44444444"
            for record in ("/var/lib/revival-state/raid-startup", "/run/revival-raid-startup.owner"):
                saved = f"/run/{Path(record).name}.before"
                shell(guest, f"cp -p {record} {saved} && sed 's/{old_md}/{wrong_md}/' {saved} > {record}")
            mismatch = operation("status")
            assert mismatch["managed"]["state"] == "unavailable", mismatch
            assert not choice(mismatch, "unmount-managed")["available"], mismatch
            assert md_array(mismatch, "/dev/md0")["uuid"] == array["uuid"], mismatch
            shell(guest, "cp -p /run/raid-startup.before /var/lib/revival-state/raid-startup && "
                  "cp -p /run/revival-raid-startup.owner.before /run/revival-raid-startup.owner")
            plan("format-managed", format_profile="quick", code=4)
            assert len(plan("unmount-managed")["layout"]) == 2
            commit(plan("unmount-managed"))
            detached = operation("status")
            assert detached["managed"]["state"] == "unmounted", detached
            assert detached["arrays"] == [], detached
            assert choice(detached, "format-managed")["format_profiles"] == ["quick", "thorough"], detached

            check_media = choice(detached, "format-managed")["check_media"]
            format_plan = plan("format-managed", format_profile="quick", check_media=check_media)
            assert format_plan["check_media"] == check_media
            formatted = commit(format_plan)
            assert formatted["array_uuid"] == old_md and formatted["filesystem_uuid"] != old_fs, formatted
            commit(plan("mount-managed"))
            shell(guest, "test -d /srv/revival/data/lost+found")
            commit(plan("unmount-managed"))
            same = plan("recreate-managed", "sde", "sdd", format_profile="thorough")
            assert same["partition_table"] == "unchanged" and not same["replacement_members"], same
            recreated = commit(same)
            assert recreated["array_uuid"] != old_md and recreated["filesystem_uuid"] != formatted["filesystem_uuid"], recreated

            shell(guest, "sha256sum /dev/sdd /dev/sde > /run/original-members")
            ready = operation("status")
            groups = choice(ready, "recreate-managed")["candidate_groups"]
            assert groups == [[find(ready, disk)["id"] for disk in pair] for pair in [("sde", "sdd"), ("sdh", "sdi")]], ready
            plan("recreate-managed", "sdh", "sdd", format_profile="thorough", code=2)
            alternate = plan("recreate-managed", "sdh", "sdi", format_profile="quick")
            assert alternate["partition_table"] == "gpt" and alternate["replacement_members"], alternate
            replacement = commit(alternate)
            assert replacement["array_uuid"] != recreated["array_uuid"], replacement
            shell(guest, "sha256sum -c /run/original-members && test -b /dev/sdh3 && test -b /dev/sdi3")
            commit(plan("mount-managed"))
            shell(guest, "mkdir '/run/second array' && "
                  "mdadm --assemble --readonly --run /dev/md7 /dev/sdd3 && "
                  "mount -t ext4 -o ro,noload /dev/md7 '/run/second array'")
            multiple = operation("status")
            assert {array["device"] for array in multiple["arrays"]} == {"/dev/md0", "/dev/md7"}, multiple
            assert md_array(multiple, "/dev/md0")["uuid"].replace("-", "") == replacement["array_uuid"].replace(":", ""), multiple
            second = md_array(multiple, "/dev/md7")
            assert second["uuid"] and second["uuid"] != md_array(multiple, "/dev/md0")["uuid"], second
            assert second["level"] == "raid1" and second["member_count"] == 2 and second["degraded"] == 1, second
            assert len(second["members"]) == 1 and second["members"][0]["device"] == "/dev/sdd3", second
            assert second["mounted"] and second["mountpoints"] == ["/run/second array"], second
            assert not multiple["arrays_truncated"], multiple
            shell(guest, "for n in 1 2 3 4; do mkdir \"/run/md-alias-$n\" && "
                  "mount --bind '/run/second array' \"/run/md-alias-$n\" || exit 1; done")
            bounded = md_array(operation("status"), "/dev/md7")
            assert bounded["mounted"] and len(bounded["mountpoints"]) == 4 and bounded["mountpoints_truncated"], bounded
            shell(guest, "for n in 1 2 3 4; do umount \"/run/md-alias-$n\" || exit 1; done")
            shell(guest, "umount '/run/second array' && mdadm --stop /dev/md7 && sha256sum -c /run/original-members")
            print("PASS passive inventory of simultaneous managed and degraded RAID1 arrays with mount aliases")
            commit(plan("unmount-managed"))

            failing_format = plan("format-managed", format_profile="thorough")
            shell(guest, "mount --bind /run/fail-mke2fs /sbin/mke2fs")
            operation("commit", {key: failing_format[key] for key in ("plan_id", "confirmation")})
            for _ in range(50):
                failure = operation("status")
                if failure["job"]["phase"] == "partial":
                    break
                time.sleep(0.35)
            assert failure["job"]["failed_stage"] == "formatting" and failure["managed"]["integrity_pending"], failure
            plan("mount-managed", code=4)
            print("PASS managed mount, unmount with bind, ext4 modes, same/new RAID members, excluded disk hashes and persistent recovery guard")
        finally:
            guest.close(force=True)

    assert digest(args.disk) == before, "source disk changed despite QEMU snapshot"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("qemu", "kernel", "dtb", "dtc", "disk", "log", "binary"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    with tempfile.TemporaryDirectory(prefix="revival-storage-layout-qemu-") as temporary:
        test(parser.parse_args(), Path(temporary))
