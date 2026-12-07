#!/usr/bin/env python3
"""Exercise real ARM mDNS and WSD daemons on the disposable guest LAN."""

import argparse
from hashlib import file_digest
import os
from pathlib import Path
import runpy
import socket
import struct
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4
from xml.etree import ElementTree

import pexpect


HERE = Path(__file__).resolve().parent
FIXTURE = runpy.run_path(str(HERE.parents[1] / "phase5/test-services-qemu.py"))
shell, free_port = FIXTURE["shell"], FIXTURE["port_on_loopback"]
CLIENT_MAC = bytes.fromhex("525400aa5502")


def digest(path):
    with path.open("rb") as image:
        return file_digest(image, "sha256").hexdigest()


def connect_peer(port):
    for _ in range(40):
        try:
            return socket.create_connection(("127.0.0.1", port), timeout=1)
        except ConnectionRefusedError:
            time.sleep(0.1)
    raise AssertionError("QEMU socket NIC is unavailable")


def query(peer, group, port, request):
    # QEMU's loopback TCP socket carries raw Ethernet frames. Use a real
    # multicast UDP request in that virtual LAN, without a host LAN route.
    destination = socket.inet_aton(group)
    ethernet = b"\x01\x00\x5e" + bytes((destination[1] & 127,)) + destination[2:] + CLIENT_MAC + b"\x08\x00"
    source_port = 53540 + port % 100
    udp = struct.pack("!4H", source_port, port, 8 + len(request), 0) + request
    header = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(udp), 1, 0, 255, 17, 0,
                         socket.inet_aton("10.0.2.2"), destination)
    total = sum(struct.unpack("!10H", header))
    while total > 0xffff:
        total = (total & 0xffff) + (total >> 16)
    packet = ethernet + header[:10] + struct.pack("!H", ~total & 0xffff) + header[12:] + udp
    peer.sendall(struct.pack("!I", len(packet)) + packet)

    def read(size):
        result = bytearray()
        while len(result) < size:
            chunk = peer.recv(size - len(result))
            assert chunk
            result.extend(chunk)
        return result

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        peer.settimeout(max(0.1, deadline - time.monotonic()))
        length, = struct.unpack("!I", read(4))
        assert 14 <= length <= 65536
        response = read(length)
        if length > 42 and response[:6] == CLIENT_MAC and response[12:14] == b"\x08\x00" and response[23] == 17:
            offset = 14 + (response[14] & 15) * 4
            sender, receiver, size = struct.unpack_from("!3H", response, offset)
            if sender == port and receiver == source_port:
                assert size >= 8
                return bytes(response[offset + 8:offset + size])
    raise AssertionError(f"No discovery response on UDP service {port}")


def dns_results(peer, name, kind):
    labels = b"".join(bytes([len(label)]) + label.encode("ascii") for label in name.split(".")) + b"\0"
    request = struct.pack("!6H", 0xA125, 0, 1, 0, 0, 0) + labels + struct.pack("!2H", kind, 1)
    response = query(peer, "224.0.0.251", 5353, request)
    identity, flags, questions, answers, authority, additional = struct.unpack_from("!6H", response)
    assert identity == 0xA125 and flags & 0x8000 and not flags & 0x000F and answers

    def skip_name(offset):
        while response[offset]:
            size = response[offset]
            if size & 0xC0 == 0xC0:
                return offset + 2
            assert size <= 63
            offset += size + 1
        return offset + 1

    position = 12
    for _ in range(questions):
        position = skip_name(position) + 4
    result = []
    for _ in range(answers + authority + additional):
        position = skip_name(position)
        record, _, _, size = struct.unpack_from("!HHIH", response, position)
        position += 10
        assert position + size <= len(response)
        result.append((record, response[position:position + size]))
        position += size
    return result


