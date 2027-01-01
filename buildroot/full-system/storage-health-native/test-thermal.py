#!/usr/bin/env python3
"""Replay the existing synthetic RAID tests with only the thermal producer replaced."""
from hashlib import sha256
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

from generate import generate


HERE = Path(__file__).resolve().parent


def prepare(work, replacements, busybox):
    generate(work / "bin")
    for name in ("health-policy.sh", "health-compat.sh"):
        script = work / "bin" / name
        text = script.read_text()
        for old, new in replacements:
            text = text.replace(old, new)
        text = text.replace('smart_minutes=30\nif [ -e "$storage_policy" ]',
                            'smart_minutes=30\nstorage_policy=$W/interval\nif [ -e "$storage_policy" ]')
        script.write_text(text)

    # Complete a block read while CHECK POWER MODE is outstanding. The
    # delegated SMART refresh must keep the original snapshot, and the next
    # invocation must still account for the read.
    timeout = work / "bin/timeout"
    command = timeout.read_text()
    before = 'shift 8\n'
    assert command.count(before) == 1
    timeout.write_text(command.replace(before, before + '''if [ -f "$W/race" ] && [ "$1" = "$W/dev/sdb" ]; then
    echo '12 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0' >"$W/sys/block/sdb/stat"
    rm "$W/race"
fi
'''))

    # Keep the actual lock protocol, power-mode and SMART decisions. Only
    # redirect the fixture inputs, process identity and external tools.
    source = (HERE / "health.c").read_text()
    for old, new in (
        ("/run/", f"{work}/run/"), ("/sys/", f"{work}/sys/"), ("/dev/%s", f"{work}/dev/%s"),
        ("/proc/self/mountinfo", f"{work}/proc/self/mountinfo"), ("/proc/uptime", f"{work}/proc/uptime"),
        ("/usr/libexec/revival/", f"{work}/bin/"), ("/var/lib/revival-state", f"{work}/state"),
        ('"timeout"', f'"{work}/bin/timeout"'), ('"logger"', f'"{work}/bin/logger"'),
        ("system_device[64]", "system_device[PATH_MAX]"), ("dev[64],name", "dev[PATH_MAX],name"),
        ("path[128]", "path[PATH_MAX]"), ("powerfile[128]", "powerfile[PATH_MAX]"),
        ("S_ISBLK", "S_ISREG"), ("geteuid()==0", "geteuid()==getuid()"),
        ("st.st_uid==0", "st.st_uid==getuid()"), ("!st.st_uid", "st.st_uid==getuid()"),
        (f'strncmp(array,"{work}/sys/",5)', f'strncmp(array,"{work}/sys/",{len(str(work)) + 5})'),
        ('LIST("/bin/sh",', f'LIST("{busybox}","sh",'),
        ('execl("/bin/sh","sh",', f'execl("{busybox}","busybox","sh",'),
    ):
        assert old in source, old
        source = source.replace(old, new)
    assert not any(token in source.replace(str(work),"FIXTURE") for token in ('"/dev/', '"timeout"', '/usr/libexec/revival/'))
    fixture = work / "health.c"
    fixture.write_text(source)
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-O1", "-g", "-fsanitize=undefined",
                    "-fno-sanitize-recover=all", "-I", HERE, "-o", work / "native", fixture], check=True)


