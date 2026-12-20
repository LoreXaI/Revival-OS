"""Synthetic contrasts exercise admission, sign, order, mixed frames and drift."""
import json
import tempfile
import unittest
from pathlib import Path

import test_bench
import matrix as m
import pairs
import offline
import exchange as x


def cal(load):
    rows = [r for r in m.schedule("R1") if r["phase"]=="AA" and r["load"]==load]
    for row in rows:
        row.update(eligible=True,metrics=dict.fromkeys(m.metrics(load),10**8),
                   resolution=dict.fromkeys(m.metrics(load),1))
    return m.calibrate(load,rows)


class Review(unittest.TestCase):
    def test_driver(self):
        plan = m.schedule("R1")
        load = "rx-tcp-large"
        data = [r for r in plan if r["phase"]=="F1" and r["load"]==load]
        refs = dict(source_kind="synthetic",source_sha256={"plan":m.sha(m.encode(m.schedule("common")))},not_started=[])
        for r in data:
            eth = dict.fromkeys(offline.MIB_NAMES,0)
            eth.update(good_frames_received=200,frames_1024_to_max_octets=200)
            r.update(integrity=True,status="success",loss=[],cache_matched=True,guard_causes=[],
                     start_ns=0,end_ns=32*offline.NS,eth_delta=eth,
                     source_row_sha256=m.sha(m.encode(r)),**dict.fromkeys(m.metrics(load),1000))
            r["cpu_ns_per_rx_frame"] -= 50 if r["image"]=="R1" else 0
        blocks = [(refs,data[i:i+3]) for i in range(0,15,3)]
        report = pairs.review(cal(load),"R1",blocks)
        for k in ("allocator_forward","allocator_return"):
            self.assertEqual(report[k]["median"]["cpu_ns_per_rx_frame"],-50)
            self.assertFalse(report[k]["unmatched"])
        data[8]["eth_delta"]["frames_64_octets"] += 300
        self.assertTrue(pairs.review(cal(load),"R1",blocks)["allocator_forward"]["unmatched"])
        with self.assertRaises(ValueError):
            pairs.review(cal(load),"R1",blocks[:-1])

    def test_backend(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            closed = test_bench.closed(root)
            for i,r in enumerate(closed["windows"]):
                r.update(test_bench.points(r["start_ns"],60,400 if i in (1,2,4,7) else 300))
            files,_ = x.build(closed)
            for k,v in files.items():
                (root/k).write_bytes(v)
            block = pairs.load(root)
            c = cal("SMB+two-clients+NFS8")
            report = pairs.review(c,"R1",[block])
            self.assertTrue(report["tx_shift_seen"])
            for k in ("01","10"):
                self.assertEqual(report["by_order"][k]["tx_frames_per_s"],100)
            block[1][0]["status"]="timeout"
            with self.assertRaises(ValueError):
                pairs.review(c,"R1",[block])
            (root/"tcp.jsonl").write_bytes(b"")
            with self.assertRaises(ValueError):
                pairs.load(root)


if __name__=="__main__":
    unittest.main()
