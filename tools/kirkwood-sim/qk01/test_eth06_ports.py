# SPDX-License-Identifier: GPL-3.0-or-later
"""Autonomous offers and accounting on two QK-01 ports."""
import unittest

if __package__:
    from .eth06 import ports
else:
    from eth06 import ports


IDLE = ("idle", 0)
TX = ("tx", 8)
RX = ("rx", 8)


def run(a=TX, b=IDLE, **kwargs):
    return ports.simulate((a, b), 17, ports.Profile(**kwargs))


class Ports(unittest.TestCase):
    def test_idle(self):
        r = run(IDLE)
        self.assertEqual(r["drained"]["cpu_idle_ns"], r["horizon_ns"])
        self.assertEqual(r["irq_entries"], 0)
        self.assertIsNone(r["cpu_ns_per_delivered_MiB"])

    def test_independent_rings_mirror(self):
        a, b = run(jitter_ns=0), run(IDLE, TX, jitter_ns=0)
        self.assertEqual(a["ports"]["GE0"], b["ports"]["GE1"])
        self.assertEqual(a["ports"]["GE1"]["drained"]["irq"], 0)
        self.assertEqual(a["drained"]["cpu_busy_ns"], b["drained"]["cpu_busy_ns"])

    def test_split_skb_and_ack(self):
        segmented = run()["ports"]["GE0"]["drained"]
        linear = run(skb_segments=1)["ports"]["GE0"]["drained"]
        self.assertEqual(segmented["segments"], 8*12)
        self.assertEqual(segmented["acks"], 8*6)
        self.assertEqual(segmented["tx_skb"], 16)
        self.assertEqual(segmented["tx_desc"], 192)
        self.assertEqual(linear["tx_skb"], linear["tx_desc"])
        self.assertEqual(linear["tso_segments"], 0)
        for key in ("delivered_B", "tx_mac_B", "rx_mac_B", "tx_frames", "rx_frames"):
            self.assertEqual(segmented[key], linear[key])

    def test_odd_tail_and_reverse_ack(self):
        r = run(RX, burst_B=4096)["ports"]["GE0"]["drained"]
        self.assertEqual(r["segments"], 32*3)
        self.assertEqual(r["tx_frames"], 32*2)
        self.assertEqual(r["tx_desc"], r["ack_delivered"])
        self.assertEqual(r["rx_frames"], r["rx_skb"])
        self.assertEqual(r["rx_frames"], r["rx_desc"])

    def test_shared_preemption(self):
        row = run(TX, RX)
        t = row["observed"]
        self.assertGreater(row["cpu_queue"]["preemptions"], 0)
        self.assertGreater(t["cpu_dma_overlap_ns"], 0)
        self.assertEqual(sum(t["cpu_by_context_ns"].values()), row["horizon_ns"])
        self.assertEqual(t["cpu_only_ns"] + t["device_only_ns"] +
                         t["cpu_device_overlap_ns"] + t["neither_ns"], row["horizon_ns"])

    def test_budget_and_recovery(self):
        r = run(tx_ring=16)["ports"]["GE0"]["drained"]
        self.assertEqual(r["stops"], r["wakes"])
        self.assertGreater(r["stops"], 0)
        self.assertGreater(r["backlog_peak_skb"], 0)
        self.assertLessEqual(r["tx_peak_desc"], 16)
        self.assertEqual(r["queued_skb"], 0)
        self.assertEqual(r["tx_used_desc"], 0)

    def test_tail_and_loss_are_distinct(self):
        r = run(("rx", 16), rx_us=20000)
        end = r["ports"]["GE0"]["drained"]
        self.assertGreater(r["drain_ns"], 0)
        self.assertGreater(r["ports"]["GE0"]["observed"]["backlog_B"], 0)
        self.assertGreater(end["lost_B"], 0)
        self.assertEqual(end["lost_B"] + end["delivered_B"], 262144)
        self.assertEqual(end["backlog_B"], 0)
        self.assertEqual(end["rx_desc"] + end["rx_drops"], end["rx_frames"])

    def test_boundary_effect(self):
        a, b = run(RX, RX), run(RX, RX, phase_ppm=900000)
        self.assertEqual(a["drain_ns"], 0)
        self.assertGreater(b["drain_ns"], 0)
        self.assertLess(b["delivered_MiB_s"], a["delivered_MiB_s"])
        self.assertEqual(a["ports"]["GE1"]["drained"]["delivered_B"],
                         b["ports"]["GE1"]["drained"]["delivered_B"])

    def test_balanced_demand(self):
        a, b = run(TX), run(("tx", 4), ("tx", 4))
        self.assertEqual(a["dma_B"], b["dma_B"])
        self.assertEqual(a["delivered_MiB_s"], b["delivered_MiB_s"])
        self.assertEqual(b["delivered_MiB_s"], 8)

    def test_reproducibility(self):
        self.assertEqual(run(TX, TX, jitter_ns=0), run(TX, TX, jitter_ns=0))
        self.assertNotEqual(run(TX, RX), ports.simulate((TX, RX), 47))

    def test_invalid_profiles(self):
        for kw in (dict(mss_B=0), dict(mss_B=1449), dict(tx_ring=1),
                   dict(jitter_ns=2000000), dict(phase_ppm=1000000), dict(ack_every=-1)):
            with self.assertRaises(ValueError):
                run(**kw)
        for bad in (("bad", 1), ("tx", 0), ("idle", 4)):
            with self.assertRaises(ValueError):
                run(bad)
