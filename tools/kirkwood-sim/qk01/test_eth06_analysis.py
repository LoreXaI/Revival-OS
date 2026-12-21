# SPDX-License-Identifier: GPL-3.0-or-later
"""ETH-06 offline checks. The optional P0 archive isn't required."""
import unittest

from eth06 import analysis as a


class Counters(unittest.TestCase):
    def setUp(self):
        self.pre = dict(boot="b", cookie="1", monotonic_ns=10,
                        info=dict(bytes_acked=7, total_retrans=5, rtt=31))
        self.post = dict(boot="b", cookie="1", monotonic_ns=90,
                         info=dict(bytes_acked=7+a.MIB, total_retrans=8, rtt=20, bytes_retrans=4344))

    def test_sender_and_host(self):
        header = "TcpExt: TCPSpuriousRtxHostQueues TCPTimeouts\nTcpExt: "
        self.pre["global"] = a.proc_tcp(header+"8 1\nTcp: InCsumErrors\nTcp: 1")
        self.post["global"] = a.proc_tcp(header+"28 1\nTcp: InCsumErrors\nTcp: 7")
        window = a.endpoint(self.pre, self.post)
        self.assertEqual(window["span_ns"], 80)
        self.assertEqual(window["host_global"]["TCPSpuriousRtxHostQueues"], 20)
        self.assertEqual(window["host_global"]["TcpInCsumErrors"], 6)
        self.assertEqual(window["host_global"]["TCPTimeouts"], 0)
        self.assertIsNone(window["host_global"]["TCPSpuriousRTOs"])
        self.assertEqual([x["rtt"] for x in window["ends"]], [31, 20])
        self.assertIsNone(window["delta"]["bytes_retrans"])
        self.assertEqual(a.ratios(window["delta"])["retrans_per_acked_MiB"], 3)

    def test_two_clocks_two_hosts(self):
        labels = dict(window_id="01", flow_id="smb1")
        sender = [self.pre | labels, self.post | labels]
        receiver = [labels | dict(boot="c", cookie="7", monotonic_ns=t, info={},
                                  **{"global": {"TCPBacklogDrop": n}})
                    for t, n in [(5000, 5), (5060, 8)]]
        report = a.flow(sender, receiver)
        self.assertEqual(report["receiver"]["span_ns"], 60)
        self.assertEqual(report["ratios"]["retrans_per_acked_MiB"], 3)
        self.assertEqual(report["receiver"]["host_global"]["TCPBacklogDrop"], 3)
        self.assertIsNone(report["sender"]["host_global"]["TCPBacklogDrop"])
        receiver[-1]["flow_id"] = "smb2"
        with self.assertRaises(ValueError):
            a.flow(sender, receiver)

    def test_malformed_proc(self):
        for text in ("Tcp: X", "Tcp: X\nTcp: 1 0", "Tcp: X\nTcpExt: 1",
                     "Tcp: InCsumErrors InCsumErrors\nTcp: 0 1"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                a.proc_tcp(text)

    def test_discontinuous(self):
        for patch in (dict(boot="new"), dict(cookie="2"), dict(monotonic_ns=10),
                      dict(info=dict(total_retrans=2)), dict(info=dict(bytes_acked=-1))):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                a.endpoint(self.pre, self.post | patch)

    def test_denominators(self):
        self.assertEqual(a.ratios(dict(total_retrans=2, bytes_acked=a.MIB, bytes_retrans=200,
                                       bytes_sent=2000, data_segs_out=40)),
                         dict(retrans_per_acked_MiB=2, retrans_B_per_sent_B=.1,
                              retrans_per_data_seg_out=.05))
        zero = dict.fromkeys(a.TOTALS, 0)
        self.assertTrue(all(v is None for v in a.ratios(zero).values()))
        self.assertEqual(a.ratios(zero | dict(bytes_acked=1))["retrans_per_acked_MiB"], 0)
        with self.assertRaises(ValueError):
            a.ratios(dict(bytes_sent=False))

    def test_weighted_complete_only(self):
        r1 = dict(total_retrans=9, bytes_acked=a.MIB, data_segs_out=80)
        r2 = dict(total_retrans=1, bytes_acked=9*a.MIB)
        res = a.sender_summary([("a", r1), ("b", r2)])
        self.assertEqual(res["ratios"]["retrans_per_acked_MiB"], 1)
        self.assertIsNone(res["ratios"]["retrans_per_data_seg_out"])
        self.assertEqual(res["observed"]["data_segs_out"], 1)
        with self.assertRaises(ValueError):
            a.sender_summary([("a", r1), ("a", r2)])

    def test_wrong_p0(self):
        with self.assertRaisesRegex(ValueError, "source changed"):
            a.p0(a.MEM03/"aa.json")


class Historical(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = a.history()

    def test_delivery(self):
        for r in self.data["windows"]:
            self.assertEqual(sum(r["sink_gaps_ns"]), r["elapsed_ns"])
            self.assertNotIn(6, r["pending_at_sink4"])
        left, right, extra = self.data["windows"][8:11]
        self.assertEqual(left["submit_minus_sink4_ns"], {"5": -74715611, "6": 1396625})
        self.assertEqual(right["submit_minus_sink4_ns"], {"5": -77229558, "6": 1286193})
        self.assertEqual(extra["pending_at_sink4"], [])

    def test_pair05(self):
        obs = self.data["pairs"][4]
        self.assertEqual(obs["elapsed_ns"], 1411976957)
        self.assertEqual(obs["sink_gaps_ns"][4], 1169770965)
        self.assertAlmostEqual(obs["gap45_fraction"], .828463212)
        keys = ("busy", "worker", "other_busy_est", "other_system_est")
        self.assertEqual([obs["ticks"][k] for k in keys], [155, 3, 152, 134])

    def test_reverse(self):
        p1, _, _, p4, _, p6 = self.data["pairs"]
        self.assertEqual(p1["ticks"]["other_busy_est"], -414)
        self.assertEqual(p1["sink_gaps_ns"][2], -1403969547)
        self.assertLess(p4["elapsed_ns"], 0)
        self.assertGreater(p4["sink_gaps_ns"][4], 0)
        self.assertEqual(p6["sink_gaps_ns"][4], 1414042381)

    def test_ack_and_file_differ(self):
        tx = self.data["sender"]
        self.assertEqual(tx["totals"], dict(total_retrans=178, bytes_acked=616590162,
                                            bytes_sent=616850066, bytes_retrans=257744,
                                            data_segs_out=426154))
        self.assertNotEqual(tx["ratios"]["retrans_per_acked_MiB"], 178/(49*12))
        self.assertIsNone(self.data["simultaneous_host_global"])