def mixed(work, busybox, marker, members, write, sample, command_log):
    """No disk activity from the host, internal test on a single member."""
    role = int(work.name[-1])
    peer = 1 - role
    write(work / "state/storage-standby", "60\n")
    assert all(d["timer_state"] == "applied" for d in sample(6021)["disks"])
    write(marker, "smart-long\n")
    write(work / (members[peer].name + "-mode"), "standby\n")
    baseline = command_log()
    probes = len(command_log(power=True))
    stats = [(m / "stat").read_bytes() for m in members]
    fan = HERE.parents[1] / "thermal-autonomy/stable"

    def target(at):
        script = """
        set -eu
        . "$1/fan-sensors.sh"
        . "$1/fan-policy.sh"
        production=0 run=$2/run sys=$2/sys md=$2/sys/class/block/md7/md
        if ! fan_cached_pair "$3"; then hdd0= hdd1=; fi
        fan_target medium 36000 "$hdd0" "$hdd1" normal
        """
        return subprocess.check_output([busybox, "sh", "-c", script, "fan", fan, work, str(at)],
                                       text=True).strip()

    for n, at in enumerate(range(6050, 6351, 30), 1):
        d = sample(at, "thermal")["disks"]
        active, resting = d[role], d[peer]
        assert active["power_state"] == "spinning" and resting["power_state"] == "standby"
        assert active["energy"]["smart_refresh"] == "maintenance"
        assert resting["energy"]["smart_refresh"] == "standby"
        assert active["sampled_uptime_seconds"] == 6020
        assert command_log() == baseline
        assert len(command_log(power=True)) == probes + 2 * n
        assert target(at) == ("medium" if at <= 6320 else "full"), at
        if at == 6320:
            assert target(6321) == "full"
    assert stats == [(m / "stat").read_bytes() for m in members]
    marker.unlink()
    (work / "state/storage-standby").unlink()
    d = sample(6380, "thermal")["disks"]
    assert d[role]["sampled_uptime_seconds"] == 6380
    assert d[peer]["power_state"] == "standby" and d[peer]["sampled_uptime_seconds"] == 6020
    assert len(command_log()) == len(baseline) + 1 and command_log()[-1].endswith("/" + members[role].name)
    assert target(6380) == "medium"
    print(f"PASS smart-long role {role}, peer standby, 11 cycles x 2 passive, stale 301 s full, active refresh")


