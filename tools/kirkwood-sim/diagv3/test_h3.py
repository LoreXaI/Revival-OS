import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .timing import NetRx, dist, poll_stats
from .observations import ORDINARY, update_idle, post_read


class Timing(unittest.TestCase):
    def test_clipping(self):
        net = NetRx([(1, 3), (3, 5), (10, 20)])
        self.assertEqual([net.wait(x) for x in (0, 1, 3, 5, 6, 10, 20)], [0, 4, 2, 0, 0, 10, 0])
        x = net.coverage([3, 5, 11, 12])
        self.assertEqual(x['net_rx_ns'], 4)
        self.assertEqual(x['uniform_mean_wait_ns'], round((2+18)/9, 3))
        self.assertEqual(net.coverage([0, 1])['net_rx_ns'], 0)
        self.assertEqual(NetRx([]).coverage([1, 2])['uniform_mean_wait_ns'], 0)
        with self.assertRaises(ValueError):
            NetRx([(1, 5), (4, 8)])
        with self.assertRaises(ValueError):
            net.coverage([1, 1])

    def test_strict_gap(self):
        x = NetRx([(1, 4_000_004)]).coverage([0, 2_000_000, 4_000_001])
        self.assertEqual((x['over2ms'], x['slow_ns'], x['slow_net_rx_ns']), (1, 2000001, 2000001))
        self.assertIsNone(dist([]))
        self.assertEqual(dist(range(1,101))['p99_ns'], 99)

    def test_nesting(self):
        a = dict(start_ns=1, end_ns=21, duration_ns=20,
                 polls=[dict(start_ns=3, end_ns=15, rx=1, refilled=1, tx_reclaimed=2)])
        x = poll_stats([a], [(3, 4), (5, 6)])
        self.assertEqual((x['kick']['sum_ns'], x['poll_outside_kick_ns'],
                          x['net_rx_outside_poll_ns']), (2, 10, 8))
        for bad in ([(2, 4)], [(12, 16)], [(5, 7), (6, 9)]):
            with self.assertRaises(ValueError):
                poll_stats([a], bad)

    def test_post_read(self):
        left = dict(cpu=[0]*10, NET_RX=2, NET_TX=1, irq7042=5, retrans=0)
        right = dict(left, cpu=[1, 0, 3, 92, 7, 0, 2, 0, 0, 0], NET_RX=10)
        d = post_read(left, right)
        self.assertEqual((d['busy_ticks'], d['total_ticks'], d['NET_RX'], d['irq7042']),
                         (6, 105, 8, 0))
        with self.assertRaises(ValueError):
            post_read(left, dict(right, irq7042=4))

    def test_idle_identity_and_history(self):
        old = dict(ordinary=dict(closed=None, open=None), c96_open={'edges':[]})
        receipt = dict(samples=dict(old, ordinary=dict(closed={}, open=None)),
                       p1=ORDINARY, supervisor='78cc266f')
        with TemporaryDirectory() as work:
            path = Path(work)/'receipt'
            for change in (dict(p1='wrong'), dict(supervisor='wrong'),
                           dict(samples=old), dict(samples=dict(receipt['samples'], c96_open={})),
                           dict(samples=dict(old, ordinary=dict(closed={}, open={})))):
                path.write_text(json.dumps(dict(receipt, **change)))
                with self.assertRaises(ValueError):
                    update_idle(json.dumps(old), path, {})


if __name__ == '__main__':
    unittest.main()
