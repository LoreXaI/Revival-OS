# SPDX-License-Identifier: GPL-3.0-or-later
"""Relative TCP ranges from ordered, complete frames on one observation clock.

Interfaces, addresses, ports, original sequence numbers, absolute timestamps,
TCP timestamps and payload never enter the result. Input remains private.
"""
from bisect import bisect_left
from heapq import heappop, heappush
from struct import unpack_from

if __package__ == "eth06":
    from net_capture import _service
else:
    from ..net_capture import _service

SYN, FIN, RST, ACK = 2, 1, 4, 16
HALF = 1 << 31


def _distance(n, reference):
    """Signed serial distance for unambiguous spans below half the TCP space."""
    offset = (n - reference + HALF) % (2 * HALF) - HALF
    if offset == -HALF:
        raise ValueError("ambiguous sequence distance")
    return offset


def _options(data, flags):
    mss, sacks = None, []
    i = 0
    while i < len(data):
        kind = data[i]
        if kind == 0:
            break
        if kind == 1:
            i += 1
            continue
        if i+2 > len(data) or not 2 <= data[i+1] <= len(data)-i:
            raise ValueError("bad TCP option length")
        end = i+data[i+1]
        if kind == 2:
            if not flags & SYN or mss is not None or end-i != 4:
                raise ValueError("unexpected MSS")
            mss = unpack_from("!H", data, i+2)[0]
        if kind == 5:
            if not flags & ACK or sacks or end-i < 10 or (end-i-2) % 8:
                raise ValueError("bad SACK option")
            sacks = [unpack_from("!II", data, j) for j in range(i+2, end, 8)]
        i = end
    return mss, sacks


def _insert(intervals, start, end):
    """Count bytes inside the previous union, then merge adjacent ranges."""
    i = bisect_left(intervals, (start,))
    if i and intervals[i-1][1] >= start:
        i -= 1
    j, repeated = i, 0
    left, right = start, end
    while j < len(intervals) and intervals[j][0] <= end:
        a, b = intervals[j]
        repeated += min(b, end) - max(a, start)
        left, right = min(a, left), max(b, right)
        j += 1
    intervals[i:j] = [(left, right)]
    return repeated


class _Direction:
    def __init__(self, side):
        self.base = self.syn = self.last_ack = self.high_ack = None
        self.last_ack_ns = None
        self.closed = False
        self.edge = 0
        self.intervals = []
        self.pending = []
        self.report = dict(side=side, origin=None, mss=None, payload_B=0, unique_B=0,
                           repeated_B=0, overlap_packets=0, full_overlap_packets=0,
                           partial_overlap_packets=0, ends_on_block=None, dsack_packets=0,
                           events=[])

    def relative(self, n, origin):
        if self.base is None:
            self.base = n
            self.report["origin"] = origin
        return self.edge + _distance(n, self.base + self.edge)

    def acknowledge(self, n, sacks, t, event):
        ack = self.relative(n, "first_ack")
        event["ack"] = ack
        if self.last_ack is not None:
            event["ack_delta"] = ack - self.last_ack
            event["ack_gap_ns"] = t - self.last_ack_ns
        self.last_ack_ns = t
        self.last_ack = ack
        if self.high_ack is None or ack > self.high_ack:
            self.high_ack = ack
        while self.pending and self.pending[0][0] <= ack:
            _, index = heappop(self.pending)
            sent = self.report["events"][index]
            sent["to_ack_ns"] = t - sent["ns"]
        for left, right in sacks:
            start = ack + _distance(left, n)
            size = _distance(right, left)
            if size <= 0:
                raise ValueError("invalid SACK range")
            event["sack"].append([start, start+size])
        if sacks:
            first, *rest = event["sack"]
            a, b = first
            event["dsack"] = b <= ack or bool(rest and rest[0][0] <= a and b <= rest[0][1])

    def record(self, t, seq, ack, flags, size, mss, sacks, peer, block):
        report = self.report
        if flags & SYN:
            self.syn = seq
            if mss is not None:
                report["mss"] = mss
        # Zero is a sentinel on some resets. Subtracting the origin from
        # that sentinel could disclose the sequence base.
        if flags & RST and not size:
            start = end = None
        else:
            start = self.relative(seq + int(bool(flags & SYN)), "syn" if flags & SYN else "first_seq")
            end = start+size
            self.edge = max(self.edge, end + int(bool(flags & FIN)))
        repeated = _insert(self.intervals, start, end) if size else 0
        event = dict(ns=t, seq=start, end=end, flags=flags, payload_B=size,
                     repeated_B=repeated, ack=None, ack_delta=None, ack_gap_ns=None, sack=[], dsack=False,
                     to_ack_ns=None, already_acked=None)
        if flags & ACK:
            peer.acknowledge(ack, sacks, t, event)
            report["dsack_packets"] += int(event["dsack"])
        if size:
            event["already_acked"] = self.high_ack is not None and end <= self.high_ack
            if not event["already_acked"]:
                heappush(self.pending, (end, len(report["events"])))
        report["payload_B"] += size
        report["unique_B"] += size-repeated
        report["repeated_B"] += repeated
        if block and report["origin"] == "syn" and report["ends_on_block"] is None:
            report["ends_on_block"] = 0
        if repeated:
            report["overlap_packets"] += 1
            report["full_overlap_packets" if size == repeated else "partial_overlap_packets"] += 1
            if report["ends_on_block"] is not None:
                report["ends_on_block"] += int(end > 0 and end % block == 0)
        report["events"].append(event)


