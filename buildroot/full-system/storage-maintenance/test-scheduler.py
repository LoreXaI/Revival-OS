#!/usr/bin/env python3
"""Exercise scheduled maintenance against isolated MD/ATA and clock fixtures."""

from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
POLICY = HERE.parent / "storage-policy"
BOOT = "a1b2c3d4-0102-4344-8192-010203040506"


def write(path, line, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(line)
    path.chmod(mode)


def executable(path, body):
    write(path, "#!/bin/sh\nset -eu\n" + body, 0o700)


def exercise(work, busybox, volume_tests=False, rollback=False, park=None):
    run = work / "run"
    state = work / "state"
    array = work / "sys/class/block/md_prova"
    md = array / "md"
    journal = state / "storage-maintenance-journal"
    runtime = run / "revival-storage-maintenance"
    status = runtime / "status.json"
    workload = runtime / "workload.json"
    trace = work / "calls"
    notices = work / "notices"
    boot = work / "proc/sys/kernel/random/boot_id"
    policy = state / "storage-maintenance"
    gate = run / "revival-storage-protection/gate"

    def fixture_source(name, source, substitutions):
        data = source.read_text()
        for deployed, fixture in substitutions:
            assert deployed in data, deployed
            data = data.replace(deployed, str(fixture))
        target = work / name
        write(target, data)
        return target

    topology = fixture_source("topology", POLICY / "storage-topology.sh", [
        ('[ -b "$dev/${disk##*/}" ]', '[ -f "$dev/${disk##*/}" ]'),
    ])
    settings = fixture_source("settings", POLICY / "storage-settings.sh", [
        ("/var/lib/revival-state/storage-maintenance", policy),
        ("/usr/lib/revival/storage-defaults.tsv", POLICY / "defaults.tsv"),
        ("/usr/sbin/revival-state require", f"{work}/require require"),
        ("ls -ldn -- ", f"{work}/owners "),
    ])
    smart = fixture_source("smart", POLICY / "storage-smart.sh", [
        ("timeout -k 1 4 smartctl", f"{work}/smartctl"),
        ("ls -ldn -- ", f"{work}/owners "),
    ])
    protection = fixture_source("protection", HERE.parent / "storage-protection/storage-protection.sh", [
        ("/run/revival-storage-protection", gate.parent),
        ("0:0:1:644", f"{os.geteuid()}:{os.getegid()}:1:644"),
        ("/proc/uptime", work / "proc/uptime"),
    ])
    sysfs_record = work / "sysfs-mountinfo"
    sysfs_before = "8 2 0:7 / /sys rw,relatime - sysfs sysfs ro\n"
    write(sysfs_record, sysfs_before)
    common = fixture_source("raid-common", HERE.parent / "storage-layout/storage-raid-common.sh", [
        ("/proc/self/mountinfo", sysfs_record), ("mount -o ", f"{work}/fixture-mount -o "),
    ])
    executable(work / "fixture-mount", f"""
test "$1:$3" = "-o:/sys"
case "$2" in
    remount,rw,relatime)
        test ! -e '{work}/sysfs-blocked'
        mount=rw super=rw ;;
    remount,ro,relatime)
        test ! -e '{work}/restore-blocked'
        if [ -e '{work}/restore-once' ]; then rm '{work}/restore-once'; exit 1; fi
        mount=ro super=ro ;;
    remount,bind,rw,relatime) mount=rw super=ro ;;
    *) exit 1 ;;
esac
echo "8 2 0:7 / /sys $mount,relatime - sysfs sysfs $super" >'{sysfs_record}'
""")
    volumes = fixture_source("volumes", HERE.parent / "storage-layout/storage-volumes", [
        ("/var/lib/revival-state", state), ("/usr/sbin/revival-state require", f"{work}/require require"),
        ("/sys/", f"{work}/sys/"), ("/run/", f"{run}/"), ("/proc/self/mountinfo", work / "proc/self/mountinfo"),
        ("id -u", "printf 0"), ("ls -ldn -- ", f"{work}/owners "),
        ("node_matches() {", "node_matches() { return 0; }\nunused_node_matches() {"),
    ])
    volumes.chmod(0o700)
    executable(work / "bbl", f"""
test "$1" = bbl && test -d "$2" || exit 4
if test -f '{work}/bbl-rc'; then exit "$(cat '{work}/bbl-rc')"; fi
exit 0
""")
    substitutions = [
        ("/usr/sbin/revival-storage-health-c", work / "bbl"),
        ("run=/run", f"run={run}"), ("sys=/sys", f"sys={work}/sys"),
        ("dev=/dev", f"dev={work}/dev"), ("proc=/proc", f"proc={work}/proc"),
        ("state=/var/lib/revival-state", f"state={state}"), ("id -u", "printf 0"),
        ("/usr/lib/revival/storage-topology.sh", topology),
        ("/usr/libexec/revival/storage-volumes", volumes),
        ("/usr/lib/revival/storage-settings.sh", settings),
        ("/usr/lib/revival/storage-smart.sh", smart),
        ("/usr/lib/revival/storage-protection.sh", protection),
        ("/usr/libexec/revival/storage-maintenance-sync", f"{work}/sync"),
        ("/usr/libexec/revival/storage-maintenance-md", f"{work}/md-observer"),
        ("/usr/libexec/revival/storage-raid-common.sh", common),
        ("/usr/libexec/revival/storage-event", f"{work}/event"),
        ("/usr/libexec/revival/workload-observe", f"{work}/observe"),
        ("/usr/sbin/revival-state require", f"{work}/require require"),
        ("ls -ldn -- ", f"{work}/owners "),
        ("sleep 2", f"{work}/sample-window"), ("date -u", f"{work}/clock"),
        ("workload_identity() {\n", f"""workload_identity() {{
    if [ -e '{work}/observation-race' ]; then
        if [ -s '{work}/observation-race' ]; then
            echo 42 >'{work}/sys/block/sdb/diskseq'
        fi
        echo snapshot >'{work}/observation-race'
    fi
"""),
    ]
    script = fixture_source("scheduler", HERE / "revival-storage-maintenance", substitutions)
    if rollback:
        v1 = subprocess.check_output(["git", "show",
            "32ab10b0c83cac16a5feedd59edd013185afb8ad:buildroot/full-system/storage-maintenance/revival-storage-maintenance"],
            cwd=HERE)
        assert hashlib.sha256(v1).hexdigest() == "57aa7da59f450755ad8d27bb67afc2d1006dead4fb3282002c7d3b846572793d"
        (work / "v1").write_bytes(v1)
        new_script = script
        old_script = script = fixture_source("scheduler-v1", work / "v1", substitutions)
    executable(work / "require", f'test "$1" = require && test -f "{work}/verified"\n')
    # Keep the production major:minor check. Only ls sees synthetic block
    # numbers, so the node and sysfs can disagree during a hotplug race.
    executable(work / "owners", """
if [ -f "$1.block-number" ]; then
    IFS=: read -r major minor < "$1.block-number"
    printf 'brw-rw---- 1 0 0 %s, %s\\n' "$major" "$minor"
else
    ls -ldn -- "$@" | awk '{$3=0; $4=0; print}'
fi
""")
    executable(work / "clock", f'if [ "$1" = -d ]; then exec "{busybox}" date -u "$@"; fi\ncat "{work}/clock-value"\n')
    executable(work / "sample-window", f"""
# A real flock from an independent descriptor must be possible during sampling.
exec 6>'{run}/revival-raid-startup.lock'
flock -n 6
if [ -f '{work}/sample-takeover' ]; then
    read -r change < '{work}/sample-takeover'
    rm '{work}/sample-takeover'
    case "$change" in
        recovery) echo recover > '{md}/sync_action' ;;
        replace) echo 99 > '{work}/sys/block/sdb/diskseq' ;;
        stale) echo 8:255 > '{work}/dev/sdg.block-number' ;;
        shutdown) touch '{run}/revival-supervision/shutdown' ;;
        hold)
            touch '{work}/external-storage-lock'
            (sleep 2) </dev/null >/dev/null 2>&1 8>&- & ;;
        *) exit 1 ;;
    esac
fi
if [ -f '{work}/replacement-policy' ]; then
    mv -f '{work}/replacement-policy' '{policy}'
fi
if [ -f '{work}/disk-plan' ]; then
    read -r progress busy weighted < '{work}/disk-plan'
    for disk in sdb sdc; do
        path='{work}'/sys/block/"$disk"/stat
        awk -v progress="$progress" -v busy="$busy" -v weighted="$weighted" '
            {{$1+=progress; $3+=8*progress; $10+=busy; $11+=weighted; print}}
        ' "$path" > "$path.new"
        mv "$path.new" "$path"
    done
fi
if [ -f '{work}/network-plan' ]; then
    while read -r port key amount; do
        printf '%s\\n' "$amount" > '{work}'/sys/class/net/"$port"/statistics/"$key"_bytes
    done < '{work}/network-plan'
    rm -f '{work}/network-plan'
fi
read -r cpu user nice system idle wait irq softirq steal rest < '{work}/proc/stat'
if [ -f '{work}/busy-cpu' ]; then
    user=$((user + 160))
    idle=$((idle + 40))
    rm '{work}/busy-cpu'
else
    idle=$((idle + 200))
fi
printf '%s %s %s %s %s %s %s %s %s 0 0\\n' \\
    "$cpu" "$user" "$nice" "$system" "$idle" "$wait" "$irq" "$softirq" "$steal" > '{work}/proc/stat'
""")
    executable(work / "observe", f"""
if [ -e '{work}/observer-fail' ]; then printf '{{'; exit 1; fi
if [ "$#" -gt 0 ]; then
    case "$*" in "md_prova sdb sdc 21 10 11"|"md_prova 21") ;; *) exit 1 ;; esac
    if [ ! -e '{work}/external-storage-lock' ]; then
        exec 6>'{run}/revival-raid-startup.lock'
        flock -n 6
    fi
    exec 5<'{state}'
    flock -n 5
fi
printf '{{"devices":"%s"}}\\n' "$*"
""")
    executable(work / "sync", f"printf 'sync\n' >> '{trace}'\n")
    executable(work / "event", f"printf '%s\n' \"$*\" >> '{notices}'\n")
    executable(work / "md-observer", f"""
if [ "$1" != running ]; then grep -q 'rw,relatime - sysfs sysfs rw$' '{sysfs_record}'; fi
case "$1" in
    start)
        echo "$2" > "${{3%/*}}/observed-array"
        printf 'check\\n' > "$2/sync_action"
        test ! -e '{work}/lose-ack' ;;
    running)
        array=$(cat "${{2%/*}}/observed-array")
        test -f "$2" && test ! -s "$2" && test "$(cat "$array/sync_action")" = check ;;
    cancel)
        test -p "$2" && test ! -e '{work}/external-check' || exit 1
        array=$(cat "${{2%/*}}/observed-array")
        printf 'idle\\n' > "$array/sync_action"
        ;;
    *) exit 1 ;;
esac
""")
    executable(work / "smartctl", f"""
[ "$1:$2:$3:$4" = '-d:sat,16:-n:standby,90,91' ] || exit 2
shift 4
for target do :; done
disk=${{target##*/}}
printf '%s %s %s\n' "$1" "${{2:-}}" "$disk" >> '{trace}'
mode=$(cat '{work}'/"$disk-mode")
case "$mode" in
    standby) printf '%s\n' 'Device is in STANDBY mode, exit(90)'; exit 90 ;;
    unsupported) exit 91 ;;
esac
if [ "$#" = 1 ]; then
    printf '%s\n' 'Device is in ACTIVE or IDLE mode'
    exit 0
fi
if [ "$1" = -b ]; then
    test "$2:$3:$4" = exit:-l:xselftest,selftest
    log='{work}'/"$disk-log"
    request='{work}'/"$disk-test"
    if [ "$mode" = passed ] && [ -f "$request" ]; then
        type=$(cat "$request")
        if [ "$type" = short ]; then type=Short; else type=Extended; fi
        {{
            printf '# 1 %s offline Completed without error 00%% 1234 -\\n' "$type"
            if [ -f "$log" ]; then awk '{{$2++; print}}' "$log"; fi
        }} > "$log.new"
        mv "$log.new" "$log"
        rm "$request"
    fi
    printf '%s\\n' 'SMART Self-test log structure revision number 1'
    if [ -f "$log" ]; then cat "$log"; else printf '%s\\n' 'No self-tests have been logged.'; fi
    exit 0
fi
if [ "$1" = -t ]; then
    test "$mode" = passed
    printf '%s\\n' "$2" > '{work}'/"$disk-test"
    printf '%s\n' running > '{work}'/"$disk-mode"
    printf '%s\n' 'Testing has begun.'
    exit 0
fi
test "$1:$2" = -H:-c
case "$mode" in
    passed) code=0 ;;
    running) code=249 ;;
    failed) code=112 ;;
    interrupted) code=32 ;;
    *) exit 2 ;;
esac
printf '%s\n' 'SMART overall-health self-assessment test result: PASSED'
printf '%s\n' 'Short self-test routine' 'recommended polling time:        (   2) minutes.' \
    'Extended self-test routine' 'recommended polling time:        ( 471) minutes.'
if [ "$code" = 249 ] && [ "${{3:-}}" = -A ]; then
    printf '%s\n' '194 Temperature_Celsius 0x0022 105 105 000 Old_age Always - 33'
    printf 'Self-test execution status:      ( 249) Self-test routine in progress...\n'
    exit 0
fi
printf 'Self-test execution status:     ( %s) fixture\n' "$code"
""")

    def admin(op, result, rc=0, kind="smart-short"):
        args = [busybox, "sh", script, op]
        if kind is not None:
            args.append(kind)
        proc = subprocess.run(args, capture_output=True, text=True,
                              timeout=10, env=os.environ | {"data_mountpoint": "/srv/fixture/secondary"})
        assert (proc.returncode, proc.stdout.strip()) == (rc, result), proc

    def read_lines():
        return trace.read_text().splitlines() if trace.exists() else []

    def calls():
        return [line for line in read_lines() if line.startswith("-t ")]

    def smart_calls():
        return [line for line in read_lines() if line.startswith(("-t ", "-H "))]

    def settings_for(**values):
        defaults = dict(line.split("\t") for line in (POLICY / "defaults.tsv").read_text().splitlines())
        write(policy, "".join(f"{key}\t{value}\n" for key, value in (defaults | values).items()))

    def epoch(value):
        return int(datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp())

    wall = epoch("2026-12-05T01:49:00")
    uptime = 150
    forced_time = None

    def clock(value):
        nonlocal forced_time
        forced_time = epoch(value)

    def reboot(id="d1b2c3d4-0102-4344-8192-010203040506"):
        nonlocal uptime
        write(boot, id + "\n")
        uptime = 0
        for marker in runtime.glob("quiet-*"):
            marker.unlink()

    def tick(action="tick", expected=0, seconds=300, fresh_protection=True):
        nonlocal uptime, wall, forced_time
        uptime += seconds
        wall = forced_time if forced_time is not None else wall + seconds
        forced_time = None
        year = datetime.fromtimestamp(wall, timezone.utc).year
        write(work / "clock-value", f"{year} {wall}\n")
        write(work / "proc/uptime", f"{uptime}.00 0.00\n")
        if fresh_protection and (not gate.exists() or gate.read_text().endswith(" 0 0 0 0 0\n")):
            write(gate, f"v1 {uptime} 0 0 0 0 0\n")
        if gate.exists():
            gate.chmod(0o644)
            _, stamp, *bits = gate.read_text().split()
            flags = " ".join(bits)
            write(gate.with_name("gate-proof"),
                  f"v1 1 {gate.stat().st_ino} {stamp} {flags} {flags}\n", 0o644)
        result = subprocess.run([busybox, "sh", script, action], capture_output=True, text=True, timeout=30,
                                env=os.environ | {"data_mountpoint": "/srv/fixture/secondary"})
        assert result.returncode == expected, result
        if not (work / "restore-blocked").exists():
            assert sysfs_record.read_text() == sysfs_before
        assert status.stat().st_size < (16384 if volume_tests else 4096)
        return json.loads(status.read_text())

    def job(sample, name):
        return next(item for item in sample["jobs"] if item["job"] == name)

    def raid_complete(mismatches=0, witnessed=False):
        write(md / "last_sync_action", "check\n")
        write(md / "sync_action", "idle\n")
        write(md / "mismatch_cnt", f"{mismatches}\n")
        if mismatches or witnessed:
            outcome = "mismatch" if mismatches else "passed"
            write(runtime / "md-observation", f"{outcome} {mismatches}\n")

    def disk(role, name, driver="ata"):
        path = work / f"sys/devices/mock/{driver}{role}/host/target/0:0:0:0/block/{name}"
        rd = md / f"rd{role}"
        write(path / f"{name}3/partition", "3\n")
        write(path / "queue/rotational", "1\n")
        write(path / "stat", "2 0 20 0 4 0 40 0 0 0 0\n")
        write(path / "diskseq", f"{10 + role}\n")
        write(path / "dev", f"8:{16 * role}\n")
        write(path / "device/power/runtime_status", "active\n")
        write(rd / "state", "in_sync\n")
        (rd / "block").symlink_to(path / f"{name}3")
        (work / "sys/block").mkdir(exist_ok=True)
        (work / "sys/block" / name).symlink_to(path)
        write(work / "dev" / name, "")
        write(work / "dev" / f"{name}.block-number", f"8:{16 * role}\n")
        write(work / f"{name}-mode", "passed\n")
        return path

    write(boot, BOOT + "\n")
    write(work / "proc/stat", "cpu 100 0 0 100 0 0 0 0 0 0\n")
    for port in ("eth0", "eth1"):
        for counter in ("rx", "tx"):
            write(work / f"sys/class/net/{port}/statistics/{counter}_bytes", "100\n")
    clock("2026-12-05T01:49:00")
    assert tick("start")["status"] == "disabled"
    assert not journal.exists() and not read_lines()
    assert json.loads(workload.read_text()) == {"devices": ""}
    write(work / "verified", "")
    write(state / "raid-startup", "fixture\n")
    settings_for(smart_short_enabled="true")
    assert tick()["reason"] == "clock"
    initial = job(tick(), "smart-short")
    short_due = epoch("2026-12-05T02:00:00")
    assert initial["state"] == "scheduled" and initial["reason"] == "activation", initial
    assert initial["next_appointment"] == short_due and initial["last_verified"] is None, initial
    assert tick()["reason"] == "identity"
    write(array / "diskseq", "21\n")
    write(array / "dev", "9:7\n")
    block_ids = work / "sys/dev/block"
    block_ids.mkdir(parents=True)
    (block_ids / "9:7").symlink_to(array)
    write(array / "ro", "0\n")
    for name, value in (("level", "raid1"), ("raid_disks", "2"), ("degraded", "0"),
                        ("sync_action", "idle"), ("array_state", "clean"),
                        ("sync_min", "0"), ("sync_max", "max")):
        write(md / name, value + "\n")
    first = disk(0, "sdb")
    second = disk(1, "sdc")
    original_ids = ("naa.50014ee201230001", "naa.50014ee201230002")
    def identify(left, right):
        for path, wwid in zip((first, second), (left, right)):
            write(path / "device/wwid", wwid + "\n")
    identify(*original_ids)
    mountinfo = work / "proc/self/mountinfo"
    writable = "44 2 9:7 / /srv/fixture/secondary rw - ext4 /dev/md_prova rw\n"
    write(mountinfo, writable)
    options = work / "proc/fs/ext4/md_prova/options"
    errors = work / "sys/fs/ext4/md_prova/errors_count"
    write(options, "rw\nerrors=remount-ro\n")
    write(errors, "0\n")
    owner = run / "revival-raid-write.owner"
    write(owner, "20 9:7 mock-array mock-fs 44\n")
    assert tick()["reason"] == "identity" and not smart_calls()
    uuid = "00000001:00000002:00000003:00000004"
    write(owner, f"21 9:7 {uuid} mock-fs 44\n")
    write(md / "uuid", uuid + "\n")
    if park:
        # A long test started by the installed H3. Freeze both the original
        # producer and the rejected CORE, so reproducing the veto never
        # involves checking out historical versions over the worktree.
        def pinned(name, revision, digest):
            path = "buildroot/full-system/storage-maintenance/revival-storage-maintenance"
            data = subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=HERE)
            assert hashlib.sha256(data).hexdigest() == digest
            source = work / (name + "-source")
            source.write_bytes(data)
            return fixture_source(name, source, substitutions)

        core = script
        old = script = pinned("h3", "0e5b5064e5a1bcd48c7fad2f4c060167e79d7d52",
                             "aa5804586e93d8dbebbea894f48c201006300eb7f68b3a1966896bb417e491d6")
        if park == "--park-veto":
            core = pinned("veto", "2c8d2e9dec0007c3d70df448e4d023299fcb7f7e",
                          "8ad1f38f9e7d6b4c86b0b8c9c5d3a496adc72703094e70ac8e77f93e42d7bae7")
        kind = "smart-long"
        enabled = dict(smart_long_enabled="true", smart_long_day="5", smart_long_hour="5")
        due = epoch("2026-12-05T05:00:00")
        plan = journal / "plan-smart-long"
        proof = journal / "park-smart-long"
        pause = journal / "pause-smart-long"
        members = journal / "members-smart-long"
        bind = runtime / "members-smart-long"
        started = ["-t long sdb"]
        both = started + ["-t long sdc"]
        partial = ["passed", None]

        def step():
            return job(tick(), kind)

        def command(op, rc=0):
            before = smart_calls()
            admin(op, op + "d" if rc == 0 else "", rc, kind)
            assert smart_calls() == before

        def restart(id="e1b2c3d4-0102-4344-8192-010203040506"):
            reboot(id)
            bind.unlink(missing_ok=True)
            assert tick()["reason"] == "clock"
            return step()

        def save(name):
            dest = work.parent / name
            shutil.copytree(work, dest, symlinks=True)
            return dest, uptime, wall, forced_time

        def restore(saved):
            nonlocal uptime, wall, forced_time
            source, uptime, wall, forced_time = saved
            shutil.rmtree(work)
            shutil.copytree(source, work, symlinks=True)

        def split():
            fields = members.read_text().split()
            fields[1] = boot.read_text().strip()
            write(members, " ".join(fields) + "\n")

        settings_for(**enabled)
        assert step()["next_appointment"] == due
        initial = tick(seconds=due + 600 - wall)
        assert initial["reason"] == "settling", initial
        assert tick()["job"] == kind and calls() == started
        write(work / "sdc-mode", "standby\n")
        write(work / "sdb-mode", "passed\n")
        first_done = step()
        assert first_done["members"] == partial and calls() == started, first_done
        script = core
        unsealed = save("legacy")
        command("pause")
        assert proof.is_file() and pause.is_file()
        write(work / "sdc-mode", "passed\n")
        ready = restart()
        assert ready["members"] == partial and ready["paused"], ready
        saved = save("suspended")

        if park == "--park-veto":
            for case in ("good", "missing", "split", "inverse"):
                restore(saved)
                if case == "missing":
                    proof.unlink()
                if case == "split":
                    split()
                if case == "inverse":
                    script = old
                else:
                    command("resume")
                waiting = step()
                if case == "split":
                    assert waiting["members"] == partial, waiting
                step()
                assert pause.exists() == (case == "inverse")
                assert calls() == (both if case == "good" else started * 2), (case, calls())
                print("2c8d2e9d", case, calls(), flush=True)
            print("REPRODUCED veto and unsafe H3 rollback")
            return

        def change(path, index, value):
            fields = path.read_text().split()
            fields[index] = value
            write(path, " ".join(fields) + "\n")

        def change_uuid():
            other = "00000009:00000002:00000003:00000004"
            write(md / "uuid", other + "\n")
            write(owner, f"21 9:7 {other} mock-fs 44\n")

        def set_epoch(seconds):
            write(work / "clock-value", f"2026 {seconds}\n")

        # A legacy handoff needs the original volatile witness before the
        # first seal is written. Losing that witness is not a successful pause.
        for case, mutate in (
            ("bind missing", bind.unlink),
            ("bind changed", lambda: write(bind, "other\n")),
            ("bind trailing", lambda: write(bind, bind.read_text() + "other\n")),
            ("bind truncated", lambda: write(bind, bind.read_text()[:-1])),
            ("members missing", members.unlink),
            ("ambiguous", lambda: change(members, -2, "interrupted")),
            ("old boot", lambda: reboot()),
            ("changed schedule", lambda: settings_for(**(enabled | {"smart_long_hour": "6"}))),
            ("expired", lambda: set_epoch(due + 604800)),
        ):
            restore(unsealed)
            mutate()
            try:
                command("pause", 1)
            except AssertionError as error:
                raise AssertionError(case) from error
            assert not proof.exists() and calls() == started, case
        print("PASS refused incomplete legacy handoff", flush=True)

        # A partial write, an unproven pair of boot identifiers, a stale
        # schedule or a different array cannot release the durable pause.
        for case, mutate in (
            ("seal missing", proof.unlink),
            ("seal truncated", lambda: write(proof, proof.read_text()[:-3])),
            ("seal trailing data", lambda: write(proof, proof.read_text() + "other\n")),
            ("seal mismatch", lambda: change(proof, 3, "1234")),
            ("seal embedded NUL", lambda: write(proof, proof.read_text().replace("passed", "pass\0ed"))),
            ("v2 invalid", lambda: write(proof, "2 invalid invalid\n")),
            ("v2 unrelated", lambda: write(proof, "2 " + "0" * 64 + " " + "1" * 64 + "\n")),
            ("unproven split", split),
            ("members missing", members.unlink),
            ("members truncated", lambda: write(members, members.read_text()[:-3])),
            ("members trailing data", lambda: write(members, members.read_text() + "other\n")),
            ("ambiguous first", lambda: change(members, -2, "unverified")),
            ("ambiguous second", lambda: change(members, -1, "interrupted")),
            ("plan missing", plan.unlink),
            ("plan trailing data", lambda: write(plan, plan.read_text() + "other\n")),
            ("plan changed due", lambda: change(plan, 4, str(due + 10))),
            ("pause trailing data", lambda: write(pause, pause.read_text() + "other\n")),
            ("plan truncated", lambda: write(plan, plan.read_text()[:-3])),
            ("active truncated", lambda: write(journal / "active", "smart-long\n")),
            ("pause truncated", lambda: write(pause, "1 corrupt\n")),
            ("pause wrong attempt", lambda: change(pause, -1, "1234")),
            ("disabled", lambda: settings_for(smart_long_enabled="false")),
            ("rescheduled", lambda: settings_for(**(enabled | {"smart_long_hour": "6"}))),
            ("member changed", lambda: identify(original_ids[0], "naa.50014ee201230003")),
            ("roles swapped", lambda: identify(*reversed(original_ids))),
            ("uuid changed", change_uuid),
            ("before due", lambda: set_epoch(due - 1)),
            ("expired", lambda: set_epoch(due + 604800)),
            ("clock rollback", lambda: set_epoch(due + 1)),
            ("invalid boot", lambda: write(boot, "invalid\n")),
        ):
            restore(saved)
            mutate()
            flag = pause.read_bytes()
            try:
                command("resume", 1)
            except AssertionError as error:
                raise AssertionError(case) from error
            assert pause.read_bytes() == flag and calls() == started, case
            if case == "invalid boot":
                admin("paused", "", 1, kind)
            else:
                admin("paused", "true", kind=kind)
        print("PASS refused invalid resume and retained pause", flush=True)

        def finish(case):
            assert calls() == started and not pause.exists() and bind.is_file(), case
            assert step()["members"] == partial, case
            running = step()
            assert running["members"] == ["passed", "in_progress"] and calls() == both, (case, running)
            if case == "active":
                active = journal / "active"
                record = active.read_bytes()
                command("pause")
                assert active.read_bytes() == record and pause.is_file()
                assert step()["members"] == ["passed", "in_progress"]
            write(work / "sdc-mode", "passed\n")
            done = step()
            assert done["current_coverage"] == [True, True] and done["members"] == ["passed"] * 2, done
            if case == "active":
                assert done["paused"]
                command("resume")
            assert calls() == both and not pause.exists(), case
            print("PASS 2/2 exactly once", case, flush=True)

        # Short RAM custody. H3 must stop before certifying, and stay
        # stopped after the replacement script is withdrawn. No automatic
        # start through the original script until the turn is closed.
        restore(unsealed)
        before = smart_calls()
        admin("certify-long", "", 75, None)
        script = old
        assert tick("stop")["status"] == "disabled"
        script = core
        command("pause", 75)
        stopped = save("stopped")
        for marker in (journal / "active", runtime / "active", journal / "other/active",
                       runtime / "other/active"):
            restore(stopped)
            write(marker, "busy\n")
            admin("certify-long", "", 1, None)
            assert not proof.exists() and not pause.exists(), marker
        restore(stopped)
        admin("certify-long", "paused", kind=None)
        flag = pause.read_text()
        version, digest, schedule, stamp, appointment, *proof_members = proof.read_text().split()
        assert version == "1" and schedule == "5:5" and int(appointment) == due
        assert [appointment, *proof_members] == members.read_text().split()
        assert flag == f"2 {digest} {schedule} {appointment} {stamp}\n"
        assert plan.read_text().split()[10:13] == ["in_progress", stamp, appointment]
        admin("certify-long", "paused", kind=None)
        script = old
        write(work / "sdc-mode", "passed\n")
        for _ in range(3):
            tick()
        assert smart_calls() == before and pause.read_text() == flag
        script = core
        bind.unlink()
        admin("certify-long", "", 1, None)
        assert pause.read_text() == flag
        reboot("e1b2c3d4-0102-4344-8192-010203040506")
        assert tick("start")["reason"] == "clock"
        pending = step()
        assert pending["paused"] and pending["members"] == partial and calls() == started
        command("resume")
        finish("certify-long H3 stop / CORE / H3 stop / new boot")

        for case in ("nominal", "active", "lost bind", "corrupt bind", "truncated bind", "reboot"):
            restore(saved)
            command("resume")
            if case in ("reboot", "lost bind", "corrupt bind", "truncated bind"):
                if case == "reboot":
                    restart("f1b2c3d4-0102-4344-8192-010203040506")
                elif case == "corrupt bind":
                    write(bind, bind.read_text() + "other\n")
                elif case == "truncated bind":
                    write(bind, bind.read_text()[:-1])
                else:
                    bind.unlink()
                for _ in range(3):
                    step()
                assert calls() == started and not pause.exists(), case
                command("pause")
                command("resume")
            finish(case)

        # Exit after each durable journal checkpoint in resume. Retrying
        # must work both immediately and under a different boot identity.
        for cut in (1, 2, 3):
            for boot_again in (False, True):
                restore(saved)
                source = proof.read_text()
                final = source.replace(BOOT, boot.read_text().strip())
                assert final != source
                hashes = [hashlib.sha256(row.encode()).hexdigest() for row in (source, final)]
                baseline = script.read_text()
                sync = next(line for line in baseline.splitlines() if str(work / "sync") in line)
                assert baseline.count(sync) == 1
                inject = sync + f"""
    sync_index=$((${{sync_index:-0}} + 1))
    if [ "$sync_index" -eq {cut} ]; then exit 88; fi"""
                write(script, baseline.replace(sync, inject))
                command("resume", 88)
                write(script, baseline)
                assert pause.is_file() and calls() == started
                assert proof.read_text() == (f"2 {hashes[0]} {hashes[1]}\n" if cut < 3 else final)
                row = source if cut == 1 else final
                assert members.read_text().split() == row.split()[4:]
                if boot_again:
                    restart("f1b2c3d4-0102-4344-8192-010203040506")
                command("resume")
                finish(f"cut={cut} reboot={boot_again}")
        return
    if volume_tests:
        # Provision a secondary array on ordinary partitions. The real registry
        # and maintenance proof run against a synthetic SATA controller.
        vid = "11111111-2222-4333-8444-555555555555"
        secondary = work / "sys/devices/virtual/block/md42"
        submd = secondary / "md"
        record = state / "storage-volumes" / vid
        proof = run / f"revival-volume-owner-{vid}"
        registry_uuid = "00112233:44556677:8899aabb:ccddeeff"
        write(secondary / "dev", "9:42\n")
        write(secondary / "diskseq", "42\n")
        write(secondary / "ro", "0\n")
        write(submd / "uuid", registry_uuid + "\n")
        write(submd / "layout", "258\n")
        write(submd / "reshape_position", "none\n")
        for attr in ("sync_min", "sync_max", "array_state"):
            write(submd / attr, (md / attr).read_text())
        write(work / "sys/fs/ext4/md42/errors_count", "0\n")
        write(work / "proc/fs/ext4/md42/options", options.read_text())
        (work / "sys/class/block/md42").symlink_to(secondary)
        (secondary / "slaves").mkdir()
        controller = work / "sys/devices/mock"
        driver = work / "sys/bus/pci/drivers/sata_mv"
        driver.mkdir(parents=True)
        (controller / "driver").symlink_to(driver)
        write(controller / "vendor", "0x11ab\n")
        write(controller / "device", "0x7042\n")
        parts = []
        stamps = []
        members = []
        for i, name in enumerate(("sdd", "sde", "sdf", "sdg")):
            path = disk(i+2, name)
            shutil.rmtree(md / f"rd{i+2}")
            write(path / "device/wwid", f"naa.50014ee20123000{i+3}\n")
            part = path / f"{name}1"
            write(part / "partition", "1\n")
            write(part / "dev", f"8:{49+16*i}\n")
            (work / "sys/class/block" / part.name).symlink_to(part)
            parts.append(part)
            members.append(f"{i:08d}-aaaa-4bbb-8ccc-111111111111:{i+1:064x}")
            stamps.append(f"{part.name}:8:{49+16*i}:{12+i}")
        mount = f"57 2 9:42 / /srv/revival/volumes/{vid} rw - ext4 /dev/md42 rw\n"
        write(mountinfo, writable + mount)

        def configure(kind, count):
            write(submd / "level", f"{kind}\n")
            write(submd / "raid_disks", f"{count}\n")
            for attr, value in (("sync_action", "idle"), ("degraded", "0"), ("resync_start", "none")):
                if kind == "raid0":
                    (submd / attr).unlink(missing_ok=True)
                else:
                    write(submd / attr, value + "\n")
            for index, part in enumerate(parts):
                rd = submd / f"rd{index}"
                if rd.exists():
                    shutil.rmtree(rd)
                link = secondary / "slaves" / part.name
                link.unlink(missing_ok=True)
                if index < count:
                    write(rd / "state", "in_sync\n")
                    (rd / "block").symlink_to(part)
                    link.symlink_to(part)
            roster = " ".join(members[:count])
            write(record, f"Archivio {kind} {registry_uuid} {BOOT} mounted {roster}\n")
            record.parent.chmod(0o700)
            digest = hashlib.sha256(f"{roster}\n".encode()).hexdigest()
            write(proof, f"42 9:42 {registry_uuid} {BOOT} 57 {kind} {digest} {' '.join(stamps[:count])}\n")

        def other(status):
            assert len(status["volumes"]) == 1, status
            sample, = status["volumes"]
            assert sample["volume"] == vid, sample
            return sample

        def reset(kind, count):
            configure(kind, count)
            for path in (journal, runtime):
                if path.exists():
                    shutil.rmtree(path)
            clock("2026-12-05T01:49:00")
            assert other(tick("start"))["reason"] == "clock"
            assert other(tick())["status"] == "idle"
            return other(tick(seconds=360))

        settings_for(smart_short_enabled="true", raid_check_enabled="true", raid_check_day="5", raid_check_hour="2")
        write(work / "sdb-mode", "standby\n")
        striped = reset("raid0", 4)
        assert [j["job"] for j in striped["jobs"]] == ["smart-short", "smart-long"], striped
        assert striped["name"] == "Archivio" and striped["level"] == "raid0" and striped["member_count"] == 4
        assert striped["reason"] == "settling", striped
        write(work / "sample-takeover", "stale\n")
        before = smart_calls()
        assert other(tick())["reason"] == "identity" and smart_calls() == before
        node = work / "dev/sdg.block-number"
        write(node, (work / "sys/block/sdg/dev").read_text())
        assert other(tick())["reason"] == "settling"
        for role, name in enumerate(("sdd", "sde", "sdf", "sdg")):
            if role:
                assert other(tick())["reason"] == "settling"
            started = tick()
            assert started["reason"] == "standby" and other(started)["status"] == "running", started
            assert calls()[-1] == f"-t short {name}"
            assert (runtime / vid / "active").is_file() and not (runtime / "active").exists()
            write(work / f"{name}-mode", "passed\n")
            completed = job(other(tick()), "smart-short")
            assert completed["members"] == ["passed"] * (role+1) + [None] * (3-role), completed
            assert completed["progress"] == {"completed": role+1, "total": 4}
        assert completed["current_coverage"] == [True] * 4
        assert not (journal / vid / "plan-raid-check").exists() and not (submd / "sync_action").exists()

        # Losing a RAID0 mount during a test does not invent an MD check.
        assert reset("raid0", 2)["reason"] == "settling"
        assert other(tick())["status"] == "running"
        proof.unlink()
        lost = other(tick())
        assert lost["name"] is None and lost["level"] is None and lost["reason"] == "identity", lost
        assert [j["job"] for j in lost["jobs"]] == ["smart-short"] and lost["last"]["result"] == "unverified"
        assert not (journal / vid / "plan-raid-check").exists()
        write(work / "sdd-mode", "passed\n")

        settings_for(raid_check_enabled="true", raid_check_day="5", raid_check_hour="2")
        for kind, count in (("raid1", 2), ("raid1", 3), ("raid1", 4), ("raid10", 4),
                            ("raid5", 3), ("raid5", 4), ("raid6", 4)):
            initial = reset(kind, count)
            assert initial["reason"] == "settling" and initial["member_count"] == count, initial
            started = other(tick())
            assert started["job"] == "raid-check" and started["status"] == "running", started
            assert (submd / "sync_action").read_text() == "check\n" and (md / "sync_action").read_text() == "idle\n"
            write(submd / "sync_action", "idle\n")
            write(runtime / vid / "md-observation", "passed 0\n")
            assert job(other(tick()), "raid-check")["current_coverage"] is True

        # Independent native checks can run concurrently. A busy registry
        # only defers its own polling, and shutdown still checks both owners.
        write(work / "sdb-mode", "passed\n")
        assert reset("raid1", 2)["reason"] == "settling"
        started = tick()
        assert started["status"] == other(started)["status"] == "running", started
        with (run / "revival-storage-volumes.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            isolated = tick()
            assert isolated["status"] == "running" and other(isolated)["reason"] == "storage_lock"
            assert tick("stop", expected=1)["reason"] == "storage_lock"
        hold = state / "storage-layout-hold"
        write(hold, "")
        tick("stop-primary")
        assert not (runtime / "stopping").exists() and (runtime / vid / "active").is_file()
        assert (md / "sync_action").read_text() == "idle\n" and (submd / "sync_action").read_text() == "check\n"
        held = tick()
        assert held["reason"] == "storage_layout" and other(held)["status"] == "running", held
        assert tick("stop")["status"] == "disabled"
        hold.unlink()
        assert (submd / "sync_action").read_text() == (md / "sync_action").read_text() == "idle\n"
        write(work / "sdb-mode", "standby\n")

        # A check may not steal a disk from another partition's recovery.
        assert reset("raid5", 3)["reason"] == "settling"
        holder = parts[0] / "holders/md_prova"
        holder.parent.mkdir()
        holder.symlink_to(array)
        write(md / "sync_action", "recover\n")
        before = smart_calls()
        assert other(tick())["reason"] == "busy" and smart_calls() == before
        holder.unlink()
        assert other(tick())["reason"] == "settling"
        assert other(tick())["status"] == "running"
        assert (md / "sync_action").read_text() == "recover\n"
        write(submd / "sync_action", "recover\n")
        assert other(tick())["last"]["result"] == "interrupted"
        assert (submd / "sync_action").read_text() == "recover\n"

        # Neither an owner loss nor an array switch authorizes cancellation.
        assert reset("raid6", 4)["reason"] == "settling"
        assert other(tick())["status"] == "running"
        proof.unlink()
        assert tick("stop", expected=1)["reason"] == "stopping"
        assert not (runtime / "stopping").exists() and (submd / "sync_action").read_text() == "check\n"
        write(submd / "sync_action", "idle\n")
        configure("raid6", 4)
        assert other(tick())["last"]["result"] in ("interrupted", "unverified")

        # With no configured primary, only the registered array has a plan.
        owner.unlink()
        (state / "raid-startup").unlink()
        assert reset("raid10", 4)["reason"] == "settling"
        started = tick()
        assert not list(journal.glob("plan-*")) and not started["jobs"], started
        assert started["status"] == "disabled" and other(started)["status"] == "running", started
        reboot()
        write(submd / "sync_action", "idle\n")
        write(runtime / vid / "md-observation", "passed 0\n")
        uncertain = job(other(tick("start")), "raid-check")
        assert uncertain["last_attempt"]["result"] == "interrupted" and uncertain["last_verified"] is None
        assert uncertain["due"] == short_due and uncertain["next_retry"]
        print("PASS per-volume clocks, SMART, all redundant layouts, recovery isolation, owner loss and reboot")
        return
    write(first / "stat", "2 0 20 0 4 0 40 0 1 0 0\n")
    assert tick()["reason"] == "busy" and not smart_calls()
    write(first / "stat", "2 0 20 0 4 0 40 0 0 0 0\n")
    write(md / "degraded", "1\n")
    write(md / "sync_action", "recover\n")
    assert tick(seconds=1)["reason"] == "identity"
    assert json.loads(workload.read_text()) == {"devices": "md_prova 21"}
    write(md / "degraded", "0\n")
    write(md / "sync_action", "idle\n")
    # Even inside the preferred hour require fresh protection. A higher
    # priority transition during the sample must win before any ATA probe.
    before_probe = read_lines()
    for rc in (3, 4, 127):
        write(work / "bbl-rc", str(rc))
        assert tick(seconds=1)["reason"] == "storage_protection" and read_lines() == before_probe
    (work / "bbl-rc").unlink()
    gate.unlink()
    assert tick(seconds=1, fresh_protection=False)["reason"] == "protection_pending"
    for flag in (state / "storage-layout-integrity-pending", run / "revival-supervision/maintenance"):
        write(flag, "")
        assert tick(seconds=1)["reason"] == ("storage_layout" if flag.parent == state else "storage_protection")
        flag.unlink()
    for change, reason in (("recovery", "busy"), ("replace", "identity"), ("shutdown", "storage_protection")):
        write(work / "sample-takeover", change + "\n")
        deferred = tick(seconds=1)
        assert deferred["reason"] == reason and not (runtime / "quiet-smart-short").exists(), deferred
        assert not (work / "sample-takeover").exists()
        write(md / "sync_action", "idle\n")
        write(first / "diskseq", "10\n")
        (run / "revival-supervision/shutdown").unlink(missing_ok=True)
    assert read_lines() == before_probe
    with (run / "revival-raid-startup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        write(work / "external-storage-lock", "")
        workload.unlink()
        locked = tick()
        assert locked["reason"] == "storage_lock" and locked["job"] == "smart-short" and not smart_calls(), locked
        assert locked["deadline"] == short_due + 3600 and locked["next"] == short_due + 604800, locked
        assert json.loads(workload.read_text()) == {"devices": "md_prova sdb sdc 21 10 11"}
        (work / "external-storage-lock").unlink()
    write(work / "network-plan", "eth0 rx 2200100\neth1 tx 2200100\n")
    write(work / "busy-cpu", "")
    assert tick()["reason"] == "settling" and not calls()
    assert json.loads(workload.read_text()) == {"devices": "md_prova sdb sdc 21 10 11"}
    write(work / "observer-fail", "")
    write(work / "sdc-mode", "standby\n")
    assert tick()["reason"] == "standby" and not calls()
    assert json.loads(workload.read_text()) == {"devices": "md_prova sdb sdc 21 10 11"}
    assert list(runtime.glob("workload.*")) == [workload]
    (work / "observer-fail").unlink()
    write(work / "sdc-mode", "unsupported\n")
    assert tick()["reason"] == "unsupported" and not calls()
    write(work / "sdc-mode", "passed\n")
    assert tick()["reason"] == "settling" and not calls()
    quiet = runtime / "quiet-smart-short"
    untouched = quiet.read_bytes()
    write(work / "sample-takeover", "hold\n")
    workload.unlink()
    assert tick(seconds=1)["reason"] == "storage_lock"
    assert quiet.read_bytes() == untouched and not calls()
    assert json.loads(workload.read_text()) == {"devices": "md_prova sdb sdc 21 10 11"}
    (work / "external-storage-lock").unlink()
    with (run / "revival-raid-startup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        write(work / "observation-race", "")
        before_lock = quiet.read_text()
        assert tick(seconds=150)["reason"] == "storage_lock" and not calls()
        assert quiet.read_text() == before_lock
        assert json.loads(workload.read_text()) == {"devices": ""}
        assert (first / "diskseq").read_text() == "42\n"
        (work / "observation-race").unlink()
        write(first / "diskseq", "10\n")
    write(work / "busy-cpu", "")
    write(work / "network-plan", "eth0 rx 4400200\neth1 tx 4400200\n")
    write(work / "replacement-policy", (POLICY / "defaults.tsv").read_text())
    changed = tick(seconds=150)
    assert changed["reason"] == "policy_changed" and not changed["jobs"] and not calls(), changed
    assert not quiet.exists()
    settings_for(smart_short_enabled="true")
    assert tick()["reason"] == "settling" and not calls()
    workload.unlink()
    first_start = tick()
    assert first_start["job"] == "smart-short" and first_start["status"] == "running", first_start
    assert json.loads(workload.read_text()) == {"devices": "md_prova sdb sdc 21 10 11"}
    assert job(first_start, "smart-short")["last_attempt"]["result"] == "in_progress"
    assert calls() == ["-t short sdb"]
    assert read_lines().index("sync") < read_lines().index("-t short sdb")
    assert (runtime / "active").exists()
    if rollback:
        assert not (journal / "trace").exists()
        script = new_script
    else:
        assert job(first_start, "smart-short")["telemetry"]["recommended_minutes"] == 2, first_start
    assert tick()["status"] == "running" and calls() == ["-t short sdb"]
    before = smart_calls()
    with (runtime / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        admin("pause", "", 75)
    admin("pause", "paused")
    admin("paused", "true")
    assert smart_calls() == before and job(json.loads(status.read_text()), "smart-short")["paused"] is True
    active_record = (journal / "active").read_text()
    unconfirmed = active_record.replace(" 0 running ", " 0 intent ")
    assert unconfirmed != active_record
    write(journal / "active", unconfirmed)
    write(work / "sdb-mode", "standby\n")
    waiting = tick(seconds=30)
    assert job(waiting, "smart-short")["last_attempt"]["result"] == "intent", waiting
    write(journal / "active", active_record)
    waiting = tick(seconds=3000)
    assert waiting["reason"] == "standby" and (journal / "active").exists(), waiting
    assert not (runtime / "active").exists()
    assert calls() == ["-t short sdb"]
    write(work / "sdb-mode", "passed\n")
    before_poll = read_lines()
    with (run / "revival-raid-startup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        blocked = tick(seconds=30)
        short = job(blocked, "smart-short")
        assert blocked["status"] == "deferred" and blocked["reason"] == "storage_lock", blocked
        assert short["state"] == "observing" and short["reason"] == "storage_lock", short
        assert short["members"] == [None, None] and short["progress"] == {"completed": 0, "total": 2}, short
        assert read_lines() == before_poll
        # A sampler releases the lock during the following scheduler tick.
        release = threading.Timer(1, fcntl.flock, args=(lock, fcntl.LOCK_UN))
        release.start()
        try:
            parked = tick()
        finally:
            release.cancel()
            release.join()
    assert job(parked, "smart-short")["members"] == ["passed", None], parked
    assert (journal / "members-smart-short").exists() and not (runtime / "active").exists()
    # The member pass and plan were persisted before the process exited.
    write(journal / "active", active_record)
    write(work / "sdb-mode", "standby\n")
    replayed = tick()
    assert job(replayed, "smart-short")["members"] == ["passed", None], replayed
    assert not (journal / "active").exists() and not (runtime / "active").exists()
    history = job(replayed, "smart-short")["telemetry"]["history"]
    if rollback:
        assert not history
    else:
        entry, = history
        assert entry["role"] == 0 and entry["result"] == "passed" and entry["recommended_minutes"] == 2, entry
        assert 0 < entry["duration_min_seconds"] < entry["duration_max_seconds"]
    before = smart_calls()
    # An already parked v1 turn has neither side record. Attest it only
    # against the still-live matching RAM generation before the reboot.
    (journal / "pause-smart-short").unlink()
    proof = (journal / "park-smart-short").read_bytes()
    (journal / "park-smart-short").unlink()
    admin("pause", "paused")
    assert (journal / "park-smart-short").read_bytes() == proof
    reboot("e1b2c3d4-0102-4344-8192-010203040506")
    (runtime / "members-smart-short").unlink()
    assert job(tick(), "smart-short")["paused"]
    parked_after_boot = job(tick(), "smart-short")
    assert parked_after_boot["paused"] and parked_after_boot["members"] == ["passed", None], parked_after_boot
    assert not (runtime / "quiet-smart-short").exists()
    identify(*reversed(original_ids))
    admin("resume", "", 1)
    identify(*original_ids)
    admin("resume", "resumed")
    admin("paused", "false")
    assert smart_calls() == before
    # A previous removal can leave the volatile marker behind.
    write(runtime / "active", "smart-short\n")
    assert tick()["reason"] == "standby"
    assert not (runtime / "active").exists()
    write(work / "sdb-mode", "passed\n")
    assert tick()["reason"] == "settling" and calls() == ["-t short sdb"]
    assert tick()["status"] == "running" and calls() == ["-t short sdb", "-t short sdc"]
    if rollback:
        assert (journal / "trace").exists()
        script = old_script
    write(work / "sdc-mode", "passed\n")
    completed = tick()
    short = job(completed, "smart-short")
    assert completed["last"]["result"] == "passed" and completed["job"] is None, completed
    assert short["members"] == ["passed", "passed"] and short["due"] is None, short
    assert short["last_success"] == wall and short["last_verified"]["due"] == short_due, short
    assert not (runtime / "active").exists()

    assert short["current_coverage"] == [True, True], short
    if rollback:
        assert calls() == ["-t short sdb", "-t short sdc"]
        print("PASS v1 start, RAM upgrade, certified resume after reboot, RAM rollback, v1 coverage")
        return
    saved_plan = journal / "plan-smart-short"
    recorded = saved_plan.read_text()
    assert recorded.startswith("1 ") and len(recorded.split()) == 20 and len(recorded) <= 256
    receipt = journal / "coverage-smart-short"
    proof = receipt.read_text()
    assert len(proof) <= 256 and all(value not in proof for value in original_ids)
    quiet = read_lines()
    write(journal / ".next", "1 partial transaction")
    identify(original_ids[0], "naa.50014ee201230003")
    changed = job(tick(seconds=1), "smart-short")
    assert changed["last_success"] == short["last_success"] and changed["current_coverage"] == [True, False]
    assert changed["members"] == ["passed", "passed"] and changed["due"] is None
    identify(original_ids[0], original_ids[0])
    assert job(tick(seconds=1), "smart-short")["current_coverage"] is None
    identify(*original_ids)
    # Simulate the receipt rename outliving an interrupted plan commit.
    # Neither a different attempt, another due date, a partial record nor
    # a pre-upgrade v1 plan with no receipt can grant coverage.
    for index in (1, 2, 3):
        fields = proof.split()
        fields[index] += "1"
        write(receipt, " ".join(fields) + "\n")
        assert job(tick(seconds=1), "smart-short")["current_coverage"] is None
    write(receipt, proof[:-10])
    assert job(tick(seconds=1), "smart-short")["current_coverage"] is None
    receipt.unlink()
    legacy = job(tick(seconds=1), "smart-short")
    assert legacy["current_coverage"] is None and legacy["last_success"] == short["last_success"]
    assert read_lines() == quiet and (journal / ".next").read_text() == "1 partial transaction"
    assert saved_plan.read_text() == recorded
    write(receipt, proof)

    def paired(**overrides):
        settings_for(**({"smart_short_enabled": "true", "smart_long_enabled": "true", "smart_long_day": "5",
                        "smart_long_hour": "5", "raid_check_enabled": "true", "raid_check_day": "5",
                        "raid_check_hour": "5"} | overrides))

    paired()
    assert tick()["status"] == "idle"
    clock("2026-12-05T06:10:00")
    reboot()
    identify(*reversed(original_ids))
    after_boot = tick()
    assert after_boot["reason"] == "clock"
    assert job(after_boot, "smart-short")["current_coverage"] == [True, True]
    assert calls() == ["-t short sdb", "-t short sdc"]
    identify(*original_ids)
    monthly_due = epoch("2026-12-05T05:00:00")
    write(mountinfo, writable.replace(" rw ", " ro ").replace(" rw\n", " ro\n"))
    write(work / "network-plan", "eth0 rx 11001000\neth1 tx 11001000\n")
    deferred = tick()
    assert job(deferred, "smart-long")["reason"] == "network", deferred
    assert job(deferred, "raid-check")["reason"] == "readonly", deferred
    assert job(deferred, "raid-check")["due"] == monthly_due, deferred
    assert deferred["queued"] == [{"job": name, "deadline": monthly_due + 3600}
                                   for name in ("smart-long", "raid-check")], deferred
    write(mountinfo, writable)
    write(md / "sync_min", "120\n")
    write(work / "busy-cpu", "")
    deferred = tick()
    assert job(deferred, "smart-long")["reason"] == "load", deferred
    assert job(deferred, "raid-check")["reason"] == "raid_checkpoint", deferred
    write(md / "sync_min", "0\n")
    assert tick()["reason"] == "settling"
    assert tick()["job"] == "smart-long" and calls()[-1] == "-t long sdb"
    write(work / "busy-cpu", "")
    write(work / "network-plan", "eth0 rx 18000400\neth1 tx 18000400\n")
    continuing = tick()
    assert continuing["job"] == "smart-long" and continuing["status"] == "running", continuing
    assert (runtime / "resources").read_text() == " 10 11\n"
    offer = (runtime / "smart-thermal").read_text()
    assert offer.startswith((runtime / "smart-before").read_text().splitlines()[0] + " ")
    assert offer.endswith(" 249 33\n"), offer
    live = job(continuing, "smart-long")["telemetry"]
    assert live["role"] == 0 and live["temperature"] == 33 and live["recommended_minutes"] == 471, live
    assert live["remaining_percent"] == 90 and live["observed"] == wall, live
    assert job(continuing, "raid-check")["due"] == monthly_due, continuing
    assert (work / "busy-cpu").exists() and (work / "network-plan").exists()
    (work / "busy-cpu").unlink()
    (work / "network-plan").unlink()

    # A reboot interrupts the active attempt and gives the eligible RAID job
    # the slot while SMART waits on its monotonic cooldown.
    reboot("e1b2c3d4-0102-4344-8192-010203040506")
    interrupted = tick()
    assert interrupted["last"]["result"] == "interrupted", interrupted
    long = job(interrupted, "smart-long")
    assert long["state"] == "retry_wait" and long["due"] == monthly_due and long["next_retry"] > wall, long
    write(work / "sdb-mode", "passed\n")
    assert tick()["reason"] == "settling"
    started = tick()
    assert started["job"] == "raid-check" and (md / "sync_action").read_text() == "check\n", started
    write(md / "sync_completed", "50 / 100\n")
    raid = job(tick(), "raid-check")
    assert raid["state"] == "running" and raid["progress"] == {"completed": 50, "total": 100}, raid
    raid_complete(mismatches=8)
    mismatch = tick()
    raid = job(mismatch, "raid-check")
    assert raid["state"] == "attention" and raid["reason"] == "mismatch", raid
    assert raid["last_verified"]["mismatches"] == 8 and raid["next_retry"] is None, raid
    assert mismatch["last"]["result"] == "mismatch" and "maintenance-mismatch" in notices.read_text(), mismatch
    paired(smart_long_enabled="false", smart_short_enabled="false")
    assert tick(seconds=3600)["status"] == "idle" and (md / "sync_action").read_text() == "idle\n"

    # A wall step must settle. The next normal period permits one independent
    # attempt. The first ambiguous result permits a retry after 30 minutes.
    clock("2027-01-05T05:03:00")
    assert tick()["reason"] == "clock"
    assert tick()["reason"] == "settling"
    assert tick()["job"] == "raid-check"
    write(md / "sync_completed", "50 / 100\n")
    assert tick()["status"] == "running"
    raid_complete()
    uncertain = tick()
    raid = job(uncertain, "raid-check")
    assert raid["last_attempt"]["result"] == "unverified", raid
    assert raid["last_verified"]["result"] == "mismatch", raid
    assert raid["due"] == epoch("2027-01-05T05:00:00"), raid
    assert raid["state"] == "retry_wait" and raid["next_retry"] == wall + 1800, raid
    clock("2027-01-05T06:35:00")
    assert tick()["reason"] == "clock"
    assert job(tick(), "raid-check")["state"] == "retry_wait"
    assert (md / "sync_action").read_text() == "idle\n"
    assert tick(seconds=1200)["reason"] == "settling"
    assert tick()["job"] == "raid-check"
    raid_complete()
    delayed = job(tick(), "raid-check")
    assert delayed["state"] == "retry_wait" and delayed["reason"] == "retry_daily", delayed
    assert delayed["next_retry"] == wall + 86400 and delayed["last_verified"] == raid["last_verified"]
    # The existing v1 plan with two inconclusive attempts is already valid.
    # A reboot credits elapsed wall time but cannot authorize an immediate check.
    plan = journal / "plan-raid-check"
    old_plan = plan.read_bytes()
    assert old_plan.split()[7] == b"2" and int(old_plan.split()[9]) == uptime + 1800
    reboot("f1b2c3d4-0102-4344-8192-010203040506")
    assert tick("start", seconds=60)["reason"] == "clock"
    assert job(tick(seconds=3600), "raid-check") == delayed
    assert plan.read_bytes() == old_plan
    assert tick(seconds=86400 - 3661)["status"] == "idle"
    write(md / "sync_action", "check\n")
    assert tick(seconds=1)["reason"] == "busy"
    assert (md / "sync_action").read_text() == "check\n" and plan.read_bytes() == old_plan
    write(md / "sync_action", "idle\n")
    assert tick()["reason"] == "settling"
    write(work / "restore-once", "")
    assert tick()["status"] == "running"
    assert not (work / "restore-once").exists()
    raid_complete()
    repeated = job(tick(), "raid-check")
    assert repeated["due"] == delayed["due"] and repeated["next_retry"] == wall + 86400, repeated
    assert repeated["last_verified"] == delayed["last_verified"] and repeated["last_success"] is None
    assert plan.read_bytes().split()[7] == b"2"
    assert tick(seconds=86399)["status"] == "idle"
    assert tick(seconds=1)["reason"] == "settling"
    assert tick()["status"] == "running"
    raid_complete(witnessed=True)
    verified = job(tick(), "raid-check")
    assert verified["due"] is None and verified["last_verified"]["due"] == delayed["due"]
    assert notices.read_text().count("maintenance-mismatch") == 1

    clock("2027-02-05T05:03:00")
    assert tick()["reason"] == "clock"
    assert tick()["reason"] == "settling"
    assert tick()["job"] == "raid-check"
    assert tick("stop")["last"]["result"] == "interrupted"
    assert (md / "sync_action").read_text() == "idle\n"
    assert tick()["reason"] == "stopping"
    assert tick("start")["status"] == "idle"
    write(md / "sync_action", "check\n")
    assert tick("stop", expected=1)["reason"] == "stopping"
    assert not (runtime / "stopping").exists()
    write(runtime / "stopping", "")
    assert tick("stop", expected=1)["reason"] == "stopping"
    assert (runtime / "stopping").exists()
    (runtime / "stopping").unlink()
    assert (md / "sync_action").read_text() == "check\n"
    write(md / "sync_action", "idle\n")
    write(work / "sdc-mode", "standby\n")
    clock("2027-03-15T05:05:00")
    assert tick("start", seconds=1800)["reason"] == "clock"
    blocked = tick()
    raid = job(blocked, "raid-check")
    original_due = epoch("2027-02-05T05:00:00")
    assert raid["reason"] == "standby" and raid["due"] == original_due and raid["overdue"], raid
    assert raid["overdue_at"] == original_due + 7 * 86400 and raid["next_retry"] is None, raid
    assert notices.read_text().count("maintenance-missed") == 1
    old_record = (journal / "plan-raid-check").read_bytes()
    syncs = read_lines().count("sync")
    assert tick()["missed"] == blocked["missed"]
    assert read_lines().count("sync") == syncs and (journal / "plan-raid-check").read_bytes() == old_record
    paired(smart_long_enabled="false", smart_short_enabled="false", raid_check_hour="6")
    moved = job(tick(), "raid-check")
    assert moved["due"] == original_due and moved["next_appointment"] == epoch("2027-04-05T06:00:00"), moved
    clock("2027-04-07T07:00:00")
    assert tick()["reason"] == "clock"
    assert job(tick(), "raid-check")["due"] == original_due
    write(work / "sdc-mode", "passed\n")
    assert tick()["reason"] == "settling"
    assert tick()["job"] == "raid-check"
    write(md / "sync_completed", "100 / 100\n")
    assert tick()["status"] == "running"
    raid_complete(witnessed=True)
    stopped = tick("stop")
    assert stopped["status"] == "disabled" and stopped["last"]["result"] == "passed", stopped
    raid = job(tick("start"), "raid-check")
    assert raid["state"] == "scheduled" and raid["last_success"] == stopped["last"]["time"] and raid["due"] is None, raid
    assert raid["last_verified"]["due"] == original_due, raid
    assert raid["current_coverage"] is True, raid
    quiet = read_lines()
    identify(original_ids[0], "naa.50014ee201230003")
    assert job(tick(), "raid-check")["current_coverage"] is False
    identify(*original_ids)
    (md / "uuid").unlink()
    assert job(tick(), "raid-check")["current_coverage"] is None
    write(owner, f"21 9:7 {uuid[:-1]}5 mock-fs 44\n")
    write(md / "uuid", uuid[:-1] + "5\n")
    assert job(tick(), "raid-check")["current_coverage"] is False
    write(md / "uuid", uuid + "\n")
    write(owner, f"21 9:7 {uuid} mock-fs 44\n")
    assert read_lines() == quiet
    clock("2027-04-05T06:10:00")
    assert tick()["reason"] == "clock"
    assert job(tick(), "raid-check")["due"] is None
    assert (md / "sync_action").read_text() == "idle\n"

    # An upgraded machine can recover an observed legacy wait. A seen-only
    # record remains a migration baseline and cannot become a verified result.
    shutil.rmtree(journal)
    journal.mkdir(mode=0o700)
    legacy_due = epoch("2027-03-05T05:00:00")
    write(journal / "seen-smart-long", "2027-04\n")
    write(journal / "wait-raid-check", f"2027-03 {legacy_due + 3600}\n")
    write(journal / "last", f"smart-short passed {short_due + 60} -\n")
    write(work / "sdc-mode", "standby\n")
    paired()
    migrated = tick()
    assert job(migrated, "smart-short")["last_success"] == short_due + 60, migrated
    assert job(migrated, "smart-long")["reason"] == "migration", migrated
    assert job(migrated, "smart-long")["last_verified"] is None and job(migrated, "smart-long")["due"] is None, migrated
    assert job(migrated, "raid-check")["due"] == legacy_due, migrated
    assert (md / "sync_action").read_text() == "idle\n"
    write(journal / "plan-raid-check", "1 partial transaction\n")
    corrupted = tick(expected=1)
    assert corrupted["status"] == "error" and corrupted["reason"] == "state", corrupted
    assert (md / "sync_action").read_text() == "idle\n"

    # Disabling a parked job records interruption and preserves member evidence.
    shutil.rmtree(journal)
    settings_for(smart_short_enabled="true")
    write(work / "sdc-mode", "passed\n")
    clock("2027-06-05T01:49:00")
    assert tick()["reason"] == "clock"
    assert tick()["status"] == "idle"
    assert tick()["status"] == "idle"
    assert tick()["reason"] == "settling"
    assert tick()["job"] == "smart-short"
    write(work / "sdb-mode", "passed\n")
    parked = tick()
    assert job(parked, "smart-short")["members"] == ["passed", None], parked
    settings_for()
    disabled = job(tick(), "smart-short")
    assert disabled["state"] == "disabled" and disabled["due"] is None, disabled
    assert disabled["members"] == ["passed", None], disabled
    assert disabled["last_attempt"]["result"] == "interrupted" and disabled["last_verified"] is None, disabled
    count = len(calls())
    settings_for(smart_short_enabled="true")
    reenabled = job(tick(), "smart-short")
    assert reenabled["next_appointment"] == epoch("2027-06-12T02:00:00"), reenabled
    assert reenabled["state"] == "scheduled" and len(calls()) == count, reenabled

    # A fresh protection signal can interrupt an owned check. An unrelated
    # check with identical sysfs state must be left alone.
    clock("2027-06-05T04:49:00")
    paired(smart_short_enabled="false", smart_long_enabled="false")
    assert tick()["reason"] == "clock"
    assert tick()["status"] == "idle"
    assert tick()["status"] == "idle"
    assert tick()["reason"] == "settling"
    assert tick()["job"] == "raid-check"
    owner = runtime / "md-owner"
    witness = owner.read_text()
    write(owner, "unrelated check\n")
    uncertain = job(tick(), "raid-check")
    assert uncertain["state"] == "observing" and uncertain["reason"] == "raid_unconfirmed", uncertain
    assert uncertain["last_verified"] is None and (md / "sync_action").read_text() == "check\n"
    write(gate, f"v1 {uptime + 300} 1 1 1 0 0\n")
    held = tick()
    assert held["reason"] == "storage_protection" and (md / "sync_action").read_text() == "check\n", held
    write(owner, witness)
    write(gate, f"v1 {uptime + 300} 1 1 1 0 0\n")
    held = job(tick(), "raid-check")
    assert (md / "sync_action").read_text() == "idle\n", held
    assert held["state"] == "retry_wait" and held["last_attempt"]["result"] == "interrupted", held
    gate.unlink()

    def blocked_raid(reason, seconds=300):
        sample = tick(seconds=seconds)
        raid = job(sample, "raid-check")
        assert sample["status"] == "deferred" and sample["reason"] == reason, sample
        assert raid["state"] == "pending" and raid["reason"] == reason and raid["next_retry"] is None, raid
        assert raid["due"] == held["due"] and raid["last_attempt"] == held["last_attempt"], raid
        assert (md / "sync_action").read_text() == "idle\n" and not (journal / "active").exists()

    # Linux 6.12.119 retained this sync_min after cancelling a check at
    # 65280 / 522112 on ARM926. The scheduler cannot clear an unknown range.
    write(md / "sync_min", "65280\n")
    blocked_raid("raid_checkpoint", seconds=1800)
    blocked_raid("raid_checkpoint")
    assert (md / "sync_min").read_text() == "65280\n"
    write(md / "sync_min", "invalid\n")
    blocked_raid("unsupported")
    write(md / "sync_min", "0\n")
    write(md / "sync_max", "400000\n")
    blocked_raid("unsupported")
    write(md / "sync_max", "max\n")

    # Mount and superblock options are independent. ext4 can also report
    # both as rw after a filesystem error, or lose its policy evidence.
    for view in (writable.replace(" rw ", " ro "), writable.replace(" rw\n", " ro\n"),
                 writable.replace(" rw\n", " rw,norecovery\n")):
        write(mountinfo, view)
        blocked_raid("readonly")
    write(mountinfo, writable.replace(" rw ", " rw,noatime shared:12 "))
    write(errors, "1\n")
    blocked_raid("readonly")
    errors.unlink()
    blocked_raid("readonly")
    write(errors, "0\n")
    for value in ("ro\nerrors=remount-ro\n", "rw\nerrors=continue\n"):
        write(options, value)
        blocked_raid("readonly")
    options.unlink()
    blocked_raid("readonly")
    write(options, "rw\nerrors=remount-ro\n")
    assert tick()["reason"] == "settling"
    assert tick()["job"] == "raid-check"
    write(work / "external-check", "")
    assert tick("stop", expected=1)["reason"] == "stopping"
    assert (md / "sync_action").read_text() == "check\n"

    # A shutdown spans multiple weekly and monthly appointments, including
    # a year boundary and February. No tick recorded the first missed turns.
    shutil.rmtree(journal)
    shutil.rmtree(runtime)
    (work / "external-check").unlink()
    write(md / "sync_action", "idle\n")
    paired(smart_long_day="28", raid_check_day="24", raid_check_hour="1")
    clock("2027-12-24T00:00:00")
    assert tick("start")["reason"] == "clock"
    initial = tick()
    clock("2027-12-24T01:05:00")
    assert tick(seconds=3600)["reason"] == "settling"
    assert tick()["job"] == "raid-check"
    raid_complete(mismatches=8)
    terminal = job(tick(), "raid-check")
    assert terminal["state"] == "attention" and terminal["due"] == epoch("2027-12-24T01:00:00"), terminal
    # A stale cursor must not reopen an already concluded appointment.
    plan = journal / "plan-raid-check"
    fields = plan.read_text().split()
    fields[2] = str(epoch("2027-12-24T00:05:00"))
    write(plan, " ".join(fields) + "\n")
    assert job(tick(), "raid-check") == terminal

    reboot("c1b2c3d4-0102-4344-8192-010203040506")
    clock("2028-03-04T02:03:00")
    write(work / "sdc-mode", "standby\n")
    assert tick("start")["reason"] == "clock"
    recovered = tick()
    for name, first_due, latest_due, next_due in (
        ("smart-short", "2027-12-25T02:00:00", "2028-03-04T02:00:00", "2028-03-11T02:00:00"),
        ("smart-long", "2027-12-28T05:00:00", "2028-02-28T05:00:00", "2028-03-28T05:00:00"),
    ):
        row = job(recovered, name)
        assert row["due"] == epoch(first_due) == job(initial, name)["next_appointment"], row
        assert row["overdue"] and row["admission"] == "overdue" and row["next_appointment"] == epoch(next_due), row
        assert int((journal / f"plan-{name}").read_text().split()[2]) == epoch(latest_due)
    renewed = job(recovered, "raid-check")
    assert renewed["due"] == epoch("2028-02-24T01:00:00") and renewed["state"] == "pending", renewed
    assert renewed["last_verified"] == terminal["last_verified"], renewed

    # A light transfer spans both samples and the end of the quiet preference.
    shutil.rmtree(journal)
    shutil.rmtree(runtime)
    settings_for(smart_short_enabled="true")
    for member in ("sdb", "sdc"):
        write(work / f"{member}-mode", "passed\n")
        (work / f"{member}-log").unlink(missing_ok=True)
        (work / f"{member}-test").unlink(missing_ok=True)
    before_calls = len(calls())
    clock("2028-04-01T01:49:00")
    assert tick("start")["reason"] == "clock"
    assert tick()["status"] == "idle"
    write(work / "disk-plan", "1 4 4\n")
    preferred = job(tick(seconds=420), "smart-short")
    assert preferred["admission"] == "preferred" and preferred["reason"] == "busy", preferred
    blocked = tick(seconds=3600, fresh_protection=False)
    assert blocked["reason"] == "protection_pending", blocked
    ordinary = job(tick(), "smart-short")
    assert ordinary["admission"] == "ordinary" and ordinary["reason"] == "settling", ordinary
    assert tick()["status"] == "running" and calls()[before_calls:] == ["-t short sdb"]
    slow = tick(seconds=3000)
    assert slow["status"] == "running" and slow["reason"] == "slow_smart", slow
    assert calls()[before_calls:] == ["-t short sdb"]
    write(work / "sdb-mode", "passed\n")
    assert job(tick(), "smart-short")["members"] == ["passed", None]
    assert tick()["reason"] == "settling"
    started = tick()
    assert started["status"] == "running" and calls()[before_calls:] == ["-t short sdb", "-t short sdc"]
    write(work / "sdc-mode", "passed\n")
    assert job(tick(), "smart-short")["members"] == ["passed", "passed"]

    # Sustained progressing I/O is eligible only in the overdue phase.
    shutil.rmtree(journal)
    shutil.rmtree(runtime)
    paired(smart_short_enabled="false", smart_long_enabled="false")
    clock("2028-05-05T04:45:00")
    assert tick("start")["reason"] == "clock"
    assert tick()["status"] == "idle"
    write(work / "disk-plan", "1 1600 2600\n")
    ordinary = job(tick(seconds=4500), "raid-check")
    assert ordinary["admission"] == "ordinary" and ordinary["reason"] == "busy", ordinary
    stat = first / "stat"
    row = stat.read_text().split()
    row[8] = "1"
    write(stat, " ".join(row) + "\n")
    write(work / "disk-plan", "0 1600 2600\n")
    stalled = job(tick(seconds=604800), "raid-check")
    assert stalled["admission"] == "overdue" and stalled["reason"] == "disk_stalled", stalled
    write(gate, f"v1 {uptime + 300} 0 0 1 0 0\n")
    assert tick()["reason"] == "storage_protection"
    gate.unlink()
    write(work / "disk-plan", "1 1600 2600\n")
    write(work / "busy-cpu", "")
    write(work / "network-plan", "eth0 rx 55002000\n")
    assert tick()["reason"] == "settling"
    assert tick()["job"] == "raid-check" and (md / "sync_action").read_text() == "check\n"
    assert (work / "sys/class/net/eth0/statistics/rx_bytes").read_text() == "55002000\n"
    assert (md / "sync_min").read_text() == "0\n" and (md / "sync_max").read_text() == "max\n"
    raid_complete(witnessed=True)
    assert job(tick(), "raid-check")["last_verified"]["result"] == "passed"

    # Upgrade with the v1 plan from the unresolved December turn, including
    # the original monotonic deadline. A later month must not erase its age.
    shutil.rmtree(journal)
    shutil.rmtree(runtime)
    (work / "disk-plan").unlink()
    row[8] = "0"
    write(stat, " ".join(row) + "\n")
    journal.mkdir(mode=0o700)
    settings_for(raid_check_enabled="true")
    write(plan, f"1 15:3 1797303600 activation 1797303600 scheduled 0 2 {BOOT} 74441 "
                f"unverified 1797306362 1797303600 - {BOOT}:72641 - 0 0 - 0\n")
    clock("2027-01-16T03:00:00")
    reboot("b1b2c3d4-0102-4344-8192-010203040506")
    assert tick("start")["reason"] == "clock"
    before_missed = notices.read_text().count("maintenance-missed")
    retry = job(tick(), "raid-check")
    assert retry["due"] == 1797303600 and retry["overdue"] and retry["reason"] == "retry_daily", retry
    assert retry["next_retry"] == wall + 1200 and retry["next_appointment"] == epoch("2027-02-15T03:00:00")
    assert tick(seconds=1200)["reason"] == "settling"
    write(work / "sysfs-blocked", "")
    unavailable = tick(expected=1)
    assert unavailable["reason"] == "sysfs_access" and job(unavailable, "raid-check")["next_retry"] == wall + 86400
    assert (md / "sync_action").read_text() == "idle\n"
    (work / "sysfs-blocked").unlink()
    assert tick(seconds=86400)["reason"] == "settling"
    write(work / "restore-blocked", "")
    blocked = tick(expected=1)
    marker = runtime / "sysfs-before"
    assert blocked["reason"] == "sysfs_restore" and marker.read_text() == "8 rw,relatime ro\n"
    assert (md / "sync_action").read_text() == "check\n"
    assert job(tick(), "raid-check")["last_attempt"]["result"] == "intent"
    raid_complete(witnessed=True)
    uncertain = job(tick(), "raid-check")
    assert uncertain["last_attempt"]["result"] == "unverified" and uncertain["last_verified"] is None
    assert uncertain["reason"] == "sysfs_restore" and uncertain["next_retry"] is None
    assert tick("start", seconds=86400)["reason"] == "sysfs_restore"
    assert (md / "sync_action").read_text() == "idle\n"
    write(sysfs_record, sysfs_before.replace("8 2 ", "9 2 "))
    assert tick()["reason"] == "sysfs_restore"
    write(sysfs_record, sysfs_before)
    (work / "restore-blocked").unlink()
    assert tick()["reason"] == "settling"
    write(work / "lose-ack", "")
    pending = job(tick(), "raid-check")
    assert pending["state"] == "observing" and pending["last_attempt"]["result"] == "intent"
    assert not marker.exists() and (md / "sync_action").read_text() == "check\n"
    assert tick("stop", expected=1)["reason"] == "stopping"
    assert (md / "sync_action").read_text() == "check\n"
    raid_complete(witnessed=True)
    pending = job(tick(), "raid-check")
    assert pending["next_retry"] == wall + 86400 and pending["last_verified"] is None
    assert notices.read_text().count("maintenance-missed") == before_missed + 1
    print("PASS durable recovery, clock steps, coalescing, load admission, guards, order, member progress and journal migration")


if __name__ == "__main__":
    busybox = shutil.which("busybox")
    assert busybox, "BusyBox is required"
    if sys.argv[1:] in (["--park-veto"], ["--park-regression"]):
        with tempfile.TemporaryDirectory(prefix="revival-smart-park-") as fixture:
            work = Path(fixture) / "work"
            work.mkdir()
            exercise(work, busybox, park=sys.argv[1])
        sys.exit(0)
    if sys.argv[1:] == ["--ram-rollback"]:
        with tempfile.TemporaryDirectory(prefix="revival-smart-rollback-") as fixture:
            exercise(Path(fixture), busybox, rollback=True)
        sys.exit(0)
    with tempfile.TemporaryDirectory(prefix="revival-storage-maintenance-") as fixture:
        exercise(Path(fixture), busybox)
    with tempfile.TemporaryDirectory(prefix="revival-per-volume-") as fixture:
        exercise(Path(fixture), busybox, volume_tests=True)
