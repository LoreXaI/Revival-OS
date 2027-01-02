# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
import numpy as np
from .clients import cap
from .engine import Engine, OX, case, validate
from .search import BASE, GRANTS, env, pareto

class Calendar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e=Engine()

    def test_predecessor_and_holdout(self):
        v=validate(self.e)
        self.assertEqual(v['controlled_parity'],192)
        self.assertEqual(len(v['external']),15)
        for key,r in v['external'].items():
            if r['RPC'] is not None:
                self.assertEqual(r['RPC']-r['extra_reader_RPC']-r['modeled_RPC'],
                                 int('seq128' in key))
        self.assertEqual(v['errors']['p99']['within'],0)

    def test_causality(self):
        a,b,c,d=self.e([case(),case(penalty=400000000,outage=0),
                        case(penalty=400000000,outage=0,hot=1),case(hot=1)])
        self.assertEqual(b[OX['ns']]-a[OX['ns']],400000000)
        self.assertEqual(a[OX['ios']],627)
        self.assertEqual(c[OX['ios']],0)
        np.testing.assert_array_equal(c,d)
        self.assertLess(d[0],a[0])

    def test_pressure_ack_and_workers(self):
        a,b,c,d,e=self.e([case(),case(workers=4),case(credit=1,ack=2000000),
                          case(pressure=0),case(width=2,tail=2)])
        np.testing.assert_array_equal(a,b)
        self.assertGreater(c[0],a[0])
        self.assertEqual(c[4],a[4])
        np.testing.assert_array_equal(d,e)

    def test_native_credits(self):
        self.assertEqual([cap('linux',8192,n) for n in (0,8,16)],[0,64,512])
        self.assertEqual(cap('generic',8192,16),1024)

    def test_scope_and_repeat(self):
        self.assertEqual(len(set(GRANTS)),135)
        self.assertEqual(GRANTS[BASE],(8,2))
        self.assertEqual(env(191,3),env(191,3))
        self.assertEqual(pareto([[1,1,1],[1,1,1],[3,2,2],[0,1,1]]),[0,1,2])
        rows=[case(first=n,tail=t) for n in (260,261,262,263) for t in (1,2,6)]
        np.testing.assert_array_equal(self.e(rows),Engine(2)(rows))
