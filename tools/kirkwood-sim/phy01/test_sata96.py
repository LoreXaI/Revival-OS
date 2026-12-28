# SPDX-License-Identifier: GPL-3.0-or-later
"""Only synthetic CRPB records, a private sysfs fixture and sealed extracts."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shlex
import struct
import subprocess
import tempfile
import unittest

from .crpb import drains
from .sata96 import HISTORY, assess


def params(root, shell):
    return subprocess.check_output(shell + [str(Path(__file__).with_name("sata96-params.sh"))],
                                   text=True, env=dict(os.environ, sys=str(root))).splitlines()


def sample():
    # The first command on port 0 uses tag 31. Response index wraps at 32.
    rows = []
    def add(t, name, **values):
        rows.append((t, 98, "edma_"+name, values))
    def batch(port, tags, idx, t):
        for i,k in enumerate(tags):
            add(t+1000*i,"reply",port=port,tag=k,ncq=1,edma_status=0x5000)
        for event, dt in (("enter",3000), ("exit",10000)):
            add(t+dt,"complete_"+event,port=port,resp_idx=idx,
                done_mask=sum(1<<x for x in tags))

    for i,(p,k) in enumerate([(0,31),(0,1),(1,1)]):
        add((i+1)*2000, "issue", port=p, tag=k, command=0x60, bytes=65536)
    batch(0,[31,1],31,1000000)
    batch(1,[1],7,1025000)
    for i in range(2):
        add(1100000+2000*i, "issue", port=i, tag=1, command=0x60, bytes=65536)
    batch(0,[1],0,2100000)
    batch(1,[1],8,2125000)
    return dict(records=len(rows), reason=1, lost=0, mask=16, capacity=128, abi=1), rows


def witness(decoder):
    """Two consistent partitions with different responses per IRQ."""
    _, rows = sample()
    raw = struct.pack("<8I4Q", 0x31305950,1,16,0,128,len(rows),0,1,0,4000000,3000000,1)
    ids = dict(edma_issue=20, edma_reply=21, edma_complete_enter=22, edma_complete_exit=23)
    for ns,pid,name,x in rows:
        number = ids[name]
        tag,*fields = decoder["SCHEMA"][f"5.{number}"]
        if tag != name:
            raise ValueError("schema")
        raw += struct.pack("<QIHH12I",ns,pid,5,number,
                           *[x.get(f,0) for f in fields], *([0]*(12-len(fields))))
    info, decoded = decoder["decode"](raw,16,0)
    return dict(synthetic=True, capture_sha256=info["sha256"],
                ports=[0,1,0,1], replies_per_drain=[2,1,1,1],
                possible_partitions=[[[0,1],[0],[1]],[[0],[1],[0,1]]],
                possible_irq_counts=[[3,1,1],[2,1,2]],
                observed=drains(info,decoded,(0,1)))


class SATA(unittest.TestCase):
    def test_passive(self):
        shell = shlex.split(os.environ.get("PHY01_FIXTURE_SHELL","/bin/sh"))
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)/"module/sata_mv/parameters"
            r.mkdir(parents=True)
            a,b,c = (r/k for k in ("irq_coalescing_io_count","irq_coalescing_usecs","msi"))
            a.write_text("0\n")
            b.write_text("50\n")
            self.assertEqual(params(td,shell),["sata_mv irq_coalescing_io_count 0 read",
                "sata_mv irq_coalescing_usecs 50 read","sata_mv msi null unavailable"])
            for v in ("1\n2\n","1\n0","01\n","-0\n","2147483648\n","bad\n","1",""):
                c.write_text(v)
                self.assertIn("msi null",params(td,shell)[2])
            c.write_text("0\n")
            self.assertEqual(params(td,shell)[2],"sata_mv msi 0 read")

    def test_sensitivity(self):
        data = json.loads((HISTORY/"sata-v1/deltas.json").read_bytes())
        result = assess(data)
        self.assertEqual(result,json.loads((HISTORY/"sata-v1/comparison.json").read_bytes()))
        self.assertEqual([x["difference"] for x in result["intervals"]],[3,0,0,4,-6,4,-1,4])
        saved = {(x["pair_gap_us"],x["profile"]):x["saved_vs_synthetic_A"]
                 for x in result["synthetic"]}
        self.assertEqual([saved[(g,"B")] for g in (None,25,50)], [0,14494,0])
        self.assertEqual([saved[(75,p)] for p in "ABCDE"],[0,0,14494,14494,14494])
        data["storage_irq_deltas"][0] += 1
        with self.assertRaises(ValueError):
            assess(data)

    def test_bounds(self):
        result = drains(*sample(),(0,1))
        self.assertEqual(result["normal_nonempty_handler_bounds"],[2,4])
        self.assertEqual(result["ports"]["0"]["replies_per_drain"], {2:1,1:1})
        self.assertEqual(result["adjacent_cross"]["0->1"]["le_us"]["50"],2)
        self.assertEqual(result["issued_to_seen"]["n"],5)
        self.assertIsNone(result["replies_per_irq"])
        self.assertIsNone(result["physical_pair_gap_ns"])
        self.assertIsNone(result["fixed_cost_ns"])

    def test_reject(self):
        h,rows = sample()
        for bad in (dict(lost=1), dict(reason=2), dict(capacity=len(rows)),dict(mask=1)):
            with self.assertRaises(ValueError):
                drains(h|bad,rows,(0,1))
        for i,bad in ((1,dict(tag=31)),(3,dict(port=2)),(3,dict(ncq=0)),
                      (5,dict(done_mask=2)),(6,dict(resp_idx=1)),(-2,dict(resp_idx=9))):
            trial=deepcopy(rows)
            trial[i][3].update(bad)
            with self.assertRaises(ValueError):
                drains(h,trial,(0,1))
        with self.assertRaises(ValueError):
            drains(h|dict(records=len(rows)-1),rows[:-1],(0,1))

    def test_censor(self):
        h,rows = sample()
        report=drains(h|dict(records=len(rows)-4),rows[1:-3],(0,1))
        self.assertEqual((report["left_open"],report["right_open"]),(1,1))


if __name__ == "__main__":
    import sys
    path = Path(sys.argv[1])
    for name,pin in (("reduce.py","64b0804d58d415b29f77401183de138a5ffcea6075527351b5d16768cbab9f16"),
                     ("s5.json","fb913dc1c18dcdc7a56ea47d31aedf9b57b63d0d29671190659d44843674a8a5")):
        if sha256((path/name).read_bytes()).hexdigest()!=pin:
            raise ValueError(name)
    print(json.dumps(witness(runpy.run_path(str(path/"reduce.py"))),indent=2,sort_keys=True))
