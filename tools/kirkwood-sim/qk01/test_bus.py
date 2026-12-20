# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
if __package__:
    from .ram import coactivity as c
else:
    from ram import coactivity as c


def job(name, a, b):
    return dict(work=name, start_ns=a, end_ns=b, cpu_ns=None, cpu_scope="unavailable", useful_B=8)


def trial(i, *runs):
    return dict(id=str(i), verified=True, runs=runs)


class TestConcurrency(unittest.TestCase):
    def test_symmetric_and_unmeasured(self):
        a,b,d = job("A",0,10), job("B",2,6), job("D",5,15)
        self.assertEqual(c.common(a,b,d), dict(overlap_ns=1, coverage=[.1,.25,.1]))
        self.assertEqual(c.common(a, job("C",10,20))["overlap_ns"], 0)
        self.assertIsNone(c.compare([a],[a])["cpu_ns_per_B"])
        with self.assertRaises(ValueError):
            c.common(b,job("D",1,1))
        with self.assertRaises(ValueError):
            c.compare([a],[dict(a,useful_B=16)])

    def test_denominators(self):
        a,b = job("A",0,10), job("B",0,15)
        data = dict(schema="bus-pairs-v1", source_kind="physical", fit_allowed=False,
                    controls=[trial(1,a), trial(2,b)],
                    concurrent=[trial(3,a,dict(b,end_ns=30)), trial(4,a,job("B",10,40))])
        group = c.reduce(data)["concurrent"][0]
        self.assertEqual(group["n_overlap"], 1)
        self.assertEqual(len(group["overlaps"]), 2)
        self.assertEqual(group["comparisons"]["B"]["wall_ms"]["ratio"],2)
        for t in (trial(1,a,b), trial(5,a,a), trial(5,a,job("C",1,5)), dict(trial(6,a,b),verified=False)):
            with self.assertRaises(ValueError):
                c.reduce(dict(data,concurrent=[t]))


    def test_post_tx(self):
        tx, b = job("tx-chip",0,10), job("copy",5,15)

        def observed(i,*runs):
            return dict(trial(i,*runs),after_tx_ns=7,after_tx_cpu_ns=5)

        data = dict(schema="bus-pairs-v1", source_kind="physical", fit_allowed=False,
                    controls=[observed(1,tx),trial(2,b)],
                    concurrent=[observed(3,tx,b), observed(4,tx,job("copy",2,9))])
        first, second = c.reduce(data)["concurrent"][0]["overlaps"]
        self.assertEqual(first["after_tx"]["copy"]["overlap_ns"],5)
        self.assertFalse(first["within_tx"])
        self.assertTrue(second["within_tx"])
        with self.assertRaises(ValueError):
            c.reduce(dict(data,concurrent=[trial(5,tx,b)]))

    def test_partial_and_complete_copy(self):
        tx = dict(job("tx-chip",0,10),cpu_scope="thread",cpu_ns=5)
        b = dict(job("copy",5,15),cpu_scope="process",cpu_ns=8)
        self.assertEqual(c.copy_cpu_window(tx,b), dict(consistent=True,lower_ns=3,upper_ns=5))
        self.assertEqual(c.copy_cpu_window(tx,dict(b,cpu_ns=4,end_ns=10)),
                         dict(consistent=True,lower_ns=4,upper_ns=4))
        self.assertEqual(c.copy_cpu_window(tx,dict(b,end_ns=10)),dict(consistent=False))
