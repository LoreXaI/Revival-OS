#!/usr/bin/env python3
"""Exercise the IPv4 transaction and detached rollback in isolated local files."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
OLD = "192.168.60.10"
NEW = "192.168.60.17"
CONFIG = {"interface": "eth0", "address": NEW, "prefix": 24,
          "gateway": "192.168.60.1", "dns": "192.168.60.53"}


def write_script(path, body):
    path.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
    path.chmod(0o700)


def main(jansson):
    with tempfile.TemporaryDirectory(prefix="revival-network-") as folder:
        root = Path(folder)
        state, run = root / "state", root / "run"
        observer = state / "observer"
        observer.mkdir(parents=True, mode=0o700)
        run.mkdir(mode=0o700)
        native, control, require = (root / name for name in ("native", "control", "require"))
        cert = observer / "server.crt"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=Revival fixture", "-addext", f"subjectAltName=IP:{OLD},IP:{NEW}",
                        "-keyout", str(observer / "server.key"), "-out", str(cert)],
                       check=True, capture_output=True)
        cert.chmod(0o600)
        (run / "mode").write_text(f"eth0 {OLD} dhcp 24\n")
        (run / "state-ok").touch()
        write_script(require, f'test "$1" = require && test -f "{run / "state-ok"}"')
        write_script(native, f"""
run='{run}'
case "$1" in
    current) cat "$run/mode" ;;
    trial)
        test ! -e "$run/arp-duplicate"
        printf '%s %s %s\n' "$2" "$3" "$4" > "$run/revival-network-edit/address"
        ;;
    verify-trial)
        test -f "$run/revival-network-edit/address" && test ! -e "$run/listener-lost"
        ;;
    cancel)
        printf 'cancel\n' >>"$run/rollback"
        rm -f "$run/revival-network-edit/address"
        ;;
    *) exit 1 ;;
esac
""")
        # Run the native controller without elevating the host user. Only the
        # identity checks refer to the fixture owner; permission and path
        # checks, locking, child exec and monotonic expiration are unchanged.
        source = root / "fixture.c"
        source.write_text((HERE / "network-change.c").read_text()
                          .replace("geteuid() != 0", "geteuid() != getuid()")
                          .replace("details.st_uid != 0", "details.st_uid != getuid()")
                          .replace("details.st_gid != 0", "details.st_gid != getgid()")
                          .replace("details.st_uid == 0", "details.st_uid == getuid()")
                          .replace("details.st_gid == 0", "details.st_gid == getgid()"))
        subprocess.run([
            "cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
            f"-I{jansson / 'include'}", f'-DSTATE="{state}"', f'-DRUN="{run}"',
            f'-DNATIVE="{native}"', f'-DREQUIRE="{require}"', f'-DCONTROL="{control}"',
            "-DTRIAL_SECONDS=4", str(source), str(jansson / "lib/libjansson.a"), "-lcrypto", "-o", str(control),
        ], check=True)

        def call(action, expected=0, *, value=None, peer=OLD):
            result = subprocess.run([control, action, *([peer] if peer else [])], text=True,
                                    input=json.dumps(value) if value is not None else "",
                                    capture_output=True, timeout=6)
            assert result.returncode == expected, result
            return json.loads(result.stdout)

        saved, prepared = state / "network-static", run / "revival-network-edit/address"
        assert call("status")["current"] == {"interface": "eth0", "address": OLD, "mode": "dhcp"}
        assert call("trial", 2, value={**CONFIG, "interface": "eth1"})["error"] == "lan"
        assert call("trial", 2, value={**CONFIG, "address": "192.168.61.20", "gateway": ""})["error"] == "lan"
        assert call("trial", 2, value={**CONFIG, "address": "192.168.60.18"})["error"] == "certificate"
        assert call("trial", 2, value={**CONFIG, "gateway": OLD})["error"] == "lan"
        assert call("trial", 2, value={**CONFIG, "prefix": 31})["error"] == "ipv4"
        (run / "arp-duplicate").touch()
        assert call("trial", 4, value=CONFIG)["error"] == "probe"
        assert not prepared.exists() and not saved.exists()
        (run / "arp-duplicate").unlink()
        first = call("trial", value=CONFIG)["trial"]
        assert first["url"] == f"https://{NEW}:8443/" and prepared.exists() and not saved.exists()
        assert call("confirm", 3, value={"token": first["token"]})["error"] == "destination"
        assert call("confirm", 3, value={"token": "f" * 32}, peer=NEW)["error"] == "expired"
        (run / "listener-lost").touch()
        assert call("confirm", 3, value={"token": first["token"]}, peer=NEW)["error"] == "drift"
        (run / "listener-lost").unlink()
        assert call("reset", 3, peer=None)["error"] == "pending"
        canceled = call("cancel", value={"token": first["token"]})
        assert canceled["trial"] is None and not prepared.exists() and not saved.exists()
        second = call("trial", value=CONFIG)["trial"]
        assert second["token"] != first["token"]
        # Poll the native fixture instead of calling status, which can also
        # reclaim a stale trial. This requires the detached timeout to run.
        deadline = time.monotonic() + 7
        while prepared.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert not prepared.exists() and not saved.exists()
        assert call("confirm", 3, value={"token": second["token"]}, peer=NEW)["error"] == "expired"
        third = call("trial", value=CONFIG)["trial"]
        (run / "mode").write_text("eth0 192.168.60.11 dhcp 24\n")
        assert call("confirm", 3, value={"token": third["token"]}, peer=NEW)["error"] == "drift"
        (run / "mode").write_text(f"eth0 {OLD} dhcp 24\n")
        confirmed = call("confirm", value={"token": third["token"]}, peer=NEW)
        assert confirmed["trial"] is None and confirmed["saved"] == CONFIG and confirmed["restart_required"]
        assert confirmed["current"]["address"] == OLD and prepared.exists()
        assert saved.read_text().split() == ["eth0", NEW, "24", CONFIG["gateway"], CONFIG["dns"], third["token"]]
        (run / "mode").write_text(f"eth0 {NEW} static 24\n")
        assert not call("status")["restart_required"]
        (run / "revival-network-static-failed").touch()
        assert call("status")["dhcp_fallback"]
        reset = call("reset", peer=None)
        assert reset["saved"] is None and reset["restart_required"]
        print("PASS IPv4 trial isolation, certificate SAN, lockout protection, cancel, detached expiry, confirm and DHCP reset")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jansson", type=lambda path: Path(path).resolve())
    main(parser.parse_args().jansson)