def sharing(work, busybox, marker, members, write, sample, command_log):
    """Run the actual maintenance parser and both Health producers under mock ATA."""
    role = int(work.name[-1])
    peer = 1 - role
    disk = members[role]
    boot = "01234567-89ab-cdef-0123-456789abcdef"
    source = (HERE.parent / "storage-maintenance/revival-storage-maintenance").read_text()
    source = source[source.index("thermal_job()"):source.index("smart_log_result()")]
    source = source.replace("ls -ldn -- ", f"{work}/bin/ls -ldn -- ")
    job = marker.parent
    root = work / "run/revival-storage-health"
    key = f"{boot} smart-long 2027-01 20 10 11 {role} 1700000000 6021"
    write(work / "state/storage-standby", "60\n")
    assert all(d["timer_state"] == "applied" for d in sample(6021)["disks"])
    write(marker, "smart-long\n")
    write(work / (members[peer].name + "-mode"), "standby\n")
    write(work / "proc/sys/kernel/random/boot_id", boot + "\n")
    write(job / "smart-before", key + "\nlog\n")
    write(job / "resources", " 10 11\n")
    write(job / "generation", "a" * 64 + "\n")
    for i, member in enumerate(members):
        write(member / "device/wwid", f"naa.50014ee20123000{i}\n")
    monitor = work / "observer"
    write(monitor, r'''set -eu
umask 077
. "$W/topology"
. "$W/smart"
proc=$W/proc run=$W/run age=100 limit=172800
runtime=$W/run/revival-storage-maintenance sys=$W/sys dev=$W/dev
read -r boot job slot array_id disk_id0 disk_id1 role started started_uptime <"$runtime/smart-before"
expected=$(cat "$runtime/generation")
uptime=$1 phase=$2 array_mount_id=44 volume=primary level=raid1 member_count=2
''' + source + '''
thermal_job || exit 3
case "$4" in
    start) thermal_offer "$3" - - ;;
    scheduled) poll_running "$3" ;;
    reuse) if health_running "$3"; then printf yes; else printf no; fi ;;
    *) smart_status "$3" share ;;
esac
''')
    temp = "194 Temperature_Celsius 0x0022 100 100 000 Old_age Always - 33 (Min/Max 5/48)\n"
    def poll(at, data=temp, phase="running", code=249, status=0):
        write(work / "reply", f"SMART overall-health self-assessment test result: PASSED\n"
              f"Self-test execution status:      ( {code})  Self-test routine in progress...\n" + (data or ""))
        write(work / "status", f"{status}\n")
        result = subprocess.run([busybox, "sh", monitor, str(at), phase, disk, "start" if data is None else "poll"],
                                env={"PATH": "/usr/bin:/bin", "W": str(work), "BUSYBOX": busybox},
                                capture_output=True, text=True, timeout=5)
        assert not result.stderr, result
        if phase != "running":
            assert result.returncode == 3 and not hint.exists()
        else:
            assert result.returncode == 0, result
            if data is not None:
                assert result.stdout == ("unsupported" if status else "running" if code >= 240 else "passed"), result

    def consume(at, action="reuse", delay=0):
        write(work / "proc/uptime", f"{at+delay}.00 0.00\n")
        return subprocess.check_output([busybox, "sh", monitor, str(at), "running", disk, action],
                                       env={"PATH": "/usr/bin:/bin", "W": str(work), "BUSYBOX": busybox},
                                       timeout=4, text=True)

    def thermal():
        rows = (root / "thermal").read_text().splitlines()
        assert rows[peer+1].split()[3] == "standby"
        assert rows[role+1].split()[-1] == "-"
        return rows[role+1].split()[4:6]

    def tick(at, action="thermal"):
        return sample(at, action)["disks"][role]

    timeout = work / "bin/timeout"
    timeout.write_text(timeout.read_text().replace('if [ "$#" = 1 ]; then', r'''if [ "$#" = 1 ] && [ -f "$W/${target##*/}-pm-loss" ]; then
    echo suspending > "$W/sys/block/${target##*/}/device/power/runtime_status"
fi
if [ "$1:$2:$3" = "-H:-c:-A" ]; then
    cat "$W/reply"
    exit "$(cat "$W/status")"
fi
if [ "$3" = -c ]; then
    printf 'Self-test execution status:      ( 248)  Self-test routine in progress...\n'
    [ "$4:$5" = -b:exit ] || exit 99
    set -- "$1" "$2" "$6" "$7" "$8" "$9" "${10}"
fi
if [ "$#" = 1 ]; then'''))
    hint = job / "smart-thermal"
    initial = len(command_log())
    poll(6021, phase="intent")
    poll(6022, None)
    assert hint.read_text().endswith(" 6022 - -\n")
    poll(6040)
    good = hint.read_text()
    assert good.startswith(key + " ") and good.endswith(" 6040 249 33\n"), good
    assert tick(6050)["sampled_uptime_seconds"] == 6020
    assert thermal() == ["33", "6040"], (thermal(), good)
    protection = (work / "submitted").read_text().splitlines()[role+1].split()
    assert protection[3:5] == ["6020", "31"], protection
    assert tick(6080, "sample")["sampled_uptime_seconds"] == 6020
    assert thermal() == ["33", "6040"]
    for i, bad in enumerate((good.replace(boot, "0"*36), good.replace(" 6040 ", " 9000 "),
                             good.replace(" 10 11 ", " 19 11 "), good.replace("a"*64, "b"*64),
                             good + "trailing", good.replace(" 44 ", " 45 "), good.replace(" 6040 ", " 5500 "))):
        write(hint, bad)
        tick(6110 + 30*i)
        assert thermal() == ["31", "6020"], (bad, thermal())
    for bad in (temp * 2, temp.replace("33 ", "33x "), temp.replace("194 ", "190 ")):
        poll(6291, bad)
        assert hint.read_text().endswith(" 249 -\n")
    hint.unlink()
    poll(6292, code=0)
    poll(6293, status=2)
    assert not hint.exists()
    assert len(command_log()) == initial + 6
    # Confirmed start with no fresh shared temperature. Then 300 s polls
    # cover a 30 s consumer at a 15 s phase offset, in both role orders.
    poll(6300, None)
    first = len(command_log())
    observed = []
    for at in range(6320, 6950, 30):
        if at in (6410, 6710):
            poll(at-15)
        d = tick(at)
        assert d["energy"]["mode"] == "ata-native", d
        if d["energy"]["smart_refresh"] == "acquired":
            observed.append(at)
        degrees, stamp = thermal()
        assert 0 <= at-int(stamp) <= 210 and int(degrees) in (31, 33), (at, thermal(), d)
    assert observed == [6320, 6620, 6920], observed
    traffic = command_log()[first:]
    assert len(traffic) == 5 and all(c.endswith("/" + disk.name) for c in traffic), traffic
    offer = hint.read_text()
    assert " 6920 248 31 health " in offer, offer
    assert consume(6920) == "yes"
    assert consume(6919) == consume(6996) == "no"  # future / expired passive probe
    for bad in (offer.replace(" 248 ", " 241 "), offer.replace(" 248 ", " 0 "),
                offer.replace(" 31 health", " 32 health"), offer.replace("health ", "health 3"), offer.replace(" 44 ", " 45 "),
                offer.replace(" 6920 ", " 6921 "), offer + "tail", offer.replace(boot, "0"*36)):
        write(hint, bad)
        assert consume(6921) == "no", bad
    write(hint, offer)
    power_file = root / f"power-{role}"
    saved = power_file.read_text()
    write(power_file, " ".join(saved.split()[:9])+"\n")
    assert consume(6921) == "no"
    write(power_file, saved)
    write(disk / "device/iotmo_cnt", "0x2\n")
    fields = saved.split()
    fields[3] = "2"
    write(power_file, " ".join(fields)+"\n")
    assert consume(6921) == "no"  # newer passive probe already observed this timeout
    write(power_file, saved)
    assert consume(6921) == "no"
    write(disk / "device/iotmo_cnt", f"0x{role}\n")
    assert consume(6921, "scheduled") == "running" and hint.read_text() == offer
    assert consume(6922) == "yes"  # same observation time, never extended
    # Require the production consumer to reject a stalled publisher and
    # a missing producer. No additional intervention after proof expires.
    fan = HERE.parents[1] / "thermal-autonomy/stable"
    def accepted(now):
        script = """
        set -eu
        . "$1/fan-sensors.sh"
        production=0 run=$2/run sys=$2/sys md=$2/sys/class/block/md7/md
        fan_cached_pair "$3"
        """
        return subprocess.run([busybox, "sh", "-c", script, "fan", fan, work, str(now)]).returncode == 0
    assert accepted(6995) and not accepted(6996)
    hint.unlink()
    os.mkfifo(hint)
    assert tick(7220)["energy"]["smart_refresh"] == "maintenance"
    assert accepted(7220) and not accepted(7221)
    hint.unlink()
    assert len(command_log()) == first+5
    poll(7230, temp.replace("33 ", "48 "))
    assert tick(7250)["energy"]["smart_refresh"] == "acquired"
    assert thermal() == ["31", "7250"]
    poll(7440, None if role == 0 else temp)
    veto = work / (disk.name + "-pm-loss")
    write(veto, "")
    calls = command_log()
    suspended = tick(7460)
    assert suspended["power_state"] == "host-suspended" and not accepted(7460)
    assert command_log() == calls
    veto.unlink()
    write(disk / "device/power/runtime_status", "active\n")
    # Fail the SMART acquisition, not the initial power probe.
    write(work / (disk.name + "-output"), "no usable response\n")
    write(work / (disk.name + "-exit"), "2\n")
    assert tick(7490)["energy"]["smart_refresh"] == "failed"
    assert not accepted(7490) and len(command_log()) == len(calls)+1
    assert tick(7520)["energy"]["smart_refresh"] == "maintenance"
    assert not accepted(7520) and len(command_log()) == len(calls)+1
    # Simulate incomplete diagnostics with a plausible 194. The next valid
    # maintenance-only sample cannot postpone a complete Health acquisition.
    (work / (disk.name + "-output")).unlink()
    (work / (disk.name + "-exit")).unlink()
    poll(7680, None)
    assert tick(7700)["energy"]["smart_refresh"] == "acquired"
    diag = root / f"diagnostic-{role}"
    head, body = diag.read_text().splitlines()
    assert head.endswith("7700 yes")
    write(diag, head[:-3] + "no\n" + body + "\n")
    poll(7890)
    assert tick(7910)["energy"]["smart_refresh"] == "acquired"
    assert accepted(7910) and thermal() == ["31", "7910"]
    # Health alone renews the proof over two lost maintenance ticks.
    # No power response, PM transition or previous boot can certify running.
    base = len(command_log())
    seen = []
    for at in range(7940, 8571, 30):
        d = tick(at)
        if d["energy"]["smart_refresh"] == "acquired":
            seen.append(at)
        assert accepted(at) and 0 <= at-int(thermal()[1]) <= 210
        if at == 8030:
            assert consume(at) == "yes" and consume(at, delay=1) == consume(at+1) == "no"
    assert seen == [8120, 8330, 8540], seen
    assert len(command_log()) == base+3 and consume(8570, "scheduled") == "running"
    assert len(command_log()) == base+3
    write(work / (disk.name + "-mode"), "standby\n")
    assert tick(8600)["power_state"] == "standby"
    assert consume(8601) == "no"
    assert consume(8601, "scheduled") == "standby"
    assert not hint.exists()
    write(work / (disk.name + "-mode"), "healthy\n")
    poll(8650)
    assert tick(8660)["power_state"] == "spinning"
    write(work / "reply", "SMART overall-health self-assessment test result: PASSED\n"
          "Self-test execution status:      ( 0)  Completed\n")
    assert consume(8900, "scheduled") == "passed" and not hint.exists()
    assert all(c.endswith("/" + disk.name) for c in command_log()[base:])
    print(f"PASS role {role}, 2 lost polls, 120s reuse, terminal/standby independent, timeout veto")
    print(f"PASS role {role}, incomplete diagnostic cannot postpone full renewal")
    print(f"PASS role {role}, runtime PM loss, acquisition error, no immediate retry")
    print(f"PASS role {role}, age bound, 3 guarded Health renewals + 2 polls, FIFO, hot, stale")
    print(f"PASS role {role}, acknowledged, progress, temperature, cron, rejects, exit, standby peer")


