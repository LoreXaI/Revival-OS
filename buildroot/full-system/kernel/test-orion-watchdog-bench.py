#!/usr/bin/env python3
"""Check the Orion client lifecycle through an ioctl fixture backed by /dev/null."""

import os
from pathlib import Path
import signal
import subprocess
from tempfile import TemporaryDirectory
import time


MOCK = r"""
#include <linux/watchdog.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

static void append(const char *event)
{
    FILE *log = fopen(WD_RUN "/events", "a");
    fputs(event, log);
    fclose(log);
}

static void set_state(const char *value)
{
    FILE *state = fopen(WD_SYS "/state", "w");
    fputs(value, state);
    fclose(state);
}

int __wrap_ioctl(int fd, unsigned long operation, ...)
{
    (void)fd;
    va_list arguments;
    va_start(arguments, operation);
    int result = 0;
    switch (operation) {
    case WDIOC_GETSUPPORT: {
        struct watchdog_info *info = va_arg(arguments, struct watchdog_info *);
        memset(info, 0, sizeof(*info));
        info->options = WDIOF_KEEPALIVEPING | WDIOF_MAGICCLOSE;
        strcpy((char *)info->identity, "Orion Watchdog");
        set_state("active\n");
        append("arm\n");
        break;
    }
    case WDIOC_GETTIMEOUT:
        *va_arg(arguments, int *) = 8;
        break;
    case WDIOC_KEEPALIVE:
        append("ping\n");
        break;
    case WDIOC_SETOPTIONS:
        if (*va_arg(arguments, int *) == WDIOS_DISABLECARD) {
            set_state("inactive\n");
            append("disarm\n");
        } else {
            result = -1;
        }
        break;
    default:
        result = -1;
        break;
    }
    va_end(arguments);
    return result;
}
"""


def intent(path, state):
    path.write_text(f"1 (init) {state} 0 0\n")


with TemporaryDirectory(prefix="revival-watchdog-abi-") as directory:
    root = Path(directory)
    sysfs, runtime = root / "class", root / "run"
    sysfs.mkdir()
    runtime.mkdir(mode=0o700)
    init = root / "init-stat"
    intent(init, "S")
    sys_values = {
        "identity": "Orion Watchdog", "nowayout": "0", "state": "inactive",
        "pretimeout": "0", "timeout": "8", "dev": "1:3",
    }
    for name, value in sys_values.items():
        (sysfs / name).write_text(value + "\n")
    mock = root / "mock.c"
    mock.write_text(MOCK)
    executable = root / "orion-watchdog-bench"
    subprocess.run(
        ["cc", "-std=c11", "-O2", "-Wextra", "-Werror", "-Wall",
         f'-DWD_SYS="{sysfs}"', '-DWD_DEVICE="/dev/null"', f'-DWD_RUN="{runtime}"',
         f'-DWD_INIT="{init}"', f"-DWD_BENCH_UID={os.geteuid()}",
         Path(__file__).with_name("orion-watchdog-bench.c"), mock,
         "-Wl,--wrap=ioctl", "-o", executable],
        check=True, timeout=10,
    )
    args = [executable, "--bench-orion-pic-inactive"]
    events = runtime / "events"
    assert subprocess.run([executable], capture_output=True, timeout=3).returncode == 2
    (sysfs / "nowayout").write_text("1\n")
    assert subprocess.run(args, capture_output=True, timeout=3).returncode == 1
    assert not events.exists()
    (sysfs / "nowayout").write_text("0\n")

    with subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as daemon:
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if events.exists() and "ping\n" in events.read_text():
                    break
                assert daemon.poll() is None
                time.sleep(0.05)
            else:
                raise AssertionError("Bench never fed fixture")
            second = subprocess.run(args, capture_output=True, timeout=3)
            assert second.returncode == 1 and b"already owned" in second.stderr
            intent(init, "D")
            before = events.read_text()
            time.sleep(2.5)
            assert events.read_text() == before
            (runtime / "maintenance").touch(mode=0o600)
            assert daemon.wait(timeout=5) == 0, daemon.stderr.read()
            assert events.read_text() == before + "disarm\n"
            assert (sysfs / "state").read_text() == "inactive\n"
        finally:
            if daemon.poll() is None:
                daemon.terminate()

    intent(init, "S")
    assert subprocess.run(args, capture_output=True, timeout=3).returncode == 1
    (runtime / "maintenance").unlink()
    with subprocess.Popen(args, stderr=subprocess.PIPE) as daemon:
        try:
            assert b"kernel timeout 8 s" in daemon.stderr.readline()
            daemon.send_signal(signal.SIGTERM)
            assert daemon.wait(timeout=5) == 0, daemon.stderr.read()
            assert events.read_text().endswith("disarm\n")
        finally:
            if daemon.poll() is None:
                daemon.terminate()
    before_shutdown = events.read_text()
    (runtime / "shutdown").touch(mode=0o600)
    assert subprocess.run(args, capture_output=True, timeout=3).returncode == 1
    assert events.read_text() == before_shutdown

print("PASS Orion ABI fixture preflight, single owner, feed hold and verified disarm")
