# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from . import f6_pages90 as p


class Pages(unittest.TestCase):
    def test_exact_capacity(self):
        self.assertEqual(p.FRAG,1824)
        for order,n,initial in ((3,17,16),(0,2,128)):
            x = p.Pages(order,0,False)
            self.assertEqual((x.n,x.start_blocks),(n,initial))
            self.assertEqual(sum(x.refs.values()),256)
            self.assertEqual(x.finish(),[0,0,0,0,initial])

    def test_bias(self):
        x = p.Pages(3,0,False)
        for _ in range(16):
            x.put(x.take())
        self.assertEqual(x.reused,0)
        x.take()
        self.assertEqual(x.fresh,1)  # 256th descriptor still holds the old block
        for _ in range(16):
            x.put(x.take())
        x.put(x.block)
        x.take()
        self.assertEqual(x.reused,1)

    def test_delay(self):
        x = p.Pages(0,0,True)
        x.receive(0,16,True)
        self.assertEqual(x.freed,0)
        x.charge_refill(0,16)
        self.assertEqual(x.release(0,16),8*p.FREE)
        self.assertEqual(x.finish(),[16,8,8,0,136])

    def test_shared_cursor(self):
        x = p.Pages(3,0,False)
        x.receive(0,8,False)
        x.receive(1,9,False)
        delta = x.charge_refill(0,8)+x.charge_refill(1,9)
        self.assertEqual(x.fresh,1)
        self.assertEqual(delta,0)
        self.assertEqual(x.rings[0][-1],x.rings[1][-2])
        x.finish()

    def test_nominal_replay(self):
        case = next(p.sim.scenarios())
        c,_ = p.probe(case,'111/111',p.CASES['consume'],False)
        b = p.sim.run(case,('111','111'))
        self.assertEqual(c[:4],[b[k] for k in ('busy_ns','peer_p95_ns','peer_max_ns','end_ns')])
