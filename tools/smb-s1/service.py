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
    (runtime / "s1-enabled").chmod(0o644)
    run("status", s0)
    (runtime / "s1-enabled").chmod(0o600)
    (sandbox / "crypto").write_text("driver : mv-ecb-aes\n")
    run("status", stock)
    (sandbox / "crypto").write_text("driver : mv-ecb-aes\ndriver : mv-cbc-aes\n")
    policy.chmod(0o644)
    run("status", stock)
    policy.chmod(0o600)
    original = manifest.read_bytes()
    try:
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
    run("s1-enable")
    (runtime / "s1-enabled").unlink()  # empty /run after boot
    run("status", s0)
    if list(state.iterdir()) != [policy] or policy.read_bytes():
        raise ValueError("unexpected state change")
    print("PASS host selector model with synthetic state, process markers and /proc inputs")
    print("S0 -> S1 -> S0, lock, stopped-only, volatile marker, policy, manifest, mapping and driver guards")
    print("No daemon, guest kernel, hardware or wire traffic in this test")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        check(Path(sys.argv[1]).resolve(strict=True), Path(work))
