#!/usr/bin/env python3
"""Validate the actual maintenance adapter on a private state fixture."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


with tempfile.TemporaryDirectory(prefix="revival-maintenance-policy-") as temporary:
    root = Path(temporary)
    state = root / "state"
    state.mkdir(mode=0o700)
    verified = state / "verified"
    verified.touch()
    verifier = root / "revival-state"
    verifier.write_text(f'#!/bin/sh\ntest "$1" = require && test -f "{verified}"\n')
    verifier.chmod(0o700)
    ownership = root / "fixture-ls"
    ownership.write_text('#!/bin/sh\nls "$@" | awk \'{$3=0;$4=0;print}\'\n')
    ownership.chmod(0o700)

    def relocate(source):
        return source.replace("/var/lib/revival-state", str(state)).replace(
            "/usr/sbin/revival-state", str(verifier)).replace("ls -ldn --", f"{ownership} -ldn --")

    library = root / "storage-settings.sh"
    library.write_text(relocate((HERE / library.name).read_text()).replace(
        "/usr/lib/revival/storage-defaults.tsv", str(HERE / "defaults.tsv")))
    platform = root / "platform.sh"
    platform.write_text(relocate((HERE.parent / "config/platform.sh").read_text()))
    script = root / "maintenance"
    script.write_text((HERE / "maintenance").read_text().replace(
        "/usr/libexec/revival/config/platform.sh", str(platform)).replace(
        "/usr/lib/revival/storage-settings.sh", str(library)))

    def execute(action, data=None, expected=None, exit_code=0):
        env = dict(os.environ)
        if expected is not None:
            env["REVIVAL_CONFIG_EXPECTED_NATIVE"] = expected
        result = subprocess.run(["busybox", "sh", script, action], input=data, env=env,
                                capture_output=True, text=True, timeout=5)
        assert result.returncode == exit_code, result
        return result.stdout

    fallback = (HERE / "defaults.tsv").read_text()
    fingerprint = hashlib.sha256(fallback.encode()).hexdigest()
    assert execute("read") == f"@native\t{fingerprint}\n{fallback}"
    assert not (state / "storage-maintenance").exists()
    for wrong in (fallback.replace("smart_minutes\t30", "smart_minutes\t17"),
                  fallback.replace("raid_monitor_seconds\t30", "raid_monitor_seconds\t9"),
                  fallback.replace("raid_check_day\t15", "raid_check_day\t29"),
                  fallback.replace("cpu_busy_percent\t60", "cpu_busy_percent\t99"),
                  fallback.replace("network_busy_mib_s\t2", "network_busy_mib_s\t0"),
                  fallback.replace("smart_long_enabled\tfalse", "smart_long_enabled\t0"),
                  fallback + "smart_minutes\t10\n", fallback.replace("capacity_check_minutes", "dummy")):
        execute("validate", wrong, exit_code=2)

    new = fallback.replace("smart_minutes\t30", "smart_minutes\t120").replace(
        "smart_long_enabled\tfalse", "smart_long_enabled\ttrue")
    execute("apply", new, expected=fingerprint)
    assert (state / "storage-maintenance").read_text() == new
    execute("apply", fallback, expected=fingerprint, exit_code=1)
    assert (state / "storage-maintenance").read_text() == new
    verified.unlink()
    execute("read", exit_code=1)
    verified.touch()
    (state / "storage-maintenance").unlink()
    (state / "storage-maintenance").symlink_to(HERE / "defaults.tsv")
    execute("read", exit_code=1)

print("PASS canonical policy defaults, strict schedule/range validation, persisted update, stale and unsafe policy refusal")
