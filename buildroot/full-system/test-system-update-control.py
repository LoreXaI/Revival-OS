#!/usr/bin/env python3
"""Verify the update controller on disposable regular files."""

import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time


HERE = Path(__file__).resolve().parent


def executable(path, lines):
    path.write_text("#!/bin/sh\nset -eu\n" + lines)
    path.chmod(0o700)


def exercise(work):
    state, run = work / "state", work / "run"
    cap, key, helper, power = (work / name for name in ("support", "public", "helper", "power"))
    check, update = work / "check", work / "update"
    readback = work / "readback"
    receipt = "6.12.119-rc25 " + "a" * 64 + " " + "b" * 64
    readback.touch(mode=0o600)
    trial, remote = work / "trial", work / "remote"
    access, required, formats = (work / name for name in ("access", "required", "formats"))
    state.mkdir()
    required.write_text("1\n")
    formats.write_text("1 1\n")
    key.write_text("test public key\n")
    executable(check, f'[ "$1" = require ] && [ ! -e "{work}/unmounted" ]\n')
    executable(helper, '[ "$1" = prepare ]\n[ "$(cat "$2")" = verified ]\n'
                       'head -c 64 /dev/zero >"$3/release.sig"\n'
                       'printf payload >"$3/candidate.ext4.gz"\nprintf old >"$3/rollback.ext4.gz"\n'
                       f'printf "REVIVAL_IMAGES {receipt}\\n"\n'
                       f'printf payload >"$3/release.json"\nprintf "REVIVAL_SAMBA_FORMATS %s\\n" "$(cat "{formats}")"\n')
    executable(access, f'[ "$1" = --state-format-locked ] && [ "$2" = 7 ]\n'
                       f'if flock -xn "{state}" true; then exit 1; fi\ncat "{required}"\n')
    executable(power, f'[ "$1" = reboot ]\n[ -f "{state}/system-update/request" ]\n'
                      f'printf called >"{work}/power-called"\nexit 1\n')
    executable(remote, f'[ -e "{work}/admin-ready" ]\n'
                       'printf \'{"ssh":{"active":true}}\\n\'\n')
    source = (HERE / "revival-system-update").read_text()
    for existing, replacement in {
        "/var/lib/revival-state": state,
        "/run/revival-system-update": run,
        "/dev/.revival-usb-maintenance-supported": cap,
        "/dev/.revival-usb-maintenance-images": readback,
        "/dev/.revival-usb-maintenance-trial": trial,
        "/etc/revival/usb-release-signers.pem": key,
        "/etc/revival/app-signers.pem": key,
        "/usr/libexec/revival/usb-release-rescue": helper,
        "/usr/sbin/revival-orderly-power": power,
        "/usr/sbin/revival-state": check,
        "/usr/sbin/revival-access": access,
        "/usr/sbin/revivalctl": remote,
    }.items():
        source = source.replace(existing, str(replacement))
    source = source.replace('[ "$(id -u)" = 0 ]', 'true')
    source = source.replace("= 0:0:700", f"= {os.geteuid()}:{os.getegid()}:700")
    source = source.replace("= 0:0:600:1", f"= {os.geteuid()}:{os.getegid()}:600:1")
    space = work / "free"
    space.write_text("250000\n")
    source = source.replace('df -Pk "$state"', f'(echo head; echo "dev 0 0 $(cat {space})")')
    executable(update, source)

    def call(*args, expected=0, data=None):
        if data is None:
            result = subprocess.run([update, *args], input=b"", capture_output=True, timeout=5)
        else:
            source = work / "chunk"
            source.write_bytes(data)
            with source.open("rb") as stream:
                result = subprocess.run([update, *args], stdin=stream, capture_output=True, timeout=5)
        assert result.returncode == expected, (args, result)
        return json.loads(result.stdout)

    def phase(desired):
        limit = time.monotonic() + 6
        while time.monotonic() < limit:
            if call("status")["phase"] == desired:
                return
            time.sleep(0.1)
        raise AssertionError((desired, call("status")))

    marker = state / "system-update" / "request"
    assert not call("status")["capable"]
    assert call("begin", "8", expected=4)["error"] == "maintenance_boot_unavailable"
    assert not marker.parent.exists()
    cap.write_text("revival-system-update-v1\n")
    cap.chmod(0o644)
    assert not call("status")["capable"]
    cap.chmod(0o600)
    space.write_text("16384\n")
    assert call("status")["available_kib"] == 16384
    assert call("begin", "8", expected=4)["error"] == "state_space_insufficient"
    assert not (marker.parent / "ticket").exists()
    space.write_text("250000\n")
    assert call("begin", "100663297", expected=2)["error"] == "invalid_size"
    token = call("begin", "8")["token"]
    assert call("append", token, "1", expected=3, data=b"veri")["error"] == "upload_offset_conflict"
    assert call("append", "f" * 32, "0", expected=3, data=b"veri")["error"] == "upload_not_current"
    assert call("append", token, "0", data=b"veri")["bytes"] == 4
    assert call("verify", token, expected=3)["error"] == "upload_incomplete"
    assert call("arm", token, expected=3)["error"] == "update_not_verified"
    assert call("append", token, "4", data=b"fied")["bytes"] == 8
    call("verify", token)
    phase("ready")
    ready = call("status")
    assert ready["images"] == {"kernel": "6.12.119-rc25", "current": "b" * 16,
                               "candidate": "a" * 16, "rollback": "b" * 16}
    assert not ready["blocker"]
    for path in ("ready", "images", "bundle/release.json"):
        entry = marker.parent / path
        moved = marker.parent / "previous"
        entry.rename(moved)
        entry.write_bytes(b"changed")
        entry.chmod(0o600)
        invalid = call("status")
        assert invalid["blocker"] == "update_not_verified" and "images" not in invalid, invalid
        assert call("arm", token, expected=3)["error"] == "update_not_verified"
        moved.replace(entry)
    bundle = marker.parent / "bundle"
    bundle.rename(work / "old-bundle")
    shutil.copytree(work / "old-bundle", bundle)
    assert call("status")["blocker"] == "update_not_verified"
    assert call("arm", token, expected=3)["error"] == "update_not_verified"
    bundle.rename(work / "copy")
    (work / "old-bundle").rename(bundle)
    images = marker.parent / "images"
    images.rename(work / "saved")
    assert call("status")["blocker"] == "update_not_verified"
    assert call("arm", token, expected=3)["error"] == "update_not_verified"
    (work / "saved").rename(images)
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    original = images.read_text()
    images.write_text(original.replace(boot, "0" * 36))
    assert call("status")["images"]["current"] == ""
    images.write_text(original)
    assert not (marker.parent / "upload").exists()
    assert not marker.exists()
    with (run / "lock").open("r+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert call("status")["phase"] == "verifying"
        assert call("arm", token, expected=3)["error"] == "update_busy"
    required.write_text("2\n")
    assert call("status")["blocker"] == "samba_state_incompatible", call("status")
    assert call("arm", token, expected=3)["error"] == "samba_state_incompatible"
    assert not marker.exists() and not (work / "power-called").exists()
    required.write_text("legacy_paths_unavailable\n")
    assert call("status")["blocker"] == "samba_legacy_paths_unavailable"
    assert call("arm", token, expected=3)["error"] == "samba_legacy_paths_unavailable"
    assert not marker.exists()
    required.write_text("1\n")
    lock = os.open(state, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_SH)
        assert not call("status")["blocker"]
        assert call("arm", token, expected=3)["error"] == "samba_state_busy"
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert call("status")["blocker"] == "samba_state_busy"
        assert call("arm", token, expected=3)["error"] == "samba_state_busy"
    finally:
        os.close(lock)
    assert call("arm", token)["phase"] == "armed"
    assert marker.read_text() == "revival-system-update-v1\n"
    assert call("cancel", expected=3)["error"] in {"update_armed", "update_busy"}
    phase("shutdown_failed")
    assert (work / "power-called").is_file() and not marker.exists()
    assert call("cancel")["phase"] == "empty"

    for pair in ("1 2", "2 1", "2 2"):
        formats.write_text(pair + "\n")
        required.write_text("2\n")
        token = call("begin", "8")["token"]
        call("append", token, "0", data=b"verified")
        call("verify", token)
        phase("ready")
        if pair == "2 2":
            assert call("arm", token)["phase"] == "armed"
            phase("shutdown_failed")
        else:
            assert call("arm", token, expected=3)["error"] == "samba_state_incompatible"
        assert not marker.exists()
        assert call("cancel")["phase"] == "empty"
    required.write_text("1\n")

    invalid = work / "invalid.swu"
    invalid.write_bytes(b"altered")
    token = call("upload", str(invalid))["token"]
    call("verify", token)
    phase("verification_failed")
    assert call("arm", token, expected=3)["error"] == "update_not_verified"
    assert not marker.exists()
    assert call("cancel")["phase"] == "empty"

    token = call("begin", "8")["token"]
    call("append", token, "0", data=b"verified")
    call("verify", token)
    phase("ready")
    call("arm", token)
    (work / "unmounted").touch()
    limit = time.monotonic() + 6
    while time.monotonic() < limit and not (run / "result").is_file():
        time.sleep(0.1)
    assert call("status")["phase"] == "shutdown_failed_armed"
    assert marker.exists()
    (work / "unmounted").unlink()
    assert call("status")["phase"] == "shutdown_failed_armed"
    marker.unlink()
    assert call("status")["phase"] == "ready"

    boot_id = Path("/proc/sys/kernel/random/boot_id").read_bytes()
    hold = marker.parent / "held"
    staged_trial = marker.parent / "trial"
    hold.write_text("revival-system-update-v1\n")
    staged_trial.write_bytes(boot_id)
    trial.write_bytes(boot_id)
    for path in (hold, staged_trial, trial):
        path.chmod(0o600)
    assert call("status")["phase"] == "trial"
    assert call("status")["images"]["current"] == ""
    readback.write_text("install " + receipt + "\n")
    assert call("status")["images"]["current"] == "a" * 16
    assert call("confirm-boot", expected=4)["error"] == "admin_service_not_ready"
    assert hold.exists()
    (work / "admin-ready").touch()
    assert call("confirm-boot")["phase"] == "installed"
    assert not hold.exists() and not staged_trial.exists() and not trial.exists()
    assert call("status")["confirmed_by"] == "ssh"
    assert call("status")["images"]["current"] == "a" * 16
    (marker.parent / "result").write_text("rolled-back\n")
    assert call("status")["images"]["current"] == ""
    readback.write_text("rollback " + receipt + "\n")
    assert call("status")["images"]["current"] == "b" * 16
    assert not call("status")["confirmed_by"]
    readback.unlink()
    assert call("status")["images"]["current"] == ""
    images.unlink()
    legacy = call("status")
    assert legacy["phase"] == "rolled-back" and "images" not in legacy

    # Legacy verifier and RootFS1 lack image summaries. Existing latch and
    # confirmation remain usable, without assigning an image to this boot.
    call("cancel")
    helper.write_text("\n".join(line for line in helper.read_text().splitlines() if "REVIVAL_IMAGES" not in line) + "\n")
    token = call("begin", "8")["token"]
    call("append", token, "0", data=b"verified")
    call("verify", token)
    phase("ready")
    assert not call("status")["blocker"] and "images" not in call("status")
    assert call("arm", token)["phase"] == "armed"
    phase("shutdown_failed")
    hold.write_text("revival-system-update-v1\n")
    staged_trial.write_bytes(boot_id)
    trial.write_bytes(boot_id)
    for path in (hold, staged_trial, trial):
        path.chmod(0o600)
    result = call("confirm-boot")
    assert result["phase"] == "installed" and result["confirmed_by"] == "ssh" and "images" not in result


with TemporaryDirectory(prefix="revival-update-controller-") as directory:
    exercise(Path(directory))
print("PASS bounded upload, verified state-format lock, both-image rollback compatibility, shutdown and confirm")
