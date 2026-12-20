# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of design and numerical accounting for MEM-02."""
from collections import Counter
import json
from pathlib import Path
import unittest

from mem02 import alignment, sensitivity, words
from mem02.plan import SIZES, OFFSETS, plan


class Memory(unittest.TestCase):
    def test_design(self):
        for size in SIZES:
            blocks=[]
            for rep in range(1,5):
                block=[tuple(map(int,r["argv"][2:4])) for r in plan()["steps"]
                       if int(r["argv"][1])==size and int(r["argv"][4])==rep]
                self.assertEqual(set(block),set(OFFSETS))
                blocks.append(block)
            for column in zip(*blocks,strict=True):
                self.assertEqual(set(column),set(OFFSETS))
            counts=Counter((x,y) for b in blocks for x,y in zip(b,b[1:]))
            self.assertEqual(len(counts),12)
            self.assertEqual(set(counts.values()),{1})
        self.assertEqual(len(set(words.PAIRS)),25)
        grid=words.plan()["steps"]
        self.assertEqual([x["argv"][2:4] for x in grid[:25]],
                         [y["argv"][2:4] for y in grid[25:][::-1]])

    def test_slots(self):
        self.assertEqual([sensitivity.full_slots(n) for n in sensitivity.RESPONSES],[67]*6+[7])
        n=2*sensitivity.BATCH-144
        self.assertEqual(sensitivity.full_slots(n-1),0)
        self.assertEqual(sensitivity.full_slots(n),1)
        self.assertEqual(sensitivity.full_slots(n+1),1)

    def test_roundtrip(self):
        from mem02 import cost
        for schema, factory in {**cost.PLANS, **{k:v[0] for k,v in alignment.DESIGNS.items()}}.items():
            volume=len(factory()["steps"])
            payload=dict(schema=schema,source_kind="physical",fit_allowed=False,
                         fields=list(alignment.FIELDS),
                         samples=[[10*i,10,5+i,0,0,0,0] for i in range(volume)])
            reducer = cost if schema in cost.PLANS else alignment
            self.assertEqual(payload, reducer.compact(reducer.unpack(payload),schema))
            table=cost.CopyTable(payload)
            with self.assertRaises(KeyError):
                table.cost("reuse",1500,0,0)
            for bad in (dict(payload,fit_allowed=True),dict(payload,samples=[]),
                        dict(payload,samples=payload["samples"][:-1]),
                        dict(payload,samples=[*payload["samples"],payload["samples"][-1]]),
                        dict(payload,source_kind="scenario"),dict(payload,other=1)):
                with self.assertRaises(ValueError):
                    cost.CopyTable(bad)
            for k,value in enumerate((0,0,0,True,1,-1,0.5)):
                records=payload["samples"]
                before=records[1][k]
                records[1][k]=value
                with self.assertRaises(ValueError):
                    cost.CopyTable(payload)
                records[1][k]=before

    def test_paired_line_cost(self):
        from mem02 import cost, lines
        data=dict(schema=cost.SCHEMA,source_kind="physical",fit_allowed=False,
                  fields=list(alignment.FIELDS),samples=[])
        for i,step in enumerate(lines.plan()["steps"]):
            op,n,s,d,r=step["argv"]
            n=int(n)
            count=(8*1024**2+n-1)//n
            cpu=(10+(n if d=="1" else 0)+int(r)+int(op=="reuse"))*count
            data["samples"].append([i*10**8,10**8,cpu,0,0,0,0])
        t=cost.CopyTable(data)
        self.assertEqual(t.cost("reuse",4096,0,0),[12,13])
        self.assertEqual(t.cost("copy",4096,0,0),[11,12])
        self.assertEqual(t.incremental("copy",128,4096,0,1),[1,1])
        self.assertEqual(t.incremental("copy",128,4096,1,0),[0,0])
        self.assertEqual(len(cost.report(t)),2)

    def test_prologue_suffix(self):
        from mem02 import prologue
        steps=prologue.plan()["steps"]
        self.assertEqual(len(steps),48)
        for a,b in zip(steps[::2],steps[1::2]):
            self.assertEqual(a["argv"][0],b["argv"][0])
            arms=sorted([tuple(map(int,t["argv"][1:])) for t in (a,b)])
            (m,x,y,r),(n,s,d,t)=arms
            self.assertEqual((r,x,y), (t,s+n-m,d+n-m))
            self.assertEqual(n-m,(-d)%4)
            self.assertEqual((n+63)//64, (m+63)//64)

    def test_isolated_scope(self):
        from mem02.observe.check import validate
        full=b"marvell,8388688,0,69,69,8388752,8388704,122880,8388688,8388688,122912,25,24,67,0\n"
        tail=b"marvell,1048656,0,9,9,1048720,1048672,122880,1048656,1048656,122912,25,0,7,0\n"
        trace=full*6 + tail
        records,normal=validate(trace)
        self.assertEqual(records[0]["payload_mod64"],41)
        self.assertEqual(sum(r["full"] for r in records),409)
        self.assertEqual(normal.count(b","),70)
        for bad in (trace[:-1],trace+tail,full*7,trace.replace(b",7,0",b",7,1"),
                    trace.replace(b",25,",b",65,"),trace.replace(b",67,",b",68,")):
            with self.assertRaises(ValueError):
                validate(bad)

    def test_net_orders(self):
        from mem02.netplan import plan, ARMS
        offsets=[8,16,24,32,40,48,56]
        steps=plan(offsets)["steps"]
        self.assertEqual(len(steps),27)
        full=steps[9:]
        orders=[]
        for i in range(6):
            triad=full[i*3:i*3+3]
            self.assertTrue(all(r["argv"][1:]==["full",str(offsets[i])] for r in triad))
            order=tuple(r["argv"][0] for r in triad)
            self.assertEqual(set(order),set(ARMS))
            orders.append(order)
        self.assertEqual(len(set(orders)),6)
        with self.assertRaises(ValueError):
            plan([64]*7)
