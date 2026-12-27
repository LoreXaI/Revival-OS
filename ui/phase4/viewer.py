#!/usr/bin/env python3
"""Loopback read-only HTTP bridge for a trusted telemetry executable."""

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import stat
import subprocess
import time

from dashboard_assets import markup, static_asset

HERE = Path(__file__).resolve().parent
ASSETS = {
    "/dashboard-assets.js": (HERE / "dashboard-assets.js", "text/javascript"),
    "/observer.js": (HERE / "observer.js", "text/javascript"),
    "/settings.css": (HERE / "settings.css", "text/css"),
    "/storage.css": (HERE / "storage.css", "text/css"),
    "/style.css": (HERE.parent / "static/style.css", "text/css"),
    "/view-storage-maintenance.js": (HERE / "view-storage-maintenance.js", "text/javascript"),
    "/view-storage-recovery.js": (HERE / "view-storage-recovery.js", "text/javascript"),
}
MAX_SNAPSHOT = 16384
SNAPSHOT_MAX_AGE = 120


def read_snapshot(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600 or info.st_uid != os.geteuid():
            raise ValueError("Snapshot must be an owner-only regular file.")
        age = time.time() - info.st_mtime
        contents = stream.read(MAX_SNAPSHOT + 1)
    if not 0 <= age <= SNAPSHOT_MAX_AGE or len(contents) > MAX_SNAPSHOT:
        raise ValueError("Snapshot expired or oversized.")
    return contents


class ReadOnly(BaseHTTPRequestHandler):
    def output(self, status, body, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; "
                         "script-src 'self'; style-src 'self'; connect-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.address:
            self.output(HTTPStatus.FORBIDDEN, b'{"error":"Host not allowed"}')
        elif self.path in ("/api/telemetry", "/api/telemetry?workload=1"):
            try:
                if self.server.snapshot:
                    payload = read_snapshot(self.server.snapshot)
                else:
                    result = subprocess.run(self.server.adapter, capture_output=True, check=True, timeout=3)
                    payload = result.stdout
                data = validate_payload(payload)
                data["runtime"] = self.server.runtime
                self.output(HTTPStatus.OK, json.dumps(data, allow_nan=False).encode())
            except (OSError, subprocess.SubprocessError, ValueError, AttributeError, TypeError):
                self.output(HTTPStatus.SERVICE_UNAVAILABLE, b'{"error":"Telemetry unavailable"}')
        elif self.path in ASSETS:
            path, mime = ASSETS[self.path]
            self.output(HTTPStatus.OK, static_asset(path), mime)
        elif self.path == "/":
            self.output(HTTPStatus.OK, self.server.index, "text/html")
        elif self.path == "/view-storage-maintenance.html":
            self.output(HTTPStatus.OK, self.server.maintenance, "text/html")
        else:
            self.output(HTTPStatus.NOT_FOUND, b'{"error":"Not found"}')

    def do_POST(self):
        self.output(HTTPStatus.METHOD_NOT_ALLOWED, b'{"error":"Read-only API"}')


def validate_payload(payload):
    data = json.loads(payload)
    if (not isinstance(data, dict) or data.get("mode") != "read-only" or data.get("schema") != 1
            or not isinstance(data.get("memory"), dict)
            or any(not isinstance(data.get(name), (list, type(None)))
                   for name in ("raid", "disks", "network", "sensors", "mounts"))):
        raise ValueError("Invalid adapter payload.")
    json.dumps(data, allow_nan=False)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("adapter", type=Path, nargs="?")
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--emulator", type=Path)
    options = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("run without root privileges")
    if bool(options.adapter) == bool(options.snapshot) or options.snapshot and options.emulator:
        parser.error("select one adapter or snapshot")
    command = [str(options.adapter.resolve(strict=True))] if options.adapter else None
    if command and options.emulator:
        command = [str(options.emulator.resolve(strict=True)), "-cpu", "arm926", *command]
    with HTTPServer(("127.0.0.1", options.port), ReadOnly) as server:
        server.address = f"127.0.0.1:{server.server_port}"
        shell, fragments = markup()
        server.index = shell.encode("utf-8")
        server.maintenance = fragments["view-storage-maintenance.html"].encode("utf-8")
        server.adapter = command
        server.snapshot = options.snapshot
        server.runtime = "revival-ssh" if options.snapshot else "qemu-user" if options.emulator else "native"
        print(f"http://{server.address}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
