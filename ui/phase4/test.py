#!/usr/bin/env python3
"""Reproduce the native and ARMv5 user-space checks on the PC."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import select
import socket
import stat
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def packet(path, payload):
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
        client.settimeout(3)
        client.connect(str(path))
        try:
            client.sendall(payload)
        except BrokenPipeError:
            # A denied peer can receive its error before writing a packet.
            pass
        return json.loads(client.recv(256))["result"]


@contextmanager
def started(argv):
    child = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        readable, _, _ = select.select([child.stdout], [], [], 5)
        if not readable:
            raise RuntimeError("Child start timed out.")
        ready = child.stdout.readline().strip()
        if not ready:
            raise RuntimeError(child.stderr.read())
        yield ready
    finally:
        child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def expect_failure(argv):
    result = subprocess.run(argv, capture_output=True, text=True, timeout=3)
    assert result.returncode != 0, result.stdout


def test_broker(command):
    with tempfile.TemporaryDirectory(prefix="revival-broker-test.") as raw:
        state = Path(raw)
        fixture = state / "backup.fixture"
        audit = state / "audit.jsonl"
        endpoint = state / "revival.sock"
        uid = os.getuid()
        argv = [*command, raw, str(uid)]
        fixture.write_text("REVIVAL-BACKUP-FIXTURE\n")
        fixture.chmod(0o600)
        original = fixture.read_bytes()
        state.chmod(0o755)
        expect_failure(argv)
        state.chmod(0o700)

        endpoint.write_text("pre-existing")
        expect_failure(argv)
        assert endpoint.read_text() == "pre-existing"
        endpoint.unlink()

        audit.symlink_to(fixture)
        expect_failure(argv)
        assert fixture.read_bytes() == original and not endpoint.exists()
        audit.unlink()

        with started(argv) as ready:
            assert ready == "ready"
            metadata = endpoint.stat()
            assert stat.S_ISSOCK(metadata.st_mode) and stat.S_IMODE(metadata.st_mode) == 0o600
            assert metadata.st_uid == uid
            assert packet(endpoint, b"\1\1") == "ok"
            assert packet(endpoint, b"\1\2") == "ok"
            assert packet(endpoint, b"\2\1") == "malformed"
            assert packet(endpoint, b"\1\1trailing-bytes") == "malformed"
            assert packet(endpoint, b"\1\377") == "unsupported"
            assert fixture.read_bytes() == original
            fixture.unlink()
            fixture.symlink_to(audit)
            assert packet(endpoint, b"\1\2") == "fixture-mismatch"
        assert not endpoint.exists()
        with started([*command, raw, str(uid + 1)]):
            try:
                assert packet(endpoint, b"\1\1") == "denied"
            except ConnectionResetError:
                # An unauthorized peer may be closed with its packet unread.
                pass

        entries = [json.loads(line) for line in audit.read_text().splitlines()]
        assert len(entries) == 7
        assert [entry["result"] for entry in entries] == [
            "ok", "ok", "malformed", "malformed", "unsupported", "fixture-mismatch", "denied",
        ]
        assert all(entry["uid"] == uid and entry["pid"] == os.getpid() for entry in entries)
        assert stat.S_IMODE(audit.stat().st_mode) == 0o600


def test_adapter(command, expected_machine=None):
    result = subprocess.run(command, capture_output=True, check=True, timeout=5)
    telemetry = json.loads(result.stdout)
    assert telemetry["schema"] == 1 and telemetry["mode"] == "read-only"
    assert telemetry["uptime_seconds"] > 0 and len(telemetry["load"]) == 3
    assert 0 <= telemetry["cpu"]["busy_ticks"] <= telemetry["cpu"]["total_ticks"]
    expected_memory = next(line for line in Path("/proc/meminfo").read_text().splitlines()
                           if line.startswith("MemTotal:"))
    assert telemetry["memory"]["total_bytes"] == int(expected_memory.split()[1]) * 1024
    assert telemetry["memory"]["free_bytes"] > 0
    assert any(entry["name"] == "lo" for entry in telemetry["network"])
    for key in ("disks", "raid", "network", "sensors"):
        assert telemetry[key] is None or len(telemetry[key]) <= 64
    expected_mounts = {}
    for line in Path("/proc/self/mounts").read_text().splitlines():
        source, target, filesystem, options, *_ = line.split()
        if target in ("/", "/srv/revival/data"):
            expected_mounts[target] = source, filesystem, set(options.split(","))
    assert {row["name"] for row in telemetry["mounts"]} == expected_mounts.keys()
    for row in telemetry["mounts"]:
        source, filesystem, options = expected_mounts[row["name"]]
        assert row["source"] == source and row["type"] == filesystem
        assert row["readonly"] == ("ro" in options)
        replay_disabled = bool(options & {"noload", "norecovery"}) if filesystem == "ext4" else None
        assert row["journal_replay_disabled"] == replay_disabled
    if expected_machine:
        assert telemetry["machine"] == expected_machine
    return telemetry["machine"]


def check_error(request, status):
    try:
        urlopen(request, timeout=5).close()
    except HTTPError as error:
        assert error.code == status, error.code
    else:
        raise AssertionError(f"Expected HTTP {status}.")


def test_viewer(path, emulator=None):
    command = ["python3", str(Path(__file__).with_name("viewer.py").resolve()), str(path), "--port", "0"]
    if emulator:
        command.extend(("--emulator", str(emulator)))
    with started(command) as url:
        with urlopen(url, timeout=5) as response:
            page = response.read()
        assert b'data-dashboard-listener="loopback"' in page and b'/dashboard-assets.js' in page
        assert b'id="overview"' in page and b'id="files"' not in page
        with urlopen(url + "/dashboard-assets.js", timeout=5) as response:
            assert response.headers.get_content_type() == "text/javascript"
        with urlopen(url + "/view-storage-maintenance.js", timeout=5) as response:
            assert response.headers.get_content_type() == "text/javascript"
        with urlopen(url + "/view-storage-maintenance.html", timeout=5) as response:
            assert b'id="maintenance-jobs"' in response.read()
        for asset, mime in (("/view-storage-recovery.js", "text/javascript"), ("/storage.css", "text/css")):
            with urlopen(url + asset, timeout=5) as response:
                assert response.headers.get_content_type() == mime
        check_error(Request(url + "/api/storage-layout"), 404)
        check_error(Request(url + "/login.js"), 404)
        check_error(Request(url + "/view-settings.js"), 404)
        with urlopen(url + "/api/telemetry", timeout=5) as response:
            payload = json.load(response)
        assert payload["mode"] == "read-only"
        assert payload["runtime"] == ("qemu-user" if emulator else "native")
        with urlopen(url + "/api/telemetry?workload=1", timeout=5) as response:
            optional = json.load(response)
        assert optional["runtime"] == payload["runtime"] and optional.get("storage_workload") is None
        check_error(Request(url + "/api/telemetry?workload=2"), 404)
        check_error(Request(url + "/api/telemetry", method="POST", data=b""), 405)
        check_error(Request(url + "/api/telemetry", headers={"Host": "example.com"}), 403)
        check_error(Request(url + "/api/broker"), 404)


def test_snapshot_viewer(adapter):
    with tempfile.TemporaryDirectory(prefix="revival-snapshot-test.") as raw:
        snapshot = Path(raw) / "latest.json"
        snapshot.write_bytes(subprocess.check_output([str(adapter)]))
        snapshot.chmod(0o600)
        with started(["python3", str(Path(__file__).with_name("viewer.py").resolve()),
                      "--snapshot", str(snapshot), "--port", "0"]) as url:
            with urlopen(url + "/api/telemetry", timeout=5) as response:
                payload = json.load(response)
                assert payload["runtime"] == "revival-ssh"
                assert any(mount["name"] == "/" for mount in payload["mounts"])
            # A prior-release publisher can still provide schema 1.
            del payload["mounts"]
            snapshot.write_text(json.dumps(payload))
            with urlopen(url + "/api/telemetry", timeout=5) as response:
                assert "mounts" not in json.load(response)
            check_error(Request(url + "/api/telemetry", method="POST", data=b""), 405)
            os.utime(snapshot, (1, 1))
            check_error(Request(url + "/api/telemetry"), 503)
            old = snapshot.with_name("old.json")
            snapshot.rename(old)
            os.utime(old, None)
            snapshot.symlink_to(old)
            check_error(Request(url + "/api/telemetry"), 503)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artefacts", type=Path)
    parser.add_argument("--emulator", type=Path)
    options = parser.parse_args()
    target = options.artefacts.resolve(strict=True)
    machine = test_adapter([str(target / "telemetry")])
    test_broker([str(target / "broker")])
    test_viewer(target / "telemetry")
    test_snapshot_viewer(target / "telemetry")
    print(f"Linux native {machine}: telemetry + IPC + audit + read-only HTTP PASS")
    if options.emulator:
        qemu = options.emulator.resolve(strict=True)
        arm = [str(qemu), "-cpu", "arm926"]
        machine = test_adapter([*arm, str(target / "telemetry-armv5")], "armv5tel")
        test_broker([*arm, str(target / "broker-armv5")])
        test_viewer(target / "telemetry-armv5", qemu)
        print(f"QEMU user-mode {machine}: telemetry + IPC + audit + read-only HTTP PASS")


if __name__ == "__main__":
    main()
