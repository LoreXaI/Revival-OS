"""Small synthetic causal tests, without a campaign or training data."""
import unittest

if __package__:
    from .engine import BASE, GRID, Experiment
    from .online import MS, Selector
else:
    from engine import BASE, GRID, Experiment
    from online import MS, Selector


TX = (128,64,64)
REFILL = (64,64,128)


def row(end, *, tx=64, rx=0, debt=0, more=True, flag=True, **fault):
    state = dict(holes=debt, work_tx=flag, oom=fault.pop("oom",False))
    delta = dict(tx=tx, rx=rx, refill=rx, returned=64 if more else rx,
                 alloc_errors=0, map_errors=0, stalled=0, drops=0)
    delta.update(fault)
    return dict(time_ns=end-1, end_ns=end, state=state, delta=delta)


class OnlineTests(unittest.TestCase):
    def test_future_and_in_flight_are_never_read(self):
        for mode in ("window","callback"):
            policy = Selector(mode)
            history = [row(100), {"end_ns":2*MS}, {"end_ns":None}]
            self.assertEqual(policy(history,MS,BASE),BASE)
            self.assertEqual(policy.observed,1)
            history[1] = row(2*MS)
            self.assertEqual(policy(history,2*MS,BASE),TX)
            self.assertEqual(policy(history,2*MS,TX),TX)
            self.assertEqual((policy.observed,policy.checks,policy.changes),(2,2,1))

    def test_minimum_dwell_and_debounce(self):
        sel = Selector("callback")
        history, credits = [], BASE
        for t, pressure, wanted in [(1,True,BASE), (2,False,BASE), (3,True,BASE),
                                   (4,True,TX), (5,False,TX), (6,False,TX), (7,False,BASE)]:
            history.append(row(t,tx=64 if pressure else 3,more=pressure))
            credits = sel(history,t,credits)
            self.assertEqual(credits,wanted)
        self.assertEqual((sel.checks,sel.changes),(7,2))

    def test_one_ms_boundaries_and_empty_intervals(self):
        sel = Selector("window")
        history = [row(1),row(MS)]
        self.assertEqual(sel(history,MS-1,BASE),BASE)
        self.assertEqual(sel.checks,0)
        self.assertEqual(sel(history,MS,BASE),BASE)
        self.assertEqual(sel.last.count,2)
        self.assertEqual(sel(history,4*MS,BASE),BASE)
        self.assertEqual(sel.checks,1)
        history.append(row(4*MS+1))
        self.assertEqual(sel(history,5*MS,BASE),BASE)  # gap breaks previous vote
        history.append(row(6*MS))
        self.assertEqual(sel(history,6*MS,BASE),TX)
        for t in (7,8,9):
            history.append(row(t*MS,tx=3,more=False))
            self.assertEqual(sel(history,t*MS,TX),TX if t<9 else BASE)

    def test_refill_debt_and_low_watermark(self):
        sel = Selector("callback")
        history, credits = [], BASE
        for t,debt in enumerate((16,16,1,1,1,0,0),1):
            history.append(row(t,tx=0,rx=64,debt=debt))
            credits = sel(history,t,credits)
            self.assertEqual(credits,REFILL if 2 <= t < 7 else BASE)
        self.assertEqual(sel.last.debt,0)

    def test_rx_cap_requires_saturated_tx_and_light_rx(self):
        for rx, flag, expected in ((8,True,(128,32,64)), (32,True,TX),
                                   (0,True,TX), (8,False,TX)):
            sel = Selector("callback")
            history = [row(1),row(2)]
            credits = sel(history,2,BASE)
            for t in (3,4,5):
                history.append(row(t,tx=128,rx=rx,flag=flag))
                credits = sel(history,t,credits)
            self.assertEqual(credits,expected)
            self.assertIn(credits,GRID)

    def test_fault_overrides_dwell_and_pending_window(self):
        for mode in ("callback","window"):
            for name in ("oom","alloc_errors","map_errors","drops","stalled"):
                sel = Selector(mode)
                history = [row(MS),row(2*MS)]
                self.assertEqual(sel(history,2*MS,BASE),TX)
                history.append(row(2*MS+10,**{name:1}))
                self.assertEqual(sel(history,2*MS+10,TX),BASE)
                self.assertEqual((sel.fallbacks,sel.changes),(1,2))
                self.assertIsNone(sel.last)
                self.assertEqual(sel(history,3*MS,BASE),BASE)
                self.assertEqual(sel.fallbacks,1)

    def test_observations_and_guards(self):
        with self.assertRaises(ValueError):
            Selector("offline")
        sel = Selector("window")
        history = [row(2,tx=4,rx=8),row(12,tx=64,rx=10)]
        self.assertEqual(sel(history,MS,BASE),BASE)
        s = sel.last
        self.assertEqual((s.tx,s.rx,s.refill,s.elapsed_ns),(68,18,18,2))
        self.assertEqual((s.variation_tx,s.variation_rx),(60,2))
        self.assertEqual((s.repolls,s.tx_pressure),(2,1))
        with self.assertRaises(ValueError):
            sel(history,100,BASE)
        with self.assertRaises(ValueError):
            sel([],MS,BASE)

    def test_single_synthetic_burst_through_engine(self):
        for mode in ("callback","window"):
            policy = Selector(mode)
            m = Experiment(selector=policy).run([(0,"tx",384)],MS)
            self.assertEqual(m.status,"success")
            self.assertEqual(m.stats["tx_descriptors"],384)
            self.assertEqual(m.used[:2],[BASE,BASE])
            self.assertEqual(m.used[2],TX if mode=="callback" else BASE)
            self.assertEqual(policy.observed,len(m.used)-1)
            self.assertTrue(all(c in GRID for c in m.used))


if __name__=="__main__":
    unittest.main()
