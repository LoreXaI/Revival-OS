#!/usr/bin/env python3
"""Exercise the RTC boot script against an isolated BusyBox fixture."""

import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
BUSYBOX = shutil.which("busybox")
TREE = Path("sys/firmware/devicetree/base")
NODE = TREE / "ocp@f1000000/i2c@11000/s35390a@30"
DEVICE = Path("sys/devices/platform/ocp@f1000000/f1011000.i2c/i2c-0/0-0030")
DRIVER = Path("sys/bus/i2c/drivers/rtc-s35390a")
RTC = Path("sys/class/rtc/rtc0")
POLICY = Path("var/lib/revival-state/rtc-time")
RELEASE = "6.12.119-hw1-revival-direct-services"
LCD_RELEASE = "6.12.119-lcd-lab-revival-direct-services"
EPOCH = "1796013030"
COMMANDS = r'''#!/bin/sh
set -eu
root=$FIXTURE_ROOT
cmd=${0##*/}
case "$cmd" in
    id) printf '0\n' ;;
    uname) cat "$root/release" ;;
    ls) /bin/ls "$@" | "$FIXTURE_BUSYBOX" awk -v owner="$FIXTURE_OWNER" -v group="$FIXTURE_GROUP" '
        {$3=owner; $4=group; print}
    ' ;;
    date)
        case "$*" in
            '-u +%s') cat "$root/clock" ;;
            '-u -s @'*)
                printf '%s\n' "$cmd $*" >> "$root/calls"
                [ ! -e "$root/date-fails" ] || exit 1
                printf '%s\n' "${3#@}" > "$root/clock"
                ;;
            *) exit 2 ;;
        esac
        ;;
    modprobe)
        printf '%s\n' "$cmd $*" >> "$root/calls"
        [ ! -e "$root/module-fails" ]
        ;;
    cat)
        if [ "${1##*/}" = since_epoch ] && [ -e "$root/rtc-stalls" ]; then
            trap '' TERM
            exec "$FIXTURE_BUSYBOX" sleep 30
        fi
        exec "$FIXTURE_BUSYBOX" cat "$@"
        ;;
    flock) exec /usr/bin/flock "$@" ;;
    timeout)
        case "$6" in
            /*) exec "$FIXTURE_BUSYBOX" timeout "$@" ;;
            *)
                target=$root/bin/$6
                shift 6
                exec "$FIXTURE_BUSYBOX" timeout -s TERM -k 1 2 "$target" "$@"
                ;;
        esac
        ;;
    *) exec "$FIXTURE_BUSYBOX" "$cmd" "$@" ;;
esac
'''
REQUIRE = '''#!/bin/sh
[ "$1" = require ] && [ -e "$FIXTURE_ROOT/state-verified" ]
'''


