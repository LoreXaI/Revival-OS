# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from . import f6_dynamic90 as d, f6_reduce90 as red


class Signals(unittest.TestCase):
    def test_head_limits(self):
        self.assertEqual(d.estimate(63,0,1),32)
        self.assertEqual(d.estimate(0,1,0),15)
        self.assertEqual(d.estimate(15,16,0),15)
        self.assertTrue(d.choose('tx',47,0,False,False))
        self.assertFalse(d.choose('tx',48,0,True,False))

    def test_stock_is_not_a_local_signal(self):
        c = d.Controller('local',0)
        self.assertEqual(c.begin('GE0','rx',1,63)[0],False)
        c.observe('GE1','tx',1,{},True,0,False)
        self.assertEqual(c.local['GE0'],0)
        self.assertEqual(c.joint,1)
        self.assertFalse(c.begin('GE0','rx',1,1)[0])
        c.policy='joint'
        self.assertTrue(c.begin('GE0','rx',1,0)[0])

    def test_hysteresis(self):
        c = d.Controller('hysteresis',0)
        for level,want in [(4,False),(12,True),(4,True),(3,False)]:
            self.assertEqual(c.begin('GE0','rx',4,level)[0],want)
        self.assertEqual(c.stats['switches'],2)

    def test_batch(self):
        for p in ('batch','batch_stock'):
            c = d.Controller(p,10)
            self.assertTrue(c.begin('GE1','tx',0,63)[0])
            self.assertEqual(c.stats['decisions'],0)
            self.assertFalse(c.begin('GE0','rx',4,3)[0])
            self.assertTrue(c.begin('GE0','rx',5,0)[0])
            self.assertEqual(c.begin('GE0','rx',1,1)[0],p=='batch_stock')

    def test_counterexample(self):
        # Same count and 5 holes, different signs at unobservable prices.
        for price,sign in [('adverse',1),('benefit',-1)]:
            h = d.sim.Heads(price,0)
            self.assertGreater(sign*h.move('GE0','110',0,5),0)

    def test_no_positive_denominator(self):
        p = red.probe([{red.BASE:{'events':dict(rx_blocks=1,tx_blocks=1)}}])
        self.assertIsNone(p['tx']['signals']['stock']['recall'])

    def test_family(self):
        self.assertEqual(red.group(dict(family=['aMule-rx','DLNA-tx']),'family'),
                         red.group(dict(family=['DLNA-tx','aMule-rx']),'family'))

    def test_instrumentation_identity(self):
        case = next(d.sim.scenarios())
        modes = ['111','111']
        c = d.Controller('111/111',0)
        out = d.sim.run(case,modes,device_cls=d.partial(d.Controlled,control=c))
        self.assertEqual(d.sim.run(case,modes),out)
        self.assertGreater(c.stats['rx_blocks'],0)
        self.assertEqual(c.stats['stock_rx_tp'],c.stats['rx_events'])
        self.assertEqual(c.stats['stock_rx_fp'],0)
        self.assertEqual(c.stats['stock_rx_wrong'],0)
        self.assertGreater(c.stats['tx_blocks'],0)
