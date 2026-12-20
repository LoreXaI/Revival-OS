#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit-test the selector with local files. Never start, stop or probe a service."""
import fcntl
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile


def check(root, sandbox):
    source = (root / "usr/sbin/revival-smb-read-only").read_text()
    for path in (root, sandbox):
        if not re.fullmatch(r"[a-zA-Z0-9._/-]+", str(path)):
            raise ValueError("use a simple absolute path for this shell fixture")
    state, runtime = sandbox / "state", sandbox / "runtime"
    state.mkdir()
    runtime.mkdir()
    (sandbox / "state-uuid").touch()
    for module in ("marvell_cesa", "algif_skcipher"):
        (sandbox / "module" / module).mkdir(parents=True)
    (sandbox / "crypto").write_text("driver : mv-ecb-aes\ndriver : mv-cbc-aes\n")
    for old, new in (
        ("/run/revival-smb", runtime), ("/etc/revival/state-uuid", sandbox / "state-uuid"),
        ("/usr/sbin/revival-state require", "true"), ("/var/lib/revival-state/samba", state),
        ("/usr/lib/revival/service-recovery.sh", sandbox / "absent"),
        ("/sys/module/", str(sandbox) + "/module/"), ("/proc/crypto", sandbox / "crypto"),
        ("/proc/$1/maps", sandbox / "maps"), ("$(uname -r)", "6.12.119-lcd-lab-revival-direct-services"),
        ("$(id -u)", "0"), ("$3 == 0 && $4 == 0", f"$3 == {os.getuid()} && $4 == {os.getgid()}"),
        ("cd / && sha256sum", f"cd '{root}' && sha256sum"),
        ("pidof smbd", f"test -f '{sandbox}/worker'"),
        ("timeout -s TERM -k 2 8 modprobe", "false"),
    ):
        if old not in source:
            raise ValueError(f"unrecognized service source: {old}")
        source = source.replace(old, str(new))
    for prefix in ("stock_daemon", "cesa_daemon", "cesa_library", "cesa_manifest",
                   "s1_daemon", "s1_library", "s1_manifest"):
        source = source.replace(f"{prefix}=/usr/", f"{prefix}={root}/usr/")
    # Corrupt only a temporary copy when testing a failed manifest guard.
    actual = root / "usr/share/revival/samba-s1/SHA256SUMS"
    manifest = sandbox / "SHA256SUMS"
    manifest.write_bytes(actual.read_bytes())
    source = source.replace(f"s1_manifest={actual}", f"s1_manifest={manifest}")
    select, commands = (sandbox / name for name in ("select", "commands"))
    # Expose just the two existing policy commands. No calls to service lifecycle code.
    preamble, _ = source.split('\ncase "$operation" in\n', 1)
    commands.write_text(preamble + '\ncase "$operation" in\n    s1-enable|s1-disable)' +
                        source.split('\n    s1-enable|s1-disable)', 1)[1].split('\n    cesa-enable|cesa-disable)', 1)[0] +
                        '\n    *) exit 99 ;;\nesac\n')
    select.write_text(preamble + """
select_state
select_backend
printf '%s\\n' "$daemon"
private_mapping_ready 1
""")
    s0 = root / "usr/libexec/revival/samba-cesa/smbd"
    s1 = root / "usr/libexec/revival/samba-s1/smbd"
    stock = root / "usr/sbin/smbd"
    gnutls = f"{root}/usr/lib/revival/samba-cesa/libgnutls.so.30\n"
    bridge = f"{root}/usr/lib/revival/samba-s1/tx.so\n"

    def run(op, expected=None, ok=True, maps=gnutls):
        (sandbox / "maps").write_text(maps)
        cmd = ["sh", select if expected else commands, op]
        result = subprocess.run(cmd, text=True, capture_output=True, timeout=5)
        if ((result.returncode == 0) != ok or
                (expected and result.stdout.strip() != str(expected))):
            raise ValueError((op, expected, ok, result.returncode, result.stdout, result.stderr))

    def marker(name):
        name.touch(mode=0o600)
        return name

    run("s1-enable", ok=False)
    run("status", stock)
    policy = marker(state / "cesa-enabled")
    override = runtime / "s1-disabled"
    run("status", s1, maps=gnutls + bridge)
    run("s1-disable")
    if override.stat().st_mode & 0o777 != 0o600 or override.read_bytes():
        raise ValueError("S0 override must be empty and private")
    run("status", s0)
    with (runtime / "lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run("s1-enable", ok=False)
    marker(runtime / "managed.pid")
    run("s1-enable", ok=False)
    (runtime / "managed.pid").unlink()
    marker(sandbox / "worker")
    run("s1-enable", ok=False)
    (sandbox / "worker").unlink()
    run("s1-enable")
    run("status", s1, maps=gnutls + bridge)
    run("status", s1, ok=False)
    run("status", s1, ok=False, maps=gnutls + bridge + "/usr/lib/libgnutls.so.30\n")
    run("status", s1, ok=False, maps=bridge)
    run("s1-disable")
    override.chmod(0o644)
    run("s1-disable", ok=False)
    run("status", s0)
    override.unlink()
    override.symlink_to(sandbox / "missing")
    run("status", s0)
    run("s1-disable", ok=False)
    run("s1-enable")
    (sandbox / "crypto").write_text("driver : mv-ecb-aes\n")
    run("status", stock)
    (sandbox / "crypto").write_text("driver : mv-ecb-aes\ndriver : mv-cbc-aes\n")
    policy.chmod(0o644)
    run("status", stock)
    policy.chmod(0o600)
    original = manifest.read_bytes()
    try:
        manifest.unlink()
        run("status", s0)
        manifest.write_bytes(b"invalid\n")
        run("status", s0)
        run("s1-enable", ok=False)
    finally:
        manifest.write_bytes(original)
    run("status", s1, maps=gnutls + bridge)
    marker(sandbox / "worker")
    run("s1-disable", ok=False)
    (sandbox / "worker").unlink()
    run("s1-disable")
    run("status", s0)
    run("status", s0, ok=False, maps=gnutls + bridge)
    override.unlink()  # /run is recreated on reboot
    run("status", s1, maps=gnutls + bridge)
    # Keep the real startup and retry logic. Replace the external launcher
    # and readiness probes so this fixture never touches a host service.
    startup = sandbox / "startup"
    events = sandbox / "events"
    mock = preamble.replace("exec start-stop-daemon", "mock_launch")
    if mock == preamble:
        raise ValueError("unrecognized service launcher")
    startup.write_text(mock + r"""
address=192.0.2.1
events=$runtime/../events
prepare_runtime() { echo render >> "$events"; }
sleep() { :; }
mock_launch() {
    echo "launch ${daemon##*/samba-}" >> "$events"
    [ "$scenario" != exec_error ]
}
owned_pid() { echo 123; }
listening() {
    [ -s "$events" ] || return 1
    [ "$(tail -1 "$events")" != stop ] || [ "$scenario" = port_busy ]
}
private_mapping_ready() {
    [ "$scenario" != both_failed ] || return 1
    [ "$daemon" != "$s1_daemon" ] || [ "$scenario" = normal ]
}
stop_owned() {
    echo stop >> "$events"
    [ "$scenario" != stop_failed ]
}
scenario=$SCENARIO
select_state
start_owned
""")
    def launch(scenario, expected, ok):
        events.write_text("")
        result = subprocess.run(["sh", startup, "start"], text=True, capture_output=True,
                                env=dict(os.environ, SCENARIO=scenario), timeout=5)
        actual = events.read_text().splitlines()
        if (result.returncode == 0) != ok or actual != expected:
            raise ValueError((scenario, expected, actual, result.returncode, result.stderr))

    first = ["render", "launch s1/smbd"]
    retry = first + ["stop", "launch cesa/smbd"]
    launch("normal", first, True)
    launch("s1_timeout", retry, True)
    launch("both_failed", retry + ["stop"], False)
    launch("port_busy", first + ["stop"], False)
    launch("stop_failed", first + ["stop", "stop"], False)
    launch("exec_error", first + ["stop"], False)
    run("s1-disable")
    launch("both_failed", ["render", "launch cesa/smbd", "stop"], False)
    run("s1-enable")
    if list(state.iterdir()) != [policy] or policy.read_bytes():
        raise ValueError("unexpected state change")
    print("PASS host selector model with synthetic state, process markers and /proc inputs")
    print("S1 -> S0 -> S1, bounded startup retry, lock, stopped-only, volatile marker, policy, manifest, mapping and driver guards")
    print("No daemon, guest kernel, hardware or wire traffic in this test")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        check(Path(sys.argv[1]).resolve(strict=True), Path(work))
