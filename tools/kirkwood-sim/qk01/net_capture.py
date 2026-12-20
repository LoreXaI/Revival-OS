"""Private QEMU filter-dump to packet geometry for the isolated QK-01 netdev.

QEMU 10.2.1 net/dump.c writes classic Ethernet PCAP (one writev per frame,
QEMU_CLOCK_VIRTUAL, microseconds plus a session epoch). Keep capture files
private, even short prefixes can contain data. Neither packet contents nor
absolute timestamps, addresses or ports enter the replay.
"""
from pathlib import Path
import re
import struct


def _records(path):
    """Validate the QEMU subset and yield the byte offset after each record."""
    with Path(path).open("rb") as stream:
        order = {b"\xd4\xc3\xb2\xa1": "<", b"\xa1\xb2\xc3\xd4": ">"}.get(stream.read(4))
        header = stream.read(20)
        if not order or len(header) != 20:
            raise ValueError("expected classic PCAP with microsecond timestamps")
        major, minor, zone, sig, snap, link = struct.unpack(order + "HHIIII", header)
        if (major, minor, zone, sig, link) != (2, 4, 0, 0, 1) or not 64 <= snap <= 96:
            raise ValueError("expected Ethernet PCAP 2.4 from filter-dump, maxlen=64..96")
        record = struct.Struct(order + "IIII")
        previous = None
        while raw := stream.read(record.size):
            if len(raw) != record.size:
                raise ValueError("partial PCAP record header")
            sec, usec, included, length = record.unpack(raw)
            stamp = sec * 1_000_000 + usec
            if usec >= 1_000_000 or (previous is not None and stamp < previous):
                raise ValueError("invalid or decreasing PCAP timestamp")
            if previous is None:
                start = stamp
            previous = stamp
            if not 14 <= length <= 65535 + 14 or included != min(length, snap):
                raise ValueError("invalid PCAP lengths")
            data = stream.read(included)
            if len(data) != included:
                raise ValueError("partial PCAP frame")
            yield stream.tell(), stamp - start, length, data
        if previous is None:
            raise ValueError("empty PCAP")


def phase_ranges(path, offsets):
    """Turn ordered PCAP sizes at phase boundaries into exclusive frame indices.

    Read only after QEMU shutdown. A repeated boundary gives an empty phase.
    This joins phases by observation order, without subtracting host and
    virtual timestamps. A partial write at any requested boundary is an error.
    """
    offsets = list(offsets)
    if any(type(n) is not int or n < 24 for n in offsets) or offsets != sorted(offsets):
        raise ValueError("invalid PCAP boundaries")
    wanted = set(offsets)
    indices = {24: 0}
    for count, (end, *_) in enumerate(_records(path), 1):
        if end in wanted:
            indices[end] = count
    if not wanted <= indices.keys():
        raise ValueError("phase offset outside capture or inside a record")
    return [indices[n] for n in offsets]


def _service(frame, length, direction, ports):
    """Only unfragmented IPv4 TCP to/from the guest server ports is in scope."""
    if length < 34 or frame[14] >> 4 != 4:
        raise ValueError("invalid IPv4 header")
    ihl = (frame[14] & 15) * 4
    total, _, fragmentation = struct.unpack_from("!HHH", frame, 16)
    if not 20 <= ihl <= total <= length - 14:
        raise ValueError("invalid IPv4 lengths")
    if frame[23] != 6:
        return "other"
    if fragmentation & 0x3fff:
        raise ValueError("fragmented TCP not supported")
    tcp = 14 + ihl
    if total < ihl + 20 or tcp + 4 > len(frame):
        raise ValueError("incomplete TCP header or ports")
    if tcp + 12 < len(frame) and not 20 <= (frame[tcp + 12] >> 4) * 4 <= total - ihl:
        raise ValueError("invalid TCP data offset")
    src, dst = struct.unpack_from("!HH", frame, tcp)
    return ports.get(src if direction == "tx" else dst, "other")


def parse(path, guest_mac, ports):
    """One row per record in file order, with time relative to the first record.

    The guest MAC labels a dedicated two-ended link. RX means offered to the
    virtual NIC, not proof of guest delivery. The original L2 length excludes
    FCS. Do not infer physical segmentation, padding, ACK count or offload.
    """
    if isinstance(guest_mac, str) and re.fullmatch(r"(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}", guest_mac):
        guest_mac = bytes.fromhex(guest_mac.replace(":", ""))
    if (not isinstance(guest_mac, bytes) or len(guest_mac) != 6 or
            guest_mac[0] & 1 or guest_mac == bytes(6)):
        raise ValueError("invalid guest MAC")
    if not isinstance(ports, dict) or any(
            type(p) is not int or not 1 <= p <= 65535 or s not in ("smb", "mount", "nfs")
            for p, s in ports.items()):
        raise ValueError("invalid guest TCP service map")
    rows = []
    kinds = {0x0800: "ipv4", 0x0806: "arp", 0x86dd: "ipv6"}
    for _, t_us, length, frame in _records(path):
        dst, src, ethertype = struct.unpack_from("!6s6sH", frame)
        if src[0] & 1 or src == bytes(6) or src == dst:
            raise ValueError("ambiguous Ethernet endpoints")
        if dst == b"\xff" * 6:
            destination = "broadcast"
        else:
            destination = "multicast" if dst[0] & 1 else "unicast"
        direction = "tx" if src == guest_mac else "rx"
        if direction == "rx" and dst != guest_mac and destination == "unicast":
            raise ValueError("frame outside guest link")
        if ethertype in (0x8100, 0x88a8):
            raise ValueError("expected untagged guest link")
        l2 = kinds.get(ethertype, "other")
        service = _service(frame, length, direction, ports) if l2 == "ipv4" else "other"
        rows.append(dict(seq=len(rows), t_us=t_us, direction=direction, length=length,
                         service=service, l2=l2, destination=destination, oversize=length > 1514))
    return rows
