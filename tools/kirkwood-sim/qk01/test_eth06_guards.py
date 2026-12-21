from pathlib import Path
import unittest
from eth06.guard_audit import bounds, outside, quiet_interval, load, TAIL


class GuardAudit(unittest.TestCase):
    def test_signed_contrasts(self):
        self.assertEqual(bounds(.1,.2,.4),[.25,.5])
        self.assertEqual(bounds(-.2,-.1,-.4),[.25,.5])
        self.assertIsNone(bounds(.1,.2,-.4))
        self.assertIsNone(bounds(.1,.2,.01))

    def test_constant_pending(self):
        self.assertIsNone(bounds(.1,.2,0))
        self.assertEqual(bounds(-.1,.2,0),[0,1])

    def test_rounding(self):
        row=dict(busy=65,idle=31,iowait=4,steal=0,worker_system=10,worker_user=5,outside=50)
        self.assertEqual(outside(row,1),[43/108,57/92])
        row['outside']=65
        with self.assertRaises(ValueError):
            outside(row,1)

    def test_tail_crossing_is_not_full_work(self):
        q=load(Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/eth06/guard-v1/quiet-tail.json',TAIL)
        result=quiet_interval(q)
        self.assertEqual(result['total_ticks'],300)
        self.assertEqual(result['busy_ticks'],125)
        health=result['guards']['health']
        self.assertEqual(health['complete'],0)
        self.assertEqual(health['crossings'],[1,0])
        self.assertTrue(health['credit_above_pending'])
        self.assertIsNone(health['cost_per_call'])
        self.assertLess(health['host_pending_fraction'][1],.14)
        self.assertGreater(health['child_credit_fraction'][0],.25)
        self.assertFalse(result['guards']['irq']['credit_above_pending'])
