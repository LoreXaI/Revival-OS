"""Small independent checks. No access to reserved episodes."""
import unittest
from .campaign import Lab, replay, workload, ARMS
from .lifetime import recycling
from ml02.measure import execute


class Model(unittest.TestCase):
    def test_control(self):
        for i in range(6):
            case = workload(i, 2, {})
            case.update(mmio=0,tail=0)
            actual = replay(case,"c2","batch")
            original = execute(case,mask=case["mask"])
            self.assertEqual(original,{k:actual[k] for k in original})

    def test_ownership_before_timer(self):
        for visibility in ("early","batch"):
            lab = Lab(arm="c2",visibility=visibility)
            lab.external("rx",50)
            self.assertEqual(lab.mac.rx,50 if visibility=="early" else 0)
            self.assertFalse(lab.mac.line)
            lab.clock.run(250000)
            self.assertEqual(lab.mac.rx,50)
            self.assertTrue(lab.mac.raw_rx)

    def test_overflow(self):
        for visibility in ("early","batch"):
            lab = Lab(arm="c2",visibility=visibility)
            lab.run([(0,"rx",120),(1,"rx",20)],2000000)
            self.assertEqual(lab.stats["drops"],12)
            self.assertEqual(lab.stats["rx_processed"],128)
            self.assertEqual(lab.status,"error")

    def test_tx_charges(self):
        case = workload(1,1,{})
        case.update(events=[(0,"tx",63)],tx_bytes=63*1024,rx_bytes=0)
        a,b = (replay(case,arm,"early") for arm in ("c2","turn32"))
        self.assertEqual(a["operations"]["tx_calls"],4)
        self.assertEqual(b["operations"]["tx_calls"],2)
        self.assertLess(b["cpu_ns"],a["cpu_ns"])
        self.assertGreater(b["operations"]["lock_span_ns"],a["operations"]["lock_span_ns"])
        self.assertEqual(b["operations"]["tx_block_peak"],32)

    def test_release(self):
        events = [(1,"receive",16),(2,"failure",1),(4,"publish",16)]
        self.assertEqual(recycling(events,3,7)["reused"],7)
        self.assertEqual(recycling(events,4,32)["reused"],0)
        self.assertEqual(recycling(events,0,0)["fresh"],16)
        self.assertEqual(recycling(events,0,0)["failed"],1)
        with self.assertRaises(ValueError):
            recycling(list(reversed(events)),0,1)

    def test_fault_preserved(self):
        case = workload(4,0,{})
        for arm in ARMS:
            row = replay(case,arm,"early")
            self.assertEqual(row["alloc_errors"],1)
            self.assertFalse(row["oom_end"])
            self.assertFalse(any(row["unmet"].values()))

    def test_deterministic_design(self):
        streams = {tuple(workload(i,j,{})["events"]) for i in range(8) for j in range(50)}
        self.assertEqual(len(streams),400)
        self.assertEqual(len(ARMS),10)
