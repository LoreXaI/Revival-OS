#!/usr/bin/env python3
"""Run the event publisher and sampler against an isolated, standby-safe topology fixture."""

import argparse
import fcntl
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def write(path, content, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(mode)
    return path


def run_fixture(work, awk):
    runtime = work / "run/revival-storage-events"
    state = work / "state"
    boot = "a18f07ce-99a1-4517-9437-56668854dd6f"
    sys = work / "sys"
    md = sys / "class/block/md7"
    data = sys / "devices/platform/ata2/host0/block/sda"
    proc = work / "proc"
    dev = work / "dev"
    state.mkdir(mode=0o700)
    native = work / "mdadm"
    evaluator = work / "storage-protection"
    helper_paths = {
        "/usr/libexec/revival/storage-protection": evaluator,
        "/usr/lib/revival/storage-events-lib.sh": work / "common",
        "/usr/lib/revival/storage-topology.sh": work / "topology",
        "/usr/lib/revival/storage-settings.sh": work / "settings",
        "/usr/lib/revival/storage-smart-trends.sh": work / "trends",
        "/usr/lib/revival/storage-alert-cache.sh": work / "alert-cache",
        "/usr/libexec/revival/storage-event": work / "event",
        "/usr/libexec/revival/storage-md-event": work / "md-event",
        "/usr/sbin/revival-state": work / "require-state",
        "run=/run": f"run={work}/run",
        "sys=/sys": f"sys={sys}",
        "proc=/proc": f"proc={proc}",
        "/proc/uptime": f"{proc}/uptime",
        "dev=/dev": f"dev={dev}",
        "state=/var/lib/revival-state": f"state={state}",
        "mdadm_binary=/sbin/mdadm": f"mdadm_binary={native}",
        "ls -ldn --": f"{work}/fake-ls -ldn --",
        "$(id -u)": "0",
        "kill -TERM ": f"{work}/fake-stop ",
        "flock ": f"{work}/fake-flock ",
        "awk ": f"{work}/test-awk ",
        "logger -p": f"{work}/fake-logger -p",
        "df -P ": f"{work}/fake-df -P ",
        "date +%s": f"cat {work}/epoch",
        " -b ": " -f ",
    }

    def relocate(raw):
        for old, new in helper_paths.items():
            raw = raw.replace(old, str(new))
        return raw

    for source, target in (("storage-events-lib.sh", "common"), ("storage-event", "event"),
                           ("storage-md-event", "md-event"), ("revival-storage-events", "monitor"),
                           ("storage-smart-trends.sh", "trends"), ("storage-alert-cache.sh", "alert-cache"),
                           ("storage-alert-ack", "alert-ack")):
        write(work / target, relocate((HERE / source).read_text()), 0o700)
    topology = (HERE.parent / "storage-policy/storage-topology.sh").read_text()
    write(work / "topology", relocate(topology))
    write(work / "settings", '''load_storage_settings() {
    raid_monitor_seconds=30
    capacity_warn_percent=90
    capacity_check_minutes=5
    kernel_check_minutes=10
}
''')
    write(work / "require-state", f'#!/bin/sh\ntest "$1" = require && test ! -e "{work / "unavailable-state"}"\n',
          0o700)
    write(work / "fake-ls", '#!/bin/sh\nls "$@" | awk \'{$3=0; $4=0; print}\'\n', 0o700)
    write(work / "fake-logger", f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{work / "log"}"\n', 0o700)
    write(work / "fake-df", f'#!/bin/sh\ncat "{work / "df-value"}"\n', 0o700)
    write(work / "fake-stop", f'#!/bin/sh\ntest "$1" = 900003 && rm -r "{proc}/900003"\n', 0o700)
    write(work / "fake-flock", '#!/bin/sh\ntest "$#" = 2 && test "$1" = -n && exec flock "$@"\n', 0o700)
    write(work / "test-awk", f'#!/bin/sh\nexec {shlex.join(awk)} "$@"\n', 0o700)
    write(native, f'''#!/usr/bin/env python3
from pathlib import Path
import os
import sys

assert sys.argv[1:8] == [
    "--monitor", "--config=none", "--no-sharing", "--delay", "30",
    "--program", "{work / "md-event"}",
]
assert sys.argv[8:] == ["--daemonise", "--pid-file", "{runtime / "monitor.pid"}", "{dev / "md7"}"]
Path(sys.argv[-2]).write_text("900003\\n")
proc = Path("{proc}/900003")
proc.mkdir()
(proc / "exe").symlink_to("{native}")
(proc / "cmdline").write_bytes(b"\\0".join(os.fsencode(arg) for arg in sys.argv) + b"\\0")
(proc / "stat").write_text("900003 (mdadm) S " + "0 " * 18 + "493\\n")
''', 0o700)

    write(proc / "sys/kernel/random/boot_id", boot + "\n")
    write(proc / "uptime", "100.00 0.00\n")
    write(work / "epoch", "1770000000\n")
    write(proc / "self/mountinfo", "119 1 9:7 / /srv/revival/data ro - ext4 /dev/md7 ro\n")
    write(work / "run/revival-raid-startup.owner", "55 9:7 fixture 119\n")
    write(dev / "md7", "")
    write(dev / "sda", "")
    write(md / "diskseq", "55\n")
    write(md / "dev", "9:7\n")
    (sys / "dev/block").mkdir(parents=True)
    (sys / "dev/block/9:7").symlink_to(md)
    write(md / "md/level", "raid1\n")
    write(md / "md/degraded", "0\n")
    write(md / "md/rd0/state", "in_sync\n")
    write(data / "sda3/partition", "3\n")
    write(data / "queue/rotational", "1\n")
    write(data / "diskseq", "77\n")
    write(data / "device/ioerr_cnt", "0x2\n")
    write(data / "device/iotmo_cnt", "0x0\n")
    wwid = write(data / "device/wwid", "naa.0123456789abcdef\n")
    write(sys / "fs/ext4/md7/errors_count", "3\n")
    (md / "md/rd0/block").symlink_to(data / "sda3")
    (sys / "block").mkdir()
    (sys / "block/sda").symlink_to(data)
    write(work / "df-value", "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/md7 100 94 6 94% /srv/revival/data\n")
    cache = write(work / "run/revival-storage-health/drive-0", "77 1:1 99 warning 39 1 2 3\n")

    capacity = work / "capacity-called"
    write(evaluator, f"""#!/bin/sh
set -eu
if [ "$#" = 2 ] && [ "$1" = try-lock ]; then
    case "$2" in 8|9) ;; *) exit 2 ;; esac
    [ ! -e "{work}/fail-$2" ] || exit 1
    flock -n -E 75 "$2"
    if [ "$2" = 9 ] && [ -e "{work}/stop-during" ]; then : > "{runtime}/stopping"; fi
    exit 0
fi
[ "$#" = 3 ] && [ "$*" = "evaluate-capacity 5 90" ] || exit 2
[ ! -e /proc/$$/fd/8 ]
[ ! -e /proc/$$/fd/9 ]
# A shell parent still holding a reference to either lock would fail here.
exec 6>"{runtime}/sample.lock" 7>"{work}/run/revival-raid-startup.lock"
flock -n 6
flock -n 7
: > "{capacity}"
if [ -e "{work}/capacity-rc" ]; then read -r rc < "{work}/capacity-rc"; exit "$rc"; fi
""", 0o700)

    # Exercise the target shell when present, including its timeout watchdog.
    busybox = shutil.which("busybox")

    def call(command, *args, expected=0, input_data=None, evaluated=None):
        if capacity.exists():
            capacity.unlink()
        shell = [busybox, "sh"] if command == "monitor" and busybox else []
        outcome = subprocess.run([*shell, work / command, *args], input=input_data,
                                 capture_output=True, text=True, timeout=12)
        assert outcome.returncode == expected, (command, args, outcome)
        if evaluated is None:
            evaluated = command == "monitor" and args != ("stop",) and expected == 0
        assert capacity.exists() == evaluated, (command, args, outcome)

    def event_status():
        return json.loads((runtime / "status.json").read_text())

    def events():
        return event_status()["events"]

    trend_status = work / "run/revival-smart-trends/status.json"
    trend_saved = state / "storage-events/smart-trends.tsv"

    def trend():
        return json.loads(trend_status.read_text())["disks"][0]

    call("monitor", "stop")
    call("monitor", "sample", expected=1)
    evaluator.rename(work / "disabled")
    call("monitor", "start", expected=1)
    (work / "disabled").rename(evaluator)
    for fd, path in ((8, runtime / "sample.lock"), (9, work / "run/revival-raid-startup.lock")):
        with path.open("a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            call("monitor", "sample", expected=75)
        failure = work / f"fail-{fd}"
        failure.touch()
        call("monitor", "sample", expected=1)
        failure.unlink()
    assert not (runtime / "monitor-owner").exists()
    call("monitor", "start")
    assert [entry["code"] for entry in events()] == ["smart-warning", "ext4-errors", "space-low"], events()
    assert (runtime / "monitor-owner").read_text() == "900003 493 55 30\n"
    assert (runtime / "lcd-alert").read_text() == "v1 100 warning space-low\n"
    assert (state / "storage-events/history.tsv").exists()
    assert (runtime / "status.json").stat().st_mode & 0o777 == 0o644
    assert trend()["name"] == "sda"
    assert trend()["points"][0] == {
        "time": 1769999999, "temperature_c": 39, "reallocated_sectors": 1,
        "pending_sectors": 2, "uncorrectable_sectors": 3,
    }
    first_history = trend_saved.read_bytes()
    assert len(first_history.splitlines()) == 1 and first_history.startswith(b"w")
    assert "0123456789abcdef" not in trend_status.read_text()
    call("monitor", "sample")
    assert len(events()) == 3, events()
    for rc in (75, 1):
        write(work / "capacity-rc", f"{rc}\n")
        call("monitor", "sample", expected=rc, evaluated=True)
    (work / "capacity-rc").unlink()
    # New SMART result is seen even when the next extra kernel sample is 10 min away.
    write(proc / "uptime", "160.00 0.00\n")
    write(work / "epoch", "1770000060\n")
    write(cache, "77 2:2 159 failed 40 1 3 4\n")
    call("event", "error", "smart-failed", "sda: esito SMART non riuscito")
    write(cache.parent / "critical-smart-0", "77 159\n")
    call("monitor", "sample")
    assert events()[-1]["code"] == "smart-failed", events()
    assert len(events()) == 4, events()
    assert [point["pending_sectors"] for point in trend()["points"]] == [2, 3]
    assert trend_saved.read_bytes() == first_history
    write(cache, "75 2:2 160 healthy 40 0 0 0\n")
    call("monitor", "sample")
    assert events()[-1]["code"] == "smart-failed", events()

    call("md-event", "Fail", str(dev / "md1"), "unknown")
    assert len(events()) == 4
    call("md-event", "Fail", str(dev / "md7"), "unknown")
    assert events()[-1]["code"] == "raid-failed"
    write(md / "md/degraded", "1\n")
    call("monitor", "sample")
    assert events()[-1]["code"] == "raid-degraded", events()
    write(md / "md/degraded", "0\n")
    call("monitor", "sample")
    assert events()[-1]["code"] == "raid-recovered"
    assert not (runtime / "lcd-alert").exists()
    write(proc / "self/mountinfo", "120 1 9:7 / /srv/revival/data ro - ext4 /dev/md7 ro\n")
    call("md-event", "Fail", str(dev / "md7"))
    assert events()[-1]["code"] == "raid-recovered"

    call("monitor", "stop")
    call("monitor", "sample", expected=76)
    assert not (proc / "900003").exists()
    call("md-event", "Fail", str(dev / "md7"))
    assert events()[-1]["code"] == "raid-recovered"
    call("event", "warning", "ignored-while-stopped", "Test")
    assert events()[-1]["code"] == "raid-recovered"
    call("monitor", "start")
    call("event", "warning", "unsafe-space", '" escape', expected=2)
    call("event", "warning", "invalid\nextra", "Test", expected=2)
    for index in range(55):
        call("event", "info", f"maint-{index}", "a" * 128)
    assert len((runtime / "history.tsv").read_text().splitlines()) == 48
    assert len(events()) == 32 and events()[-1]["code"] == "maint-54"
    assert (runtime / "status.json").stat().st_size <= 8192
    for path in ("history.tsv", "persistent-loaded", "status.json"):
        (runtime / path).unlink()
    call("event", "init")
    assert len(events()) == 32 and events()[-1]["code"] == "maint-54"
    # After a new boot reload by WWID rather than sdX. The sample arrives while
    # the cached statistics file is the only source of raw SMART attributes.
    shutil.rmtree(trend_status.parent)
    write(proc / "self/mountinfo", "119 1 9:7 / /srv/revival/data ro - ext4 /dev/md7 ro\n")
    write(proc / "uptime", "90000.00 0.00\n")
    write(work / "epoch", "1770090000\n")
    write(cache, "77 3:3 89999 warning 42 3 6 8\n")
    call("monitor", "sample")
    assert [point["pending_sectors"] for point in trend()["points"]] == [2, 6]
    assert len(trend_saved.read_bytes().splitlines()) == 2
    assert trend_status.stat().st_mode & 0o777 == 0o644
    # A different controller member taking the same name gets a new series.
    write(wwid, "naa.fedcba9876543210\n")
    write(data / "diskseq", "78\n")
    write(proc / "uptime", "90060.00 0.00\n")
    write(work / "epoch", "1770090060\n")
    write(cache, "78 1:1 90059 healthy 30 0 0 0\n")
    call("monitor", "sample")
    assert [point["pending_sectors"] for point in trend()["points"]] == [0]
    assert len(trend_saved.read_bytes().splitlines()) == 2  # six-hour write throttle
    wwid.unlink()
    write(data / "diskseq", "79\n")
    write(proc / "uptime", "111660.00 0.00\n")
    write(work / "epoch", "1770111660\n")
    write(cache, "79 1:1 111659 warning 30 0 1 0\n")
    call("monitor", "sample")
    assert [point["pending_sectors"] for point in trend()["points"]] == [1]
    assert all(row.startswith(b"w") for row in trend_saved.read_bytes().splitlines())
    stable_id = first_history.split()[0].decode()
    write(trend_saved, "".join(
        f"{stable_id} {1750000000 + index * 86400} 31 0 {index} 0\n" for index in range(32)
    ))
    shutil.rmtree(trend_status.parent)
    write(wwid, "naa.0123456789abcdef\n")
    write(data / "diskseq", "80\n")
    call("monitor", "sample")
    assert [point["pending_sectors"] for point in trend()["points"]] == list(range(16, 32))
    assert trend_status.stat().st_size < 8192

    # SAT sense responses from successful SMART probes can increase ioerr_cnt.
    write(proc / "uptime", "112260.00 0.00\n")
    write(data / "device/ioerr_cnt", "0x4\n")
    call("monitor", "sample")
    assert not any(entry["code"] == "scsi-timeouts" for entry in events())
    write(proc / "uptime", "112860.00 0.00\n")
    write(data / "device/iotmo_cnt", "0x1\n")
    call("monitor", "sample")
    assert events()[-1]["code"] == "scsi-timeouts", events()
    assert events()[-1]["message"] == "sda timeout SCSI: incremento di 1", events()

    write(runtime / "history.tsv", "1770111660\twarning\tsata-errors\tsda SATA/SCSI: 2 nuovi errori\n")
    call("event", "init")
    assert events() == [{
        "time": 1770111660, "severity": "info", "code": "scsi-counter-history",
        "message": "Contatore SCSI storico da correlare (sda SATA/SCSI: 2 nuovi errori)",
    }], events()
    assert "\twarning\tsata-errors\t" in (runtime / "history.tsv").read_text()

    def episode(index, severity="error", stamp=112860):
        identifier = f"{index:032x}"
        path = write(runtime / "active-alert", f"v2 {stamp} {severity} smart-failure 2 {identifier}\n")
        return identifier, path

    def visible():
        return json.loads(subprocess.check_output(
            ["sh", "-ec", 'run=$1; . "$2"; storage_alert_json', "test", work / "run", work / "alert-cache"],
            text=True,
        ))

    identifier, active = episode(1, stamp=112500)
    original = active.read_bytes()
    assert visible() == {"id": identifier, "severity": "error", "code": "smart-failure", "bay": 2, "acknowledged": False}
    call("alert-ack", "invalid", expected=2)
    call("alert-ack", "2" * 32, expected=3)
    call("alert-ack", identifier)
    call("alert-ack", identifier)
    assert visible()["acknowledged"] and active.read_bytes() == original
    assert (runtime / "alert-acknowledged").read_text() == identifier + "\n"
    saved_events = state / "storage-events/history.tsv"
    protected = [active, runtime / "alert-acknowledged", runtime / "lcd-alert",
                 runtime / "monitor-owner", trend_saved, trend_status, work / "log"]
    # The monitor may already be stopped at this point.
    protected = {path: path.read_bytes() for path in protected if path.exists()}
    revision = event_status()["revision"]
    call("event", "info", "new-event", "Arrived while confirming")
    call("event", "clear-history", input_data=revision + "\n", expected=3)
    assert events()[-1]["code"] == "new-event"
    assert b"\tnew-event\t" in saved_events.read_bytes()
    revision = event_status()["revision"]
    call("event", "clear-history", input_data="invalid\n", expected=2)
    unavailable = work / "unavailable-state"
    unavailable.touch()
    call("event", "clear-history", input_data=revision + "\n", expected=1)
    assert event_status()["revision"] == revision and saved_events.read_bytes()
    unavailable.unlink()
    protected[work / "log"] = (work / "log").read_bytes()
    call("event", "clear-history", input_data=revision + "\n")
    assert events() == []
    assert not saved_events.read_bytes() and not (runtime / "history.tsv").read_bytes()
    assert all(path.read_bytes() == before for path, before in protected.items())
    assert visible()["acknowledged"]
    # A fresh boot uses the cleared copy, and later appends still publish.
    (runtime / "history.tsv").unlink()
    (runtime / "persistent-loaded").unlink()
    call("event", "init")
    assert events() == []
    call("event", "error", "new-failure", "Separate new failure")
    assert [item["code"] for item in events()] == ["new-failure"]
    # Recover if the process reached the persistent rename and then stopped.
    saved_events.write_text("")
    write(runtime / "clear-pending", "")
    call("event", "info", "post-recovery", "Event arrived after interrupted clear")
    assert [item["code"] for item in events()] == ["post-recovery"]
    assert not (runtime / "clear-pending").exists()
    assert b"\tpost-recovery\t" in saved_events.read_bytes()
    # State can become available after an event was published from RAM alone.
    (runtime / "persistent-loaded").unlink()
    write(saved_events, "1770111659\twarning\tpersistent-only\tRecovered from p2\n")
    unavailable.touch()
    call("event", "info", "ram-only", "Stored in RAM until verified state returns")
    revision = event_status()["revision"]
    unavailable.unlink()
    call("event", "clear-history", input_data=revision + "\n", expected=3)
    assert [item["code"] for item in events()] == ["persistent-only", "post-recovery", "ram-only"]
    assert b"\tpersistent-only\t" in saved_events.read_bytes()
    call("event", "clear-history", input_data=event_status()["revision"] + "\n")
    assert events() == [] and not saved_events.read_bytes()
    identifier, _ = episode(2, "warning", stamp=112500)
    call("alert-ack", identifier, expected=3)
    assert visible() is None
    identifier, _ = episode(3, "error", stamp=113000)
    call("alert-ack", identifier, expected=3)
    assert visible() is None
    identifier, active = episode(4, "info")
    call("alert-ack", identifier, expected=3)
    active.write_text(active.read_text() + "malformed")
    assert visible() is None
    for index in range(10, 44):
        identifier, active = episode(index)
        call("alert-ack", identifier)
    assert len((runtime / "alert-acknowledged").read_text().splitlines()) == 32
    assert visible()["acknowledged"]
    active.unlink()
    assert visible() is None
    call("event", "error", "heat", "Temperature alarm")
    lcd = (runtime / "lcd-alert").read_bytes()
    for index, code in enumerate(("raid-bbl", "raid-bbl-overlap", "raid-bbl-unknown"), 50):
        level = "warning" if code == "raid-bbl-unknown" else "error"
        identifier = f"{index:032x}"
        write(active, f"v2 112860 {level} {code} - {identifier}\n")
        assert visible() == {"id": identifier, "code": code, "severity": level, "bay": None, "acknowledged": False}
        call("alert-ack", identifier)
        assert visible()["acknowledged"]
    active.unlink()
    assert visible() is None
    for level, code in (("error", "raid-bbl"), ("error", "raid-bbl-overlap"),
                        ("warning", "raid-bbl-unknown"), ("info", "raid-bbl-cleared"),
                        ("warning", "volume-space-low"), ("info", "volume-space-recovered"),
                        ("error", "volume-space-critical")):
        call("event", level, code, "Volume /srv/revival/volumes/test")
        assert events()[-1]["code"] == code
        assert (runtime / "lcd-alert").read_bytes() == lcd
    write(active, f"v2 112860 warning space-low - {'b' * 32}\n")
    assert visible()["code"] == "space-low" and visible()["bay"] is None

    # Unowned array takes the other terminal path. Shutdown may begin mid-sample.
    (work / "run/revival-raid-startup.owner").unlink()
    write(work / "capacity-rc", "75\n")
    call("monitor", "sample", expected=75, evaluated=True)
    assert not (runtime / "monitor-owner").exists()
    (work / "capacity-rc").unlink()
    (work / "stop-during").touch()
    call("monitor", "sample", expected=76)
    assert (runtime / "stopping").exists()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--awk", help="awk interpreter command, including any explicit emulator arguments")
    args = parser.parse_args()
    busybox = shutil.which("busybox")
    awk = shlex.split(args.awk) if args.awk else [busybox, "awk"] if busybox else ["awk"]
    with tempfile.TemporaryDirectory(prefix="revival-storage-events-") as temporary:
        run_fixture(Path(temporary), awk)
    print("PASS managed MD identity and PID, SMART dedup and trends, SCSI timeout/ext4/capacity events and bounded boot history")
    print("PASS passive active alert validation, critical retention, conflict and bounded acknowledgement")
    print("PASS history clear conflict, state unavailable, active diagnostics, restart and interrupted clear recovery")