def wsd_probe(peer):
    identity = f"urn:uuid:{uuid4()}"
    soap = "http://www.w3.org/2003/05/soap-envelope"
    addressing = "http://schemas.xmlsoap.org/ws/2004/08/addressing"
    discovery = "http://schemas.xmlsoap.org/ws/2005/04/discovery"
    body = (f'<soap:Envelope xmlns:soap="{soap}" xmlns:wsa="{addressing}" xmlns:wsd="{discovery}">'
            f"<soap:Header><wsa:Action>{discovery}/Probe</wsa:Action><wsa:MessageID>{identity}</wsa:MessageID>"
            "<wsa:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</wsa:To></soap:Header>"
            "<soap:Body><wsd:Probe/></soap:Body></soap:Envelope>")
    response = ElementTree.fromstring(query(peer, "239.255.255.250", 3702, body.encode("ascii")))
    assert response.findtext(f".//{{{addressing}}}RelatesTo") == identity
    assert response.findtext(f".//{{{discovery}}}XAddrs", "").startswith("http://10.0.2.15:3702/")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "kernel", "dtb", "dtc", "root", "log"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    initial = digest(args.root)
    port = free_port()
    net = f"socket,id=lab,listen=127.0.0.1:{port}"
    command = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
        "-audio", "none", "-netdev", net, "-device", "rtl8139,netdev=lab,romfile=",
        "-kernel", str(args.kernel),
        "-dtb", str(args.dtb), "-snapshot", "-drive", f"file={args.root},if=scsi,format=raw",
        "-append", "console=ttyAMA0,115200 root=/dev/sda rootwait ro rootflags=noload init=/bin/sh panic=-1",
    ]
    with args.log.open("x") as console, TemporaryDirectory(prefix="revival-discovery-dtb-") as scratch:
        tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
        if tree.count("\tchosen {") != 1 or "rng-seed" in tree:
            raise ValueError("Unexpected discovery fixture DTB")
        tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
        dtb = Path(scratch) / "seeded.dtb"
        subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"],
                       input=tree, text=True, check=True)
        command[command.index("-dtb") + 1] = str(dtb)
        guest = pexpect.spawn(str(args.qemu), command, encoding="utf-8", codec_errors="replace", timeout=55)
        guest.logfile_read = console
        peer = None
        try:
            peer = connect_peer(port)
            guest.expect(r"# $")
            shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && "
                  "mount -t tmpfs tmpfs /run && mount -t tmpfs tmpfs /tmp && "
                  "hostname revival && ip link set eth0 up && ip addr add 10.0.2.15/24 dev eth0 && "
                  "arp -i eth0 -s 10.0.2.2 52:54:00:aa:55:02 && "
                  "printf 'eth0 10.0.2.15 dhcp\n' >/run/interface && /etc/init.d/S57revival-discovery start")
            shell(guest, "sleep 2; cat /run/revival-discovery/avahi.log /proc/net/udp; "
                  "pidof avahi-daemon && ! pidof wsdd2 && "
                  "grep -q ':14E9 ' /proc/net/udp && test ! -e /run/revival-discovery/services/smb.service")
            records = dns_results(peer, "revival.local", 255)
            assert (1, socket.inet_aton("10.0.2.15")) in records and not any(kind == 28 for kind, _ in records)
            # This fixture exercises metadata publication from the readiness
            # receipt and exact UID-owned TCP socket. TLS is tested separately.
            shell(guest, "id revival-web >/dev/null 2>&1 || { cp /etc/passwd /run/discovery-passwd; "
                  "printf 'revival-web:x:1002:1001:Fixture:/:/bin/false\n' >>/run/discovery-passwd && "
                  "mount --bind /run/discovery-passwd /etc/passwd; }")
            shell(guest, "mkdir /run/revival-observer-service && "
                  "printf 'eth0 10.0.2.15 10.0.2.0/24 8675 revival-0123456789ab.local\n' "
                  ">/run/revival-observer-service/endpoint && chmod 0644 /run/revival-observer-service/endpoint && "
                  "/usr/sbin/revival-discovery refresh && test ! -e /run/revival-discovery/services/https.service && "
                  "printf 'server.document-root = \"/tmp\"\nserver.bind = \"10.0.2.15\"\nserver.port = 8675\n' "
                  ">/tmp/discovery-lighttpd.conf && chmod 0644 /tmp/discovery-lighttpd.conf && "
                  "start-stop-daemon -S -b -m -p /run/discovery-lighttpd.pid "
                  "-O /tmp/discovery-lighttpd.log -c \"$(id -u revival-web):$(id -g revival-web)\" "
                  "-x /usr/sbin/lighttpd -- -D -f /tmp/discovery-lighttpd.conf && "
                  "sleep 2 && /usr/sbin/revival-discovery refresh && sleep 2 && "
                  "test -f /run/revival-discovery/services/https.service")
            records = dns_results(peer, "_https._tcp.local", 12)
            assert any(kind == 33 and struct.unpack_from("!H", value, 4)[0] == 8675 for kind, value in records)
            shell(guest, "kill -TERM $(cat /run/discovery-lighttpd.pid) && "
                  "sleep 2 && /usr/sbin/revival-discovery refresh && "
                  "test ! -e /run/revival-discovery/services/https.service")
            shell(guest, "mkdir /run/revival-smb /run/samba-fixture /tmp/discovery-share && "
                  "printf '[global]\ninterfaces = 10.0.2.15\nbind interfaces only = yes\n"
                  "smb ports = 445\nprivate dir = /run/samba-fixture\nstate directory = /run/samba-fixture\n"
                  "cache directory = /run/samba-fixture\nlock directory = /run/samba-fixture\n"
                  "pid directory = /run/samba-fixture\nncalrpc dir = /run/samba-fixture/ncalrpc\n"
                  "log file = /run/samba-fixture/smbd.log\n[discovery]\npath = /tmp/discovery-share\n"
                  "read only = yes\n' >/run/samba-fixture/smb.conf")
            shell(guest, "setsid /usr/sbin/smbd -F --no-process-group -s /run/samba-fixture/smb.conf "
                  "</dev/null >/run/samba-fixture/start.log 2>&1 & echo $! >/run/samba-fixture/real.pid")
            shell(guest, "mkdir /run/samba-other && "
                  "sed -e 's/samba-fixture/samba-other/g' -e 's/smb ports = 445/smb ports = 1445/' "
                  "/run/samba-fixture/smb.conf >/run/samba-other/smb.conf && "
                  "{ setsid /usr/sbin/smbd -F --no-process-group -s /run/samba-other/smb.conf "
                  "</dev/null >/run/samba-other/start.log 2>&1 & echo $! >/run/revival-smb/managed.pid; }")
            shell(guest, "sleep 2 && grep -q '0F02000A:01BD' /proc/net/tcp && "
                  "grep -q '0F02000A:05A5' /proc/net/tcp && /usr/sbin/revival-discovery refresh && "
                  "! pidof wsdd2 && test ! -e /run/revival-discovery/services/smb.service && "
                  "kill -TERM $(cat /run/revival-smb/managed.pid) && "
                  "cp /run/samba-fixture/real.pid /run/revival-smb/managed.pid")
            shell(guest, "sleep 2 && /usr/sbin/revival-discovery refresh && sleep 2 && "
                  "{ cat /run/samba-fixture/start.log /run/revival-discovery/wsdd2.log /proc/net/tcp /proc/net/udp || :; } && "
                  "pidof avahi-daemon && pidof wsdd2 && grep -q '_smb._tcp' /run/revival-discovery/services/smb.service && "
                  "grep -q ':0E76 ' /proc/net/udp && grep -q ':0E76 ' /proc/net/tcp")
            records = dns_results(peer, "_smb._tcp.local", 12)
            assert any(kind == 12 for kind, _ in records)
            assert any(kind == 33 and struct.unpack_from("!H", value, 4)[0] == 445 for kind, value in records)
            wsd_probe(peer)
            shell(guest, 'kill -TERM "$(cat /run/revival-smb/managed.pid)" && '
                  "sleep 2 && /usr/sbin/revival-discovery refresh && pidof avahi-daemon && ! pidof wsdd2 && "
                  "test ! -e /run/revival-discovery/services/smb.service && "
                  "/etc/init.d/S57revival-discovery stop && ! pidof avahi-daemon")
        finally:
            if peer is not None:
                peer.close()
            guest.close(force=True)
    assert digest(args.root) == initial
    print("PASS ARM mDNS A, SMB and HTTPS DNS-SD, WSD ProbeMatch, PID attribution, withdrawal and immutable root")


if __name__ == "__main__":
    main()
