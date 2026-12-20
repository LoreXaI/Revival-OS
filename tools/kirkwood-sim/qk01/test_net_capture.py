"""Private, synthetic QK-01 capture tests. No virtual machine required."""
import struct
import tempfile
import unittest
from pathlib import Path

from net_capture import parse, phase_ranges


GUEST = bytes.fromhex("020000000001")
PEER = bytes.fromhex("020000000002")
PORTS = {445: "smb", 2049: "nfs", 3000: "mount"}


def tcp(src=GUEST, dst=PEER, sport=445, dport=2049, *, size=54, flags=0, protocol=6, options=0):
    eth = struct.pack("!6s6sH", dst, src, 0x0800)
    ip = struct.pack("!BBHHHBBHII", 0x45 + options, 0, size - 14, 1, flags, 64, protocol, 0, 0, 0)
    transport = struct.pack("!HHIIBBHHH", sport, dport, 1, 0, 0x50, 16, 0, 0, 0)
    return (eth + ip + bytes(4 * options) + transport).ljust(size, b"Z")


def capture(*frames, order="<", snap=64):
    wire = struct.pack(order + "IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, snap, 1)
    for sec, usec, frame in frames:
        wire += struct.pack(order + "IIII", sec, usec, min(len(frame), snap), len(frame))
        wire += frame[:snap]
    return wire


class Capture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "fixture"

    def test_guest_port_time_and_projection(self):
        for order, snap in [("<", 64), (">", 96)]:
            self.path.write_bytes(capture(
                (41, 999999, tcp(size=1514)), (42, 0, tcp(PEER, GUEST)),
                (42, 0, tcp(sport=3000, size=8192, options=1)),
                (42, 37, tcp(sport=4321)), (42, 98, tcp(protocol=17)), order=order, snap=snap))
            rows = parse(self.path, GUEST.hex(":"), PORTS)
            self.assertEqual(rows[0], dict(seq=0, t_us=0, length=1514, service="smb", direction="tx",
                                           l2="ipv4", destination="unicast", oversize=False))
            self.assertEqual([r["t_us"] for r in rows], [0, 1, 1, 38, 99])
            self.assertEqual([r["seq"] for r in rows], list(range(5)))
            self.assertEqual([r["service"] for r in rows], ["smb", "nfs", "mount", "other", "other"])
            self.assertEqual(rows[1]["direction"], "rx")
            self.assertEqual(rows[2]["length"], 8192)
            self.assertTrue(rows[2]["oversize"])

    def test_group_addresses(self):
        arp = b"\xff" * 6 + GUEST + b"\x08\x06" + bytes(28)
        ipv6 = b"\x33\x33" + bytes(4) + PEER + b"\x86\xdd\x60" + bytes(39)
        self.path.write_bytes(capture((1, 0, arp), (1, 100, ipv6)))
        rows = parse(self.path, GUEST, PORTS)
        self.assertEqual([(r["direction"], r["l2"], r["destination"], r["service"]) for r in rows],
                         [("tx", "arp", "broadcast", "other"), ("rx", "ipv6", "multicast", "other")])

    def test_phase_boundaries(self):
        data = capture((1, 0, tcp()), (1, 1, tcp(size=1514)))
        self.path.write_bytes(data)
        mid = 24 + 16 + 54
        self.assertEqual(phase_ranges(self.path, [24, mid, mid, len(data)]), [0, 1, 1, 2])
        for offsets in ([0], [24.0], [mid - 1], [mid + 1], [mid, 24], [len(data) + 1]):
            with self.assertRaises(ValueError):
                phase_ranges(self.path, offsets)

    def test_container_corruption(self):
        data = capture((1, 0, tcp()))
        for invalid in [b"", data[:24], data[:26], data[:-1], data + b"x",
                        bytes(4) + data[4:], data[:20] + bytes(4) + data[24:],
                        data[:32] + struct.pack("<I", 53) + data[36:-1],
                        capture((1, 0, tcp()), snap=65536), capture((1, 1000000, tcp())),
                        capture((1, 50, tcp()), (1, 49, tcp())), capture((1, 1, bytes(13)))]:
            self.path.write_bytes(invalid)
            with self.assertRaises(ValueError):
                parse(self.path, GUEST, PORTS)

    def test_ambiguous_frames(self):
        for frame in [tcp(src=PEER, dst=PEER), tcp(src=PEER, dst=bytes(6)),
                      tcp(flags=0x2000), tcp(flags=2), tcp()[:20], tcp(options=9, size=90),
                      tcp()[:46] + bytes(8), tcp()[:12] + b"\x81\x00" + tcp()[12:]]:
            self.path.write_bytes(capture((1, 0, frame)))
            with self.assertRaises(ValueError):
                parse(self.path, GUEST, PORTS)

    def test_invalid_configuration(self):
        self.path.write_bytes(capture((1, 0, tcp())))
        for mac, ports in [(bytes(6), PORTS), ("bad", PORTS), (b"\xff" * 6, PORTS),
                           (GUEST, {445: "unreviewed"}), (GUEST, {True: "smb"})]:
            with self.assertRaises(ValueError):
                parse(self.path, mac, ports)
