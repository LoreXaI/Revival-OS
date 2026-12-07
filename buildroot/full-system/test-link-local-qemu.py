#!/usr/bin/env python3
"""Verify real IPv4 link-local acquisition and the HTTPS listener on an isolated ARM guest."""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import runpy
import socket
import struct
import subprocess
from tempfile import TemporaryDirectory
import time

import pexpect


HERE = Path(__file__).resolve().parent
services = runpy.run_path(str(HERE.parent / "phase5/test-services-qemu.py"))
shell = services["shell"]
free_port = services["port_on_loopback"]


def read_frame(peer):
    def read(size):
        parts = bytearray()
        while len(parts) < size:
            payload = peer.recv(size - len(parts))
            if not payload:
                raise RuntimeError("QEMU Ethernet peer closed")
            parts.extend(payload)
        return bytes(parts)

    length, = struct.unpack("!I", read(4))
    assert 14 <= length <= 65536, length
    return read(length)


def dispute_first_probe(peer):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        peer.settimeout(max(0.1, deadline - time.monotonic()))
        frame = read_frame(peer)
        if (len(frame) < 42 or frame[12:14] != b"\x08\x06" or frame[20:22] != b"\x00\x01"
                or frame[28:32] != b"\0" * 4 or frame[38:40] != bytes((169, 254))):
            continue
        contender = bytes.fromhex("525400aa5502")
        address = frame[38:42]
        packet = (b"\xff" * 6 + contender + frame[12:20] + b"\x00\x02" +
                  contender + address + frame[6:12] + b"\0" * 4)
        peer.sendall(struct.pack("!I", len(packet)) + packet)
        return socket.inet_ntoa(address)
    raise RuntimeError("No link-local ARP probe seen")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("qemu", "kernel", "dtb", "dtc", "disk", "log"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    port = free_port()
    with TemporaryDirectory() as scratch, args.log.open("x") as console:
        tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
        assert tree.count("\tchosen {") == 1 and "rng-seed" not in tree
        tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
        dtb = Path(scratch) / "seeded.dtb"
        subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"],
                       input=tree, text=True, check=True)
        options = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
                   "-audio", "none", "-kernel", str(args.kernel), "-dtb", str(dtb),
                   "-netdev", f"socket,id=lab,listen=127.0.0.1:{port}", "-device", "rtl8139,netdev=lab,romfile=",
                   "-snapshot", "-drive", f"file={args.disk},if=scsi,format=raw",
                   "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh"]
        guest = pexpect.spawn(str(args.qemu), options, encoding="utf-8", codec_errors="replace", timeout=55)
        guest.logfile_read = console
        try:
            for _ in range(40):
                try:
                    peer = socket.create_connection(("127.0.0.1", port), timeout=1)
                    break
                except ConnectionRefusedError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("QEMU Ethernet peer not ready")
            with peer:
                guest.expect(r"# $")
                clock = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
                shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && "
                      "mount -t tmpfs tmpfs /run && mount -t tmpfs -o mode=1777 tmpfs /tmp && "
                      f"date -u -s '{clock}' && hostname revival && /usr/sbin/revival-state start && "
                      "/etc/init.d/S36revival-accounts start && "
                      "/etc/init.d/S55revival-observer start && /etc/init.d/S40revival-network start")
                disputed = dispute_first_probe(peer)
                endpoint = "/run/revival-observer-service/endpoint"
                result = shell(guest, f"for i in $(seq 35); do [ -e {endpoint} ] && break; sleep 1; done; "
                               f"cat {endpoint} /run/interface /run/revival-observer-service/status; "
                               "ip -4 -o address show; ls -la /var/lib/revival-state/observer; ps")
                active = re.search(r"(?m)^eth0 (169\.254\.\d+\.\d+) 169\.254\.0\.0/16 8443 ", result)
                assert active and active[1] != disputed, (disputed, result)
                bound = socket.inet_aton(active[1])[::-1].hex().upper() + ":20FB"
                shell(guest, f"ip -4 -o address show dev eth0 | grep -F '{active[1]}/16' && "
                      f"! ip -4 -o address show dev eth0 | grep -F '{disputed}/16' && "
                      "! ip -4 route show | grep -q '^default ' && ps | grep '[z]cip -f eth0' && "
                      "test -f /var/lib/revival-state/observer/device-ca.crt && "
                      f"awk -v socket={bound} -v uid=\"$(id -u revival-web)\" "
                      "'$2==socket && $4==\"0A\" && $8==uid {ok=1} END {exit !ok}' /proc/net/tcp")
                print(f"PASS actual zcip collision {disputed} rejected, HTTPS bound to {active[1]}:8443")
        finally:
            guest.close(force=True)


if __name__ == "__main__":
    main()
