"""Smoke-test the ARM rTorrent package with an isolated session on loopback."""

import argparse
import errno
import fcntl
import os
from pathlib import Path
import pty
import signal
import socket
import struct
import subprocess
import tempfile
import termios
import time

parser = argparse.ArgumentParser()
parser.add_argument("target", type=Path)
parser.add_argument("qemu", type=Path)
parser.add_argument("work", type=Path)
args = parser.parse_args()
target = args.target.resolve(strict=True)
rtorrent = target / "usr/bin/rtorrent"
run = [str(args.qemu.resolve(strict=True)), "-cpu", "arm926", "-L", str(target), str(rtorrent)]
help_out = subprocess.check_output(run + ["-h"], timeout=15, stderr=subprocess.STDOUT)
assert b"0.9.8" in help_out, help_out
print(help_out.splitlines()[0].decode())

with tempfile.TemporaryDirectory(dir=args.work) as scratch:
    session = Path(scratch) / "session"
    downloads = Path(scratch) / "downloads"
    session.mkdir()
    downloads.mkdir()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))
    os.set_blocking(master, False)
    cmd = run + ["-n", "-b", "127.0.0.1", "-d", str(downloads), "-s", str(session),
                 "-O", f"network.port_range.set={port}-{port}", "-O", "network.port_random.set=no",
                 "-O", "throttle.global_up.max_rate.set_kb=32", "-O", "throttle.global_down.max_rate.set_kb=64",
                 "-O", "throttle.max_uploads.global.set=8", "-O", "throttle.max_downloads.global.set=12",
                 "-o", "dht.mode.set=disable,protocol.pex.set=no"]
    proc = subprocess.Popen(cmd, stdin=slave, stdout=slave, stderr=slave,
                            env=dict(os.environ, TERM="xterm", TERMINFO=str(target / "usr/share/terminfo")))
    os.close(slave)
    log = bytearray()
    connected = False
    try:
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline and proc.poll() is None:
            try:
                log.extend(os.read(master, 65536))
            except OSError as error:
                if error.errno not in (errno.EAGAIN, errno.EIO):
                    raise
            if b"0.13.8" in log and (session / "rtorrent.lock").is_file():
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                        connected = True
                        break
                except OSError:
                    pass
            time.sleep(0.05)
        assert connected, repr(log[-500:])
        print("PASS ARM926 startup with bandwidth, port and peer-slot settings, session lock and loopback listener")
        proc.send_signal(signal.SIGINT)
        assert proc.wait(timeout=12) == 0
        assert not (session / "rtorrent.lock").exists()
        print("PASS clean SIGINT shutdown and session lock release")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        os.close(master)
