#!/usr/bin/env python3
"""Exercise the S38 policy gate without opening a storage device."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent


def write(path, contents, mode=0o600):
    path.write_text(contents)
    path.chmod(mode)


def verify(work, busybox):
    policy = work / "raid-write-autostart"
    owner = work / "rw-owner"
    state = work / "state"
    helper = work / "helper"
    calls = work / "calls"
    script = work / "start"
    commands = work / "bin"
    source = (HERE / "S38revival-raid-read-write").read_text()
    for deployed, fixture in (
        ("/var/lib/revival-state/raid-write-autostart", policy),
        ("/run/revival-raid-write.owner", owner),
        ("/usr/sbin/revival-state", state),
        ("/usr/sbin/revival-raid-read-write", helper),
    ):
        assert deployed in source
        source = source.replace(deployed, str(fixture))
    # BusyBox ash can run ls internally and skip a PATH fixture entry.
    source = source.replace("ls -ldn --", f"{commands / 'ls'} -ldn --")
    write(script, source)
    write(state, '#!/bin/sh\n[ "$1" = require ] && [ -e "$FIXTURE/state-verified" ]\n', 0o700)
    write(helper, '#!/bin/sh\nprintf "%s\\n" "$*" >> "$FIXTURE/calls"\nexit "${HELPER_STATUS:-0}"\n', 0o700)
    commands.mkdir()
    for command in ("awk", "cmp"):
        (commands / command).symlink_to(busybox)
    write(commands / "ls", '''#!/bin/sh
"$FIXTURE_BUSYBOX" ls "$@" | "$FIXTURE_BUSYBOX" awk -v uid="${POLICY_UID:-0}" -v gid="${POLICY_GID:-0}" \
    '{$3=uid; $4=gid; print}'
''', 0o700)
    env = {"PATH": str(commands), "FIXTURE": str(work), "FIXTURE_BUSYBOX": busybox}

    def run(action="start", code=0, **overrides):
        result = subprocess.run([busybox, "sh", script, action], env=env | overrides,
                                text=True, capture_output=True, timeout=5)
        assert result.returncode == code, result

    write(work / "raid-write", "readwrite unused manual identity fields\n")
    run()
    run("stop")
    assert not calls.exists()

    write(policy, "enable\n")
    run(code=1)
    (work / "state-verified").touch()
    for value, permissions in (("enable", 0o600), ("denied\n", 0o600),
                               ("enable\n\n", 0o600), ("enable\n", 0o640)):
        write(policy, value, permissions)
        run(code=1)
    write(policy, "enable\n")
    run(code=1, POLICY_UID="1000")
    run(code=1, POLICY_GID="1000")
    alias = work / "alias"
    os.link(policy, alias)
    run(code=1)
    policy.unlink()
    policy.symlink_to(alias)
    run(code=1)
    policy.unlink()
    assert not calls.exists()

    write(policy, "enable\n")
    run(code=47, HELPER_STATUS="47")
    run()
    owner.touch()
    run()
    policy.unlink()
    run("stop")
    assert calls.read_text().splitlines() == ["enable", "enable", "status", "disable"]


if __name__ == "__main__":
    busybox = shutil.which("busybox")
    if busybox is None:
        raise SystemExit("The BusyBox multicall binary is required.")
    with tempfile.TemporaryDirectory(prefix="revival-write-autostart-") as temporary:
        verify(Path(temporary), busybox)
    print("PASS S38 defaults to manual, validates verified state and delegates explicit autostart and stop")
