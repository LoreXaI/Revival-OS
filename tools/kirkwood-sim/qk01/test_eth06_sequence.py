# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic Ethernet frames on one observation clock. Never opens a socket."""
import json
import struct
import unittest

from eth06.sequence import ACK, SYN, FIN, RST, analyse

BASE = (3199821738, 1489928000)
MASK = (1 << 32) - 1


def packet(side, seq=0, size=0, ack=0, flags=ACK, options=b'', bases=BASE):
    src, dst = ((0xc0000201, 29552), (0xc0000202, 2056))[::1-2*side]
    options += bytes(-len(options) % 4)
    header = struct.pack("!HHIIBBHHH", src[1], dst[1],
                         (seq+bases[side]-bool(flags & SYN)) & MASK,
                         (ack+bases[1-side]) & MASK, (20+len(options))*4,
                         flags, 0, 0, 0)
    ip = struct.pack("!BBHHHBBHII", 0x45, 0, 40+len(options)+size, 0, 0, 64, 6, 0, src[0], dst[0])
    return b"abcdefABCDEF\x08\x00"+ip+header+options+bytes([0xf0])*size


def handshake(bases=BASE):
    return [(1000, 0, packet(0, flags=SYN, options=b"\x02\x04\x05\xb4", bases=bases)),
            (1001, 1, packet(1, flags=SYN|ACK, options=b"\x02\x04\x05\x80", bases=bases))]


class Sequence(unittest.TestCase):
    def test_overlap_ack(self):
        frames = handshake()+[(1020, 0, packet(0, 0, 8)), (1025, 0, packet(0, 4, 12)),
                              (1030, 1, packet(1, ack=16)), (1031, 0, packet(0, 0, 8))]
        output = analyse(iter(frames), block=8)
        text = json.dumps(output)
        for label in ('abcdef', '29552', str(BASE[1]), str(BASE[0]-1), '192.0.2.1'):
            self.assertNotIn(label, text)
        a, b = output["connections"][0]["directions"]
        self.assertEqual((a["mss"], b["mss"]), (1460, 1408))
        self.assertEqual((a["payload_B"], a["unique_B"], a["repeated_B"]), (28, 16, 12))
        self.assertEqual((a["partial_overlap_packets"], a["full_overlap_packets"]), (1, 1))
        self.assertEqual(a["ends_on_block"], 2)
        self.assertEqual([x["to_ack_ns"] for x in a["events"]], [None, 10, 5, None])
        self.assertTrue(a["events"][-1]["already_acked"])
        self.assertEqual(b["events"][-1]["ack_delta"], 16)
        self.assertEqual(b["events"][-1]["ack_gap_ns"], 29)

    def test_reset(self):
        frames = handshake()+[(1020, 0, packet(0, seq=-BASE[0], flags=RST))]
        event = analyse(frames)["connections"][0]["directions"][0]["events"][-1]
        self.assertIsNone(event["seq"])
        self.assertIsNone(event["ack"])

    def test_wrap_and_out_of_order(self):
        bases = (MASK-3, 32)
        frames = handshake(bases)
        for i, (seq, size) in enumerate([(12, 4), (0, 4), (2, 12), (5, 2)]):
            frames.append((1002+i, 0, packet(0, seq, size, bases=bases)))
        frames.append((1100, 1, packet(1, ack=16, bases=bases)))
        a, b = analyse(frames)["connections"][0]["directions"]
        self.assertEqual([x["repeated_B"] for x in a["events"]], [0, 0, 0, 4, 2])
        self.assertEqual(b["events"][-1]["ack"], 16)

    def test_dsack_and_regressing_ack(self):
        def sack(*edges):
            return bytes([5, 2+4*len(edges)])+struct.pack("!"+"I"*len(edges),
                                                       *(BASE[0]+x for x in edges))
        frames = handshake()+[
            (1010, 1, packet(1, ack=20, options=sack(8, 12))),
            (1011, 1, packet(1, ack=18, options=sack(24, 28, 22, 32))),
            (1012, 1, packet(1, ack=18, options=sack(24, 28)))]
        b = analyse(frames)["connections"][0]["directions"][1]
        self.assertEqual(b["dsack_packets"], 2)
        self.assertEqual(b["events"][2]["ack_delta"], -2)
        self.assertEqual(b["events"][2]["sack"], [[24, 28], [22, 32]])

    def test_midstream_padding_and_reuse(self):
        short = packet(0, size=4)
        mid = analyse([(2, 0, short+b"padding"), (8, 0, short)], block=4)
        a = mid["connections"][0]["directions"][0]
        self.assertEqual((a["payload_B"], a["repeated_B"], a["ends_on_block"]), (8, 4, None))
        frames = handshake()+[(1010, 0, packet(0, flags=SYN)), (1011, 1, packet(1, flags=FIN)),
                              (1012, 0, packet(0, flags=SYN)), (1013, 0, packet(0, 55, flags=SYN))]
        self.assertEqual(len(analyse(frames)["connections"]), 3)

    def test_reject(self):
        self.assertEqual(analyse([(1, 1, bytes(14))])["skipped"], 1)
        for raw in [packet(0)[:-1], packet(0, options=b"\x02\x00"), packet(0, options=b"\x05\x08")]:
            with self.assertRaises(ValueError):
                analyse([(10, 0, raw)])
        with self.assertRaises(ValueError):
            analyse(handshake()[::-1])
        with self.assertRaises(ValueError):
            analyse(handshake(), block=0)
