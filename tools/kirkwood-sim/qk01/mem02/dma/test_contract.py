# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic schema tests, no hardware data or access."""
from collections import defaultdict
import unittest

from mem02.dma import contract as c


def mock(step, seq):
    mode,op,size,n = c.command(step["command"])
    hw = n if mode!="cpu" else 0
    maps = hw*(2 if op=="copy" else 4)
    start = seq*1_000_000
    return dict(schema="xor-lab-v1",seq=seq,sealed=False,error=0,held=False,verified=True,
                mode=mode,channel=c.PROVIDERS[mode][0],owner=c.PROVIDERS[mode][1],
                op=op,size_B=size,reps=n,logical_B=n*size,issued=hw,callbacks=hw,
                completed=n,maps=maps,unmaps=maps,checked=n,start_ns=start,end_ns=start+500_000,
                writer_ns=0 if hw else 10_000_000,nvcsw=0,nivcsw=0,
                map_ns=hw,prep_ns=hw,submit_to_cb_ns=hw,unmap_ns=hw)


def batch(p):
    return dict(schema="mem02-dma-batch-v1",purpose=p["purpose"],plan_sha256=c.check_plan(p),
                source_kind="synthetic",profile="X0D",probe_source_sha256=c.PROBE,
                kernel_notes_sha256=None,module_sha256=None,evidence_sha256=None,
                fit_allowed=False,previous_seq=0,previous_end_ns=0,
                rows=[mock(step,i) for i,step in enumerate(p["steps"],1)])


class Contract(unittest.TestCase):
    def test_positions(self):
        p = c.plan()
        self.assertEqual(len(p["steps"]),162)
        places = defaultdict(set)
        for i,s in enumerate(p["steps"]):
            mode,op,n,count = c.command(s["command"])
            self.assertEqual(count,min(4096,64*c.MIB//n))
            places[mode,op,n].add(i%3)
        self.assertEqual(len(places),54)
        self.assertTrue(all(v=={0,1,2} for v in places.values()))

    def test_matrix(self):
        p = c.plan()
        result = c.validate(batch(p),p)
        self.assertFalse(result["fit_allowed"])
        self.assertEqual(result["source_kind"],"synthetic")
        self.assertIsNone(result["contract"]["autonomous_dma_ns"])
        cpu,dma = result["samples"][:2]
        self.assertIsNone(cpu["dma_phases_ns"])
        self.assertGreater(cpu["writer_ns"],cpu["wall_ns"])
        self.assertEqual(dma["writer_ns"],0)
        self.assertEqual(dma["dma_residual_ns"]+sum(dma["dma_phases_ns"].values()),dma["wall_ns"])
        for sample in result["samples"]:
            self.assertEqual(sample["logical_inputs_B"], sample["logical_B"] *
                             (1 if sample["op"]=="copy" else 3))

    def test_pilot(self):
        p = dict(schema="mem02-dma-plan-v1",purpose="pilot",
                 steps=[dict(id="p1", rotation=None, command="dma1 xor3 256 1")])
        b = batch(p)
        self.assertEqual(c.validate(b,p)["purpose"],"pilot")
        with self.assertRaises(ValueError):
            c.validate(b,c.plan())
        with self.assertRaises(ValueError):
            c.check_plan(dict(p,purpose="matrix"))

    def test_explicit_and_partial(self):
        p = c.plan()
        b = batch(p)
        p["steps"].reverse()
        self.assertRaises(ValueError,c.validate,b,p)
        c.validate(batch(p),p)
        p["steps"].pop()
        self.assertRaises(ValueError,c.check_plan,p)
        p = c.plan()
        p["steps"][0]["command"]="cpu copy 128 16"
        self.assertRaises(ValueError,c.check_plan,p)
        p["steps"][0]["command"]="dma0 copy 128 4096"
        self.assertRaises(ValueError,c.check_plan,p)

    def test_counts_and_held(self):
        s = c.plan()["steps"][1]
        r = mock(s,2)
        for change in (dict(held=True),dict(sealed=True),dict(error=-110),dict(verified=1),
                       dict(issued=0),dict(callbacks=4095),dict(checked=0),dict(maps=4096),
                       dict(unmaps=0),dict(seq=True),dict(owner="none"),dict(channel="dma1chan0"),
                       dict(writer_ns=-1),dict(logical_B=1024),dict(map_ns=500000),dict(extra=0),
                       dict(submit_to_cb_ns=0),dict(end_ns=10**10+r["start_ns"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                c.validate_row(r|change,s["command"],2,0)
        self.assertRaises(ValueError,c.validate_row,r,s["command"],2,r["start_ns"])
        self.assertRaises(ValueError,c.validate_row,r,s["command"],1,0)

    def test_cpu_versus_dma(self):
        s = c.plan()["steps"][0]
        self.assertRaises(ValueError,c.validate_row,dict(mock(s,1),map_ns=1),s["command"],1,0)
        for text in ("libc copy 128 1","dma1 copy 262144 257","cpu xor3 128 4097",
                     "dma0 copy 1500 1","cpu copy 0128 1","cpu copy 128 01",
                     "dma1 copy 128 1 1","dma0 xor3 128 1\n"):
            self.assertRaises(ValueError,c.command,text)

    def test_scope_and_order(self):
        p = c.plan()
        b = batch(p)
        for patch in (dict(fit_allowed=True),dict(probe_source_sha256=None),dict(profile="H3"),
                      dict(source_kind="physical"),dict(previous_seq=2),dict(previous_end_ns=1),
                      dict(rows=b["rows"][:-1]),dict(module_sha256="0"*64)):
            self.assertRaises(ValueError,c.validate,b|patch,p)
        b["rows"][3]["seq"]+=1
        self.assertRaises(ValueError,c.validate,b,p)

    def test_after_pilot(self):
        p = c.plan()
        b = batch(p)
        b.update(previous_seq=5, previous_end_ns=5_500_000,
                 rows=[mock(s,i) for i,s in enumerate(p["steps"],6)])
        self.assertEqual(c.validate(b,p)["samples"][0]["seq"],6)


if __name__=="__main__":
    unittest.main()
