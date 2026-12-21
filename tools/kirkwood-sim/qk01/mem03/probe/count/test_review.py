# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic accounting only. These rows are not observations."""
import unittest
from mem03.probe.count.review import reduced, review


def fixture():
    rows = []
    for i, step in enumerate(reduced()["cases"], 1):
        m, op, size, n, _, _, q = step["command"].split()
        size, n, q = map(int,(size,n,q))
        d = int(m == "dma0")
        maps = n*d*(2 if op=="copy" else 4)
        bins = [0]*9
        bins[q] = d*n//q
        rows.append(dict(schema="xor-lab-v3-count",seq=i,sealed=False,error=0,
            held=False,verified=True,mode=m,channel="dma0chan0" if d else "none",
            owner="f1060800.xor" if d else "none",op=op,size_B=size,reps=n,
            logical_B=n*size,src_offset=0,dst_offset=0,pattern="reuse8",slots=8,
            stride_B=size+192,mapped_B=maps*(size+192),depth=q,issued=d*n,
            callbacks=d*n,completed=n,maps=maps,unmaps=maps,checked=n,waves=d*n//q,
            peak_pending_at_return=d*q,early_waves=0,start_ns=i*2000000,
            end_ns=i*2000000+1000000,writer_ns=0,nvcsw=1,nivcsw=0,
            map_ns=d*100000,prep_ns=d*100000,submit_ns=d*100000,
            drain_ns=d*500000,unmap_ns=d*100000,
            submit_to_cb_ns=d*(500000 if q==1 else 1200000),
            qd2_pending_ns=400000 if q==2 else 0,pending_at_last_return=bins))
    return rows


class TestReview(unittest.TestCase):
    def test_matched(self):
        rows = fixture()
        self.assertEqual(review(rows[:12])["comparisons"], [])
        result = review(rows)
        self.assertEqual(len(result["comparisons"]),12)
        self.assertEqual([x["pending_replicas"] for x in result["summary"]],[3]*4)
        self.assertIsNone(result["physical_parallelism"])

    def test_no_depth(self):
        rows = fixture()
        for row in rows:
            if row["depth"]==2:
                row.update(peak_pending_at_return=1, qd2_pending_ns=0,
                           pending_at_last_return=[0,row["waves"]]+[0]*7,
                           submit_to_cb_ns=500000)
        self.assertEqual([x["pending_replicas"] for x in review(rows)["summary"]],[0]*4)

    def test_integrity(self):
        for k,bad in (("seq",3),("sealed",True),("held",True),("verified",False),
                      ("callbacks",0),("completed",True),("depth",1),
                      ("pending_at_last_return",[1]*9),("qd2_pending_ns",0),
                      ("early_waves",1),("map_ns",9999999),("submit_to_cb_ns",2000001),
                      ("channel","dma1chan0"),("owner","none"),("slots",1)):
            rows = fixture()
            target = next(r for r in rows[12:] if r["depth"]==2)
            target[k]=bad
            with self.subTest(k=k), self.assertRaises(ValueError):
                review(rows)
        with self.assertRaises(ValueError):
            review(fixture()[:-1])