def analyse(frames, block=None):
    """Accept (monotonic ns, side of origin 0/1, Ethernet bytes without FCS).

    Range [seq,end) covers payload only, relative to ISN+1 or first observed
    sequence/peer ACK if SYN is missing. ends_on_block counts overlapping
    packets whose *packet end* is positive and block-aligned in the TCP stream.
    """
    if block is not None and (type(block) is not int or block <= 0):
        raise ValueError("expected positive block size")
    connections, active = [], {}
    skipped = 0
    origin = previous = None
    for ns, side, raw in frames:
        if type(ns) is not int or ns < 0 or (previous is not None and ns < previous):
            raise ValueError("unordered capture")
        if type(side) is not int or side not in (0, 1):
            raise ValueError("invalid side")
        if origin is None:
            origin = ns
        previous = ns
        if len(raw) < 14:
            raise ValueError("short Ethernet header")
        if raw[12:14] != b"\x08\x00":
            skipped += 1
            continue
        # Reuse the QK-01 bounds, IP length and fragmentation checks.
        _service(raw, len(raw), "tx", {})
        if raw[23] != 6:
            skipped += 1
            continue
        offset = 14 + (raw[14] & 15)*4
        src, dst, seq, ack, length, flags = unpack_from("!HHIIBB", raw, offset)
        header_end = offset + (length >> 4)*4
        size = 14 + unpack_from("!H", raw, 16)[0] - header_end
        mss, sacks = _options(raw[offset+20:header_end], flags)
        key = ((bytes(raw[26:30]), src), (bytes(raw[30:34]), dst))
        if side:
            key = key[::-1]
        pair = active.get(key)
        fresh = pair is None
        if pair and flags & SYN:
            fresh = pair[side].syn not in (None, seq) or any(s.closed for s in pair)
            if not flags & ACK and pair[side].syn is None:
                fresh = True
        if fresh:
            pair = active[key] = [_Direction(0), _Direction(1)]
            connections.append(dict(id=len(connections)+1, directions=[s.report for s in pair]))
        if flags & (RST | FIN):
            pair[side].closed = True
        pair[side].record(ns-origin, seq, ack, flags, size, mss, sacks, pair[1-side], block)
    return dict(schema="eth06-sequence-v1", block=block, connections=connections,
                skipped=skipped, limits=[
                    "One capture clock. ACK deltas are signed bytes since previous ACK.",
                    "to_ack_ns ends at first later cumulative ACK covering the end. "
                    "Not an RTT and not attribution to a particular transmission.",
                    "Ranges can repeat through capture duplication or offload. No loss or TLP inference.",
                    "SACK/DSACK describe observed options only. No checksum validation.",
                    "Missing SYN limits lifetime separation and disables block alignment. "
                    "New SYN identities split tuple reuse. Serial distances must be below 2^31.",
                    "Skipped frames are not untagged IPv4 TCP. Payload and identities omitted."])
