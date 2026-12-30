"""Run from tools/kirkwood-sim with unittest discovery."""
import unittest
from . import model, race


class TestCompletion(unittest.TestCase):
    def test_orders(self):
        r = race.report()
        self.assertEqual(len(r['schedules']),60)
        self.assertEqual(r['lifecycle_cases'],288)
        self.assertFalse(race.race('PDE','producer')['fetched'])
        self.assertTrue(race.race('PDE','timer')['retired'])

    def test_units(self):
        self.assertEqual(model.delay(250),249920)
        self.assertEqual(model.delay(64),64000)

    def test_guard(self):
        for seg in (0,20,32):
            a,b = [model.run(p,seg=seg,period=400000) for p in ('ref','guard')]
            self.assertLess(b['command_reads'],a['command_reads'])
            for k in ('irq','polls','sent','desc','max_lag_ns','locks'):
                self.assertEqual(a[k],b[k])

    def test_last_without_rx(self):
        for p in ('ref','joint','rx','all','quiet','quiet-16','prod-16'):
            row=model.run(p,n=1,rx=0)
            self.assertEqual(row['desc'],1)
            if p.startswith('quiet'):
                self.assertGreater(row['max_lag_ns'],9000000)
                self.assertEqual(row['callbacks'],1)

    def test_joint(self):
        self.assertNotIn('kick',model.run('joint',n=1,rx=0))
        self.assertEqual(model.run('joint',n=1,rx=0,irq_wait=200)['kick'],1)

    def test_no_phantom_rx(self):
        a=model.run('quiet',n=1,rx=0)
        self.assertFalse(a.get('irq'))
        self.assertFalse(a.get('extra_checks'))
        self.assertGreater(model.run('quiet',n=1,rx=249920,phase=32000)['extra_checks'],0)

    def test_notification_separation(self):
        a,b=[model.run(p,n=1,rx=0) for p in ('ref','coal-64-T')]
        self.assertGreater(b['irq'],a['irq'])
        self.assertGreater(b['max_lag_ns'],a['max_lag_ns'])

    def test_partial(self):
        a=model.run('ref',seg=32,n=1,rx=0)
        self.assertGreater(a['desc'],64)
        self.assertEqual(a['repoll'],1)
        self.assertGreater(a['max_lag_ns'],5000)
