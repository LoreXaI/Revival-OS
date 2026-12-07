#!/usr/bin/env python3
"""Exercise the application payload with the Revival loader under QEMU ARM926."""

import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener


def loopback_ports(count):
    sockets = [socket.socket() for _ in range(count)]
    try:
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        return [sock.getsockname()[1] for sock in sockets]
    finally:
        for sock in sockets:
            sock.close()


def until(action, description):
    end = time.monotonic() + 15
    while time.monotonic() < end:
        try:
            if action():
                return
        except (URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(0.25)
    raise RuntimeError(description)


def smoke(qemu, root, payload, home):
    ec_port, api_port, peer_port, udp_port = loopback_ports(4)
    ec_secret, api_secret = secrets.token_hex(18), secrets.token_hex(18)
    ec_digest = hashlib.md5(ec_secret.encode(), usedforsecurity=False).hexdigest()
    static_root = payload / "share/amuleapi-static"
    configuration = home / "config"
    configuration.mkdir()
    (home / "temp").mkdir()
    (home / "incoming").mkdir()
    (configuration / "amule.conf").write_text(
        "[eMule]\n"
        "Autoconnect=0\nReconnect=0\nConnectToED2K=0\nConnectToKad=0\n"
        "Address=127.0.0.1\nServerlist=0\nIPFilterAutoLoad=0\nNewVersionCheck=0\n"
        f"Port={peer_port}\nUDPPort={udp_port}\n"
        f"TempDir={home / 'temp'}\nIncomingDir={home / 'incoming'}\n"
        "[ExternalConnect]\nAcceptExternalConnections=1\nECAddress=127.0.0.1\n"
        f"ECPort={ec_port}\nECPassword={ec_digest}\n"
    )
    (configuration / "amuleapi.conf").write_text(
        "[Server]\nBindAddress=127.0.0.1\n"
        f"Port={api_port}\nStaticRoot={static_root}\nBasePath=/amule\n"
        "[EC]\nHost=127.0.0.1\n"
        f"Port={ec_port}\nPasswordMD5={ec_digest}\nEncryption=1\n"
    )

    def command(name, *args):
        return [qemu, "-cpu", "arm926", "-L", str(root), "-E", f"HOME={home}",
                str(payload / "bin" / name), *args]

    for name in ("amuled", "amuleapi", "amulecmd", "ed2k"):
        trace = subprocess.check_output(
            [qemu, "-cpu", "arm926", "-L", str(root), "-E", "LD_TRACE_LOADED_OBJECTS=1",
             payload / "bin" / name],
            text=True,
        )
        assert "not found" not in trace, trace
        version = subprocess.run(command(name, "--version"), text=True, capture_output=True)
        expected = "v1.5.1" if name == "ed2k" else "3.2.0"
        assert expected in version.stdout + version.stderr, version
        print(f"PASS {name} dependency closure and version")

    subprocess.run(command("amuleapi", f"--config-dir={configuration}", "--set-admin-pass-stdin"),
                   input=api_secret + "\n", text=True, check=True, stdout=subprocess.DEVNULL)

    url = f"http://127.0.0.1:{api_port}/amule"
    client = build_opener(ProxyHandler({}))
    token = ""

    def request(path, data=None, authentication=False, *, method=None):
        headers = {"Accept": "application/json"}
        body = None
        if authentication:
            headers["Authorization"] = "Bearer " + token
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode()
        with client.open(Request(url + path, data=body, headers=headers, method=method), timeout=3) as reply:
            return reply.status, reply.read()

    def api(path, data=None, authentication=False, *, method=None):
        code, raw = request("/api/v1" + path, data, authentication, method=method)
        return code, json.loads(raw) if raw else None

    daemon_log = home / "amuled.log"
    api_log = home / "amuleapi.log"

    def ec_listening():
        with socket.create_connection(("127.0.0.1", ec_port), timeout=1):
            return True

    with daemon_log.open("wb") as daemon_output, api_log.open("wb") as api_output:
        daemon = subprocess.Popen(command("amuled", f"--config-dir={configuration}", "--log-stdout"),
                                  stdin=subprocess.DEVNULL, stdout=daemon_output, stderr=subprocess.STDOUT)
        interface = None
        try:
            until(ec_listening, "amuled did not open EC on loopback")
            interface = subprocess.Popen(command("amuleapi", f"--config-dir={configuration}", "--no-log-file"),
                                         stdin=subprocess.DEVNULL, stdout=api_output, stderr=subprocess.STDOUT)
            until(lambda: api("/health")[1]["ec_connected"], "aMule EC remained disconnected")
            code, page = request("/")
            assert code == 200 and b'id="app"' in page and b"js/boot.js" in page
            code, boot = request("/js/boot.js")
            assert code == 200 and b'"./app.js"' in boot
            print("PASS EC connection and native UI under /amule/")
            try:
                api("/downloads")
            except HTTPError as err:
                assert err.code in (401, 403), err.code
            else:
                raise AssertionError("an unauthenticated request read the transfer queue")

            _, session = api("/auth/login?include_token=true", {"password": api_secret})
            token = session["token"]
            digest = "8531d9b167fa7675adcc8167c0a9d690"
            link = f"ed2k://|file|revival-armv5.txt|20|{digest}|/"
            status, result = api("/downloads", {"links": [link]}, authentication=True)
            assert status == 202 and result["results"][0]["ok"], result
            until(lambda: any(file["hash"] == digest for file in api("/downloads?status=all", authentication=True)
                              [1]["downloads"]), "the sample did not reach the download queue")
            print("PASS unauthenticated transfer rejection and authenticated eD2k add/queue")

            temp = home / "temp"
            original_parts = set(temp.iterdir())
            assert {".part", ".part.met"} <= {
                "".join(path.suffixes[-2:]) for path in original_parts
            }, original_parts
            other = "9a27bb6c65b0080f149f52aeeafb081b"
            other_link = f"ed2k://|file|revival-armv5-preserved.txt|26|{other}|/"
            status, result = api("/downloads", {"links": [other_link]}, authentication=True)
            assert status == 202 and result["results"][0]["ok"], result

            def queued():
                return {item["hash"] for item in api("/downloads?status=all", authentication=True)[1]["downloads"]}

            until(lambda: {digest, other} <= queued(), "both test downloads must appear in the queue")
            other_parts = set(temp.iterdir()) - original_parts
            assert any(path.suffix == ".part" for path in other_parts), other_parts
            completed = home / "incoming" / "already-complete.txt"
            completed.write_bytes(b"Revival smoke test fixture\n")

            path = "/downloads/" + digest
            _, partial = api(path, authentication=True)
            target = {key: partial[key] for key in ("ecid", "name", "directory", "status")}
            assert target["directory"] and target["status"] in {"downloading", "paused", "stopped"}, target
            try:
                api(path, {"confirmed_target": {**target, "name": "outdated.txt"}},
                    authentication=True, method="DELETE")
            except HTTPError as err:
                assert err.code == 409, err.code
            else:
                raise AssertionError("an outdated confirmation cancelled the download")
            assert {digest, other} <= queued()
            assert original_parts <= set(temp.iterdir())

            status, result = api(path, {"confirmed_target": target}, authentication=True, method="DELETE")
            assert status == 204 and result is None, (status, result)
            until(lambda: queued() == {other}, "only the selected test download must leave the queue")
            assert all(not part.exists() for part in original_parts), set(temp.iterdir())
            assert other_parts <= set(temp.iterdir())
            assert completed.read_bytes() == b"Revival smoke test fixture\n"
            print("PASS stale cancellation rejected, exact partial and temporaries removed, other download and Incoming file preserved")
        except Exception:
            print(daemon_log.read_text(errors="replace")[-3500:], file=sys.stderr)
            print(api_log.read_text(errors="replace")[-3500:], file=sys.stderr)
            raise
        finally:
            for process in (interface, daemon):
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(f"Usage: {sys.argv[0]} QEMU_ARM REVIVAL_ROOT PAYLOAD")
    os.umask(0o077)
    with TemporaryDirectory(prefix="revival-amule-smoke-") as directory:
        smoke(*(Path(path).resolve(strict=True) for path in sys.argv[1:]), Path(directory))