def write(path, content, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    path.chmod(mode)


class Fixture:
    def __init__(self, root):
        self.root = root
        self.policy = root / POLICY
        self.rtc = root / RTC
        self.epoch = root / DEVICE / "rtc/rtc0/since_epoch"
        self.service = root / "etc/init.d/S42revival-rtc-time"
        self.env = os.environ | {
            "FIXTURE_ROOT": str(root), "FIXTURE_BUSYBOX": BUSYBOX,
            "FIXTURE_OWNER": "0", "FIXTURE_GROUP": "0",
        }
        write(root / "usr/sbin/revival-state", REQUIRE, 0o700)
        subprocess.run(["sh", HERE / "install-rtc-time.sh", root], check=True)
        assert self.service.stat().st_mode & 0o777 == 0o755
        assert not self.policy.exists()
        # Retarget only the installed script's filesystem paths in the fixture.
        content = self.service.read_text()
        content = content.replace("PATH=/usr/sbin:/usr/bin:/sbin:/bin", f"PATH={root}/bin")
        for prefix in ("/var/lib/revival-state/", "/sys/", "/run/", "/usr/sbin/revival-state"):
            content = content.replace(prefix, str(root) + prefix)
        write(self.service, content, 0o755)
        write(root / "bin/command", COMMANDS, 0o700)
        for name in ("id", "uname", "ls", "awk", "date", "modprobe", "cat", "cmp", "timeout", "flock", "readlink"):
            (root / "bin" / name).symlink_to("command")
        (root / "run").mkdir()
        (root / "state-verified").touch()
        write(root / "release", RELEASE + "\n")
        write(root / "clock", "90\n")
        write(root / TREE / "compatible", b"qnap,ts419\0marvell,kirkwood\0")
        write(root / NODE / "compatible", b"s35390a\0")
        write(self.epoch, EPOCH + "\n")
        self.rtc.parent.mkdir(parents=True)
        self.rtc.symlink_to(self.epoch.parent)
        (root / DRIVER).mkdir(parents=True)
        (root / DEVICE / "driver").symlink_to(root / DRIVER)

    def start(self, *args, **overrides):
        return subprocess.run(["sh", self.service, *(args or ("start",))],
                              env=self.env | overrides, check=True, capture_output=True,
                              text=True, timeout=8)

    def calls(self):
        path = self.root / "calls"
        return path.read_text().splitlines() if path.exists() else []

    def assert_no_clock_change(self):
        assert (self.root / "clock").read_text() == "90\n"
        assert not any(call.startswith("date ") for call in self.calls())


def test_policy(f):
    assert f.start().stdout == ""
    write(f.policy, "enable\n")
    (f.root / "state-verified").unlink()
    assert "Verified state" in f.start().stderr
    (f.root / "state-verified").touch()
    for invalid, mode in (("enable", 0o600), ("enable\n\n", 0o600), ("enable\n", 0o644), ("denied\n", 0o600)):
        write(f.policy, invalid, mode)
        assert "Invalid rtc-time policy" in f.start().stderr
    write(f.policy, "enable\n")
    for owner in ("FIXTURE_OWNER", "FIXTURE_GROUP"):
        assert "Invalid rtc-time policy" in f.start(**{owner: "1000"}).stderr
    f.policy.unlink()
    write(f.root / "policy-alias", "enable\n")
    f.policy.symlink_to(f.root / "policy-alias")
    assert "Invalid rtc-time policy" in f.start().stderr
    assert not f.calls()
    f.assert_no_clock_change()


def test_platform(f):
    write(f.policy, "enable\n")
    for unrelated in ("6.12.119-revival-direct-services", LCD_RELEASE + "-unreviewed"):
        write(f.root / "release", unrelated + "\n")
        assert "Kernel release" in f.start().stderr
        assert not f.calls()
    write(f.root / "release", RELEASE + "\n")
    write(f.root / NODE / "compatible", b"untested-driver\0")
    assert "device tree" in f.start().stderr
    assert not f.calls()
    write(f.root / NODE / "compatible", b"s35390a\0")
    (f.root / "module-fails").touch()
    assert "module could not be loaded" in f.start().stderr
    assert f.calls() == ["modprobe i2c-mv64xxx"]
    (f.root / "module-fails").unlink()
    f.rtc.unlink()
    f.rtc.symlink_to(f.root / "elsewhere")
    assert "does not match the Seiko" in f.start().stderr
    f.rtc.unlink()
    f.rtc.symlink_to(f.epoch.parent)
    (f.root / DEVICE / "driver").unlink()
    assert "does not match the Seiko" in f.start().stderr
    f.assert_no_clock_change()


def test_calendar(f):
    write(f.policy, "enable\n")
    f.epoch.unlink()
    assert "calendar is unreadable" in f.start().stderr
    for invalid in ("90", "1704067199", "2145916800", "-1", "garbage", "1796013030\n1"):
        write(f.epoch, invalid + "\n")
        assert "outside 2024" in f.start().stderr
    (f.root / "rtc-stalls").touch()
    assert "calendar is unreadable" in f.start().stderr
    (f.root / "rtc-stalls").unlink()
    f.assert_no_clock_change()
    write(f.epoch, EPOCH + "\n")
    (f.root / "date-fails").touch()
    assert "system clock could not be set" in f.start().stderr
    assert (f.root / "clock").read_text() == "90\n"


def test_success(f):
    write(f.policy, "enable\n")
    write(f.epoch, "1704067200\n")
    assert "UTC epoch 1704067200" in f.start().stdout
    assert f.calls() == ["modprobe i2c-mv64xxx", "modprobe rtc-s35390a", "date -u -s @1704067200"]
    assert f.epoch.read_text() == "1704067200\n"
    assert f.start().stdout == ""
    assert f.start("stop").stdout == ""
    assert len(f.calls()) == 3
    assert (f.root / "clock").read_text() == "1704067200\n"


def test_lcd_lab(f):
    write(f.root / "release", LCD_RELEASE + "\n")
    write(f.policy, "enable\n")
    write(f.root / NODE / "compatible", b"unrelated-rtc\0")
    assert "device tree" in f.start().stderr
    assert not f.calls()
    f.assert_no_clock_change()
    write(f.root / NODE / "compatible", b"s35390a\0")
    test_success(f)


def test_lock(f):
    write(f.policy, "enable\n")
    with (f.root / "run/revival-time-sync.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert "Another time synchronization" in f.start().stderr
    assert not f.calls()
    f.assert_no_clock_change()


if __name__ == "__main__":
    if not BUSYBOX:
        raise SystemExit("The RTC fixture requires host BusyBox.")
    for test in (test_policy, test_platform, test_calendar, test_success, test_lcd_lab, test_lock):
        with tempfile.TemporaryDirectory(prefix="revival-rtc-fixture-") as directory:
            test(Fixture(Path(directory)))
        print(f"PASS {test.__name__}")
