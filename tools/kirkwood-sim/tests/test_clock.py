import unittest
from core.clock import Clock, Slice


class ClockChecks(unittest.TestCase):
    def test_preempt(self):
        for locked, end_irq in ((0, 7), (6, 9), (10, 13)):
            c = Clock(trace=True)
            c.at(0, "t", lambda: c.submit("tx", "task", lambda: Slice(10, locked, lambda: None)))
            c.at(4, "i", lambda: c.submit("int", "irq", lambda: Slice(3, 3, lambda: None)))
            c.run(18)
            self.assertEqual((c.totals["idle"], c.totals["task"], c.blocked), (5,10,locked+3))
            self.assertEqual(next(r[2] for r in c.jobs if r[0]=="int"), end_irq)
            self.assertEqual(any(e["reason"]=="resume" for e in c.trace), locked < 10)

    def test_boundary_and_censor(self):
        c = Clock()
        c.at(2, "slow", lambda: c.submit("app", "task", lambda: Slice(8, 0, lambda: None)))
        c.run(5)
        self.assertEqual(c.current.used, 3)
        c.run(10)
        self.assertEqual(c.jobs, [("app",2,10,8)])
        with self.assertRaises(ValueError):
            c.at(1, "back", None)
        with self.assertRaises(ValueError):
            c.at(10.0, "float", None)

    def test_tie(self):
        for cpu_first in (True, False):
            order = []
            c = Clock(cpu_first=cpu_first)
            c.at(0, "t", lambda: c.submit("task", "task", lambda: Slice(7, 0, lambda: order.append(1))))
            c.at(7, "device", lambda: order.append(2))
            c.run(7)
            self.assertEqual(order, [1,2] if cpu_first else [2,1])
