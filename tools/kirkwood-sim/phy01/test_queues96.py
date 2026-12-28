# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .queues96 import UNITS, buddy, queue


class PassiveInventory(unittest.TestCase):
    def test_orders(self):
        a,b=buddy(["Node 0, zone      DMA  2  0  3    ","Node 0, zone Normal 0 0 0"])
        self.assertEqual(a["listed_free_KiB"],56)
        self.assertEqual(a["largest_listed_free_block_KiB"],16)
        self.assertIsNone(b["largest_listed_free_block_KiB"])
        self.assertIsNone(buddy(None))

    def test_failures(self):
        for rows in ([],["Node 3, zone DMA 1"]*2,["Node 1, zone Normal 0","Node 1, zone DMA 1 4"],
                     ["Node 1, zone DMA -1 4"]):
            with self.assertRaises(ValueError):
                buddy(rows)

    def test_unknown(self):
        x=dict.fromkeys(UNITS)
        self.assertEqual(len(x),14)
        x.update(nomerges="0",scheduler="[mq-deadline] none",dma_alignment="511")
        self.assertEqual(queue(x)["nomerges"],0)
        self.assertIsNone(queue(x)["queue_depth"])
        self.assertEqual(queue(x)["dma_alignment"],511)
        del x["max_segments"]
        with self.assertRaises(ValueError):
            queue(x)

    def test_inventory(self):
        import json
        from .queues96 import inventory
        q = dict.fromkeys(UNITS)
        data = dict(script_sha256="d08cd0a90190339fa4ab1ca24f82410e1993d8ae2dfba5d2b703b22618a15c11",
                    fields={"sync_action": "idle"}, primary_only=True, rc=0, begin_ns=1,
                    end_ns=3001, queue=dict(md=q, member0=q, member1=q))
        encode = lambda: json.dumps(data).encode()
        self.assertIsNone(inventory(encode())["buddy"])
        self.assertIsNone(inventory(encode())["queue"]["md"]["queue_depth"])
        data["primary_only"] = False
        with self.assertRaises(ValueError):
            inventory(encode())
        data["primary_only"] = True
        del data["queue"]["member1"]
        with self.assertRaises(ValueError):
            inventory(encode())


class Archive(unittest.TestCase):
    def test_return_without_check(self):
        import json
        from .reevaluate import ROOT
        if not (ROOT/"queues.json").exists():
            self.skipTest("separate documentation checkout")
        intake = json.loads((ROOT/"queues.json").read_bytes())
        release = json.loads((ROOT/"budget-veto.json").read_bytes())
        self.assertEqual(intake["queue"]["member0"], intake["queue"]["member1"])
        self.assertEqual({k for k,v in intake["queue"]["md"].items() if v is None},
                         {"nr_requests", "scheduler", "queue_depth"})
        for key in ("start-veto", "budget-veto"):
            veto = json.loads((ROOT/f"{key}.json").read_bytes())
            self.assertFalse(veto["check_started"])
            self.assertTrue(veto["later_cleanup_verified"])
            self.assertEqual(veto["result"], "unverified")
            self.assertEqual(veto["passive_return"]["sync_action"], "idle")
        for sample in (intake["buddy"], release["buddy_at_cleanup"]):
            self.assertEqual(len(sample), 1)
            raw = sample[0]
            line = "Node 0, zone Normal " + " ".join(map(str, raw["free_blocks"]))
            self.assertEqual(sample, buddy([line]))