def main():
    busybox = shutil.which("busybox")
    assert busybox and __debug__
    fixture = HERE.parent / "test-storage-health.py"
    source = fixture.read_text()
    assert sha256(source.encode()).hexdigest() == "911d9e3c874c0b176321ac2cd040c2ed731445491e7a40a30ac05cfd80134d09"
    # This fixture is also pinned by the storage-protection tests. Reuse its
    # synthetic paths and checks without adding dispatch code to the sampler.
    for old, new in (
        ('    for deployed, fixture in (', '    replacements = ('),
        ('    ):\n        assert deployed in source',
         '    )\n    for deployed, fixture in replacements:\n        assert deployed in source'),
        ('    def sample(uptime,', '    prepare(work, replacements, busybox)\n\n    def sample(uptime,'),
        ('[busybox, "sh", script, action],',
         '([work / "native", action] if action == "thermal" else [busybox, "sh", script, action]),'),
        ('    before_idle = command_log()', '''    if work.name.startswith("share"):
        return sharing(work, busybox, marker, members, write, sample, command_log)
    if work.name in ("mixed0", "mixed1"):
        return mixed(work, busybox, marker, members, write, sample, command_log)
    if work.name == "extended":
        # A long test reserves the volume. The full compatibility path
        # keeps passive checks but defers ordinary SMART during quiet.
        write(marker, "smart-long\\n")
        before = command_log()
        probes = len(command_log(power=True))
        for at in (6050, 6051, 6230, 6350):
            disks = sample(at, "thermal")["disks"]
            assert all(d["power_state"] == "spinning" for d in disks)
            assert all(d["energy"]["smart_refresh"] == "maintenance" for d in disks), disks
            assert command_log() == before
        assert len(command_log(power=True)) == probes + 6
        # Timeout increases must still force a guarded temperature refresh.
        write(members[0] / "device/iotmo_cnt", "0x1\\n")
        disks = sample(6380, "thermal")["disks"]
        assert [d["sampled_uptime_seconds"] for d in disks] == [6380, 6020], disks
        assert len(command_log()) == len(before) + 1
        marker.unlink()
        disks = sample(6410, "thermal")["disks"]
        assert [d["sampled_uptime_seconds"] for d in disks] == [6380, 6410], disks
        assert len(command_log()) == len(before) + 2
        print("PASS smart-long, passive reuse, guarded refresh on timeout, release")
        return
    before_idle = command_log()'''),
        ('    observed_wake = sample(8600)["disks"][0]',
         '    (work / "race").touch()\n    observed_wake = sample(8600, "thermal")["disks"][0]\n'
         '    assert not (work / "race").exists()'),
        ('    write(members[0] / "stat", "12 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\\n")',
         '    assert (members[0] / "stat").read_text().startswith("12 ")'),
    ):
        assert old in source
        source = source.replace(old, new, 1)
    namespace = {"__file__": str(fixture), "__name__": "fixture", "prepare": prepare, "mixed": mixed, "sharing": sharing}
    exec(compile(source, str(fixture), "exec"), namespace)
    with tempfile.TemporaryDirectory() as directory:
        for name in ("share0", "share1", "mixed0", "mixed1"):
            namespace["exercise"](Path(directory) / name, busybox)
        namespace["exercise"](Path(directory) / "extended", busybox)
        namespace["exercise"](Path(directory), busybox)
        namespace["exercise"](Path(directory) / "wakes", busybox, wakes=True)
        namespace["exercise"](Path(directory) / "residual", busybox, bbl=True)
    namespace["trend_windows"](busybox)
    print("PASS native thermal, shell lifecycle, guarded SMART, cache, storage events and trends")


if __name__ == "__main__":
    main()
