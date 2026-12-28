# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from sim07.network import MIB, PROFILE, cost, history


class Network(unittest.TestCase):
    def test_development_only(self):
        for direction, events in (("tx", (3575, 3652)), ("rx", (3368, 3368))):
            c = cost(direction, 32*MIB)
            self.assertEqual((c.irqs, c.polls), events)
            self.assertEqual(c.segments, 23552)
            self.assertEqual(c.direction, direction)
            self.assertAlmostEqual(c.network_us, c.irq_us + c.napi_us + c.tcp_us)

    def test_duplex(self):
        c = cost("rx", 65536, "GE1", ack_every=2)
        self.assertEqual((c.port, c.segments, c.acks), ("GE1", 46, 23))
        self.assertEqual(c.link_us, (65536+46*90)*.008)
        self.assertEqual(c.ack_link_us, 23*90*.008)
        d = cost("rx", 65536, "GE1")
        self.assertGreater(c.network_us, d.network_us)
        self.assertEqual(c.worker_us, d.worker_us)
        self.assertEqual(c.link_us, d.link_us)
        self.assertEqual(cost("tx", 65537).segments, 47)

    def test_direct120(self):
        for service, ops in (("smb1", 882), ("smb8", 846)):
            self.assertEqual(cost(service, 49*MIB).cesa_ops, ops)
            self.assertGreater(cost(service, MIB).cesa_us, 0)
            self.assertEqual(cost(service, 65536).cesa_us, 0)
        for service in ("https", "nfs", "rx", "tx"):
            self.assertEqual(cost(service, MIB).cesa_ops, 0)

    def test_sensitivity(self):
        for service in PROFILE:
            costs = [cost(service, MIB, variant=v) for v in ("low", "base", "high")]
            for a,b in zip(costs, costs[1:]):
                self.assertLess(a.worker_us, b.worker_us)
                self.assertLess(a.network_us, b.network_us)
                self.assertEqual(a.link_us, b.link_us)

    def test_history(self):
        h = history()
        self.assertEqual(h["rx"]["switches"], 403)
        self.assertAlmostEqual(h["rx"]["MiB_s"], 69.557, places=3)
        self.assertEqual(h["tx"]["switches"], 254)
        for cap, gaps in ((MIB, [0,0]), (8*MIB, [6,6])):
            self.assertEqual([r["gaps_ge_500ms"] for r in h.values() if r.get("cap_B")==cap], gaps)

    def test_invalid(self):
        for n in (False, 0, -1, 0.1):
            with self.assertRaises(ValueError):
                cost("tx", n)
        for args in (("udp", 1), ("tx", 1, "GE2")):
            with self.assertRaises(ValueError):
                cost(*args)
        with self.assertRaises(ValueError):
            cost("tx", 1, ack_every=0)
        with self.assertRaises(ValueError):
            cost("tx", 1, variant="fit")
