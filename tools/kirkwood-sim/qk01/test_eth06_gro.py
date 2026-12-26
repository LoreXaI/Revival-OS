# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from pathlib import Path

from eth06 import gro
from eth06.gro.__main__ import replay


class Gro(unittest.TestCase):
    def setUp(self):
        self.ip = ("Ip: InReceives InHdrErrors InAddrErrors InUnknownProtos InDiscards ReasmReqds OutRequests\n"
                   "Ip: 5 0 0 0 0 0 1\n")
        self.ext = ("IpExt: InCEPkts InNoECTPkts InECT1Pkts InECT0Pkts InCsumErrors\n"
                    "IpExt: 1 4 2 3 0\n")
        self.text = self.ip + self.ext
        self.post = gro.snapshot(self.text)
        self.pre = dict.fromkeys(self.post, 0)

    def test_all_ecn_and_tx(self):
        edge = gro.snapshot(self.text + self.ip.replace("0 1\n", "0 2\n"))
        self.assertEqual(gro.ipv4(self.pre, edge)["segments_per_ipv4_skb"], 2)

    def test_complete_source(self):
        snmp = "BEGIN snmp\n" + self.ip + "Tcp: New\nTcp: -1\nEND snmp\n"
        data = snmp + "BEGIN netstat\n" + self.ext + "END netstat\n" + snmp
        groups = gro.tables(data)
        self.assertEqual(groups[0]["rows"][-1]["values"], ["-1"])
        self.assertEqual(gro.snapshot(data), self.post)
        for bad in (data[:-4], data + "unexpected", data.replace("Tcp: -1", "Tcp: 1 2")):
            with self.assertRaises(ValueError):
                gro.tables(bad)
            with self.assertRaises(ValueError):
                gro.snapshot(bad)
        with self.assertRaises(ValueError):
            gro.snapshot(data[:-len(snmp)])

    def test_partial_and_moving_edges(self):
        for bad in (self.ip, self.text[:-2], self.text * 2,
                    self.text + self.ip.replace("Ip: 5", "Ip: 6"),
                    self.text.replace("1 4", "-1 4"),
                    self.text.replace("InCEPkts", "InECT0Pkts")):
            with self.assertRaises(ValueError):
                gro.snapshot(bad)

    def test_exclusions(self):
        for bad in [self.pre, dict(self.post, InReceives=11),
                    dict(self.post, InCEPkts=None), dict(self.post, InECT1Pkts=-1),
                    *(dict(self.post, **{k: 1}) for k in gro.ERRORS)]:
            with self.assertRaises(ValueError):
                gro.ipv4(self.pre, bad)
        with self.assertRaises(ValueError):
            gro.ipv4(self.post, self.pre)

    def test_shared_cpu(self):
        a = dict(port="ge0", begin=1, end=8, data_segs_in=8, pair_sha256="a")
        b = dict(port="ge1", begin=3, end=9, data_segs_in=16, pair_sha256="b")
        result = gro.proxy([a, b])
        self.assertEqual(result["data_per_processed"], 3)
        self.assertIsNone(result["segments_per_ipv4_skb"])
        for bad in (a, dict(b, begin=8), dict(b, end=0)):
            with self.assertRaises(ValueError):
                gro.proxy([a, bad])

    def test_ledger(self):
        root = Path(gro.__file__).resolve().parents[5]
        result = replay(root / "wiki/docs/testing/evidence/eth06/gro-v1")
        self.assertEqual(result, dict(guest=20, hw1=10, h3_proxy=17, fit=False))
        self.assertFalse(result["fit"])
