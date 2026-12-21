import unittest
from eth06.f0_ticks import row


def sample():
    return dict(cpu_ticks=[1, 2, 5, 6, 7, 1, 3, 0], worker_ticks=5, busy_ticks=12,
                external_estimate_ticks=7, tracked_nonworker_ticks=9,
                unexplained_estimate_ticks=-2, nonworker_includes_observer=True,
                survivors={'worker':dict(user=1, system=4),
                           'observer':dict(user=0, system=1),
                           'other':dict(user=3, system=5, cutime=900, cstime=55)})


class Ticks(unittest.TestCase):
    def test_signed(self):
        r = row(sample())
        self.assertEqual((r['residual'], r['residual_user_nice'], r['residual_system']), (-2,-1,-5))

    def test_ignore_children(self):
        r = sample()
        r['survivors']['other']['cutime'] = 1
        self.assertEqual(row(r), row(sample()))

    def test_inconsistent(self):
        for key in ('worker_ticks', 'busy_ticks', 'tracked_nonworker_ticks', 'nonworker_includes_observer'):
            with self.assertRaises(ValueError):
                row(dict(sample(), **{key:0}))


class Health(unittest.TestCase):
    def test_partial(self):
        from eth06.f0_health import overlap
        self.assertEqual(overlap([(-4,1),(3,7),(8,9)],0,5), 3)
        with self.assertRaises(ValueError):
            overlap([(1,4),(3,7)],0,5)

    def test_short(self):
        from eth06.f0_health import measures, S
        with self.assertRaises(ValueError):
            measures(dict(elapsed_ns=5*S-1, gap45_ns=[5,8], health_rpc_ns=[[-6*S,6*S]]))
