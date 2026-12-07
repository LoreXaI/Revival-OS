#!/usr/bin/env python3
"""Check boot-time data service selection without starting real services."""

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def executable(path, body):
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o700)


with TemporaryDirectory(prefix="revival-data-boot-") as directory:
    root = Path(directory)
    state = root / "state"
    (state / "samba").mkdir(parents=True)
    calls = root / "calls"
    executable(root / "revival-state", 'test "$1" = require && test -e "${0%/*}/verified"')
    executable(root / "revival-raid-read-write", 'test "$1" = status && test -e "${0%/*}/writable"')
    executable(root / "policy-ls", 'ls "$@" | awk \'{$3=0; $4=0; print}\'')
    for filename in ("S52revival-smb", "S53revival-nfs"):
        for mode in ("read-only", "read-write"):
            service = f"revival-{filename.split('-')[-1]}-{mode}"
            executable(root / service, f'printf "%s\\n" "{service} $1" >> "{calls}"')
        source = Path(__file__).with_name(filename).read_text()
        source = source.replace("/var/lib/revival-state", str(state))
        source = source.replace("/run/interface", str(root / "interface"))
        source = source.replace("/usr/sbin/", str(root) + "/")
        source = source.replace("ls -ldn --", str(root / "policy-ls") + " -ldn --")
        (root / filename).write_text(source)

    def start(service, code=0, expect=None):
        calls.unlink(missing_ok=True)
        result = subprocess.run(["/bin/sh", root / service, "start"], capture_output=True, timeout=2)
        assert result.returncode == code, result
        assert (calls.read_text().strip() if calls.exists() else None) == expect

    smb, nfs = "S52revival-smb", "S53revival-nfs"
    (state / "nfs-client").touch()
    start(smb)
    start(nfs)
    (state / "samba/write-enabled").touch()
    start(smb, code=1)
    (root / "verified").touch()
    (root / "interface").write_text("eth0 192.0.2.10 dhcp\n")
    start(smb)
    (state / "samba/enabled").touch()
    start(smb, expect="revival-smb-read-only start")
    policy = state / "nfs-autostart"
    policy.write_text("enable\n")
    start(nfs, code=1)
    policy.chmod(0o600)
    start(nfs, expect="revival-nfs-read-only start")
    (state / "nfs-write-client").touch()
    (root / "writable").touch()
    start(smb, expect="revival-smb-read-write start")
    start(nfs, expect="revival-nfs-read-write start")
    policy.write_text("no\n")
    start(nfs, code=1)

print("PASS boot data services keep defaults and select only authorized modes")
