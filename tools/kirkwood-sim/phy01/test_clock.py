# SPDX-License-Identifier: GPL-3.0-or-later
"""Public proxy clocks as a regression fixture, never a new validation."""
import unittest
from unittest.mock import patch

from phy01.transfer import PUBLIC, read
from sim07c import ackclock, gro

if __package__:
    from . import clock
else:
    import clock


class ClockTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = clock.prior(PUBLIC/'prior.json')

    def test_94(self):
        base = PUBLIC.parents[1]/'sim07c/v1'
        g = read(base/'gro.json','d8457651cbc7cdf38964eee48d8bf7638e58267f6cf9cfe8d23ed5f7de0558a5')
        w = read(base/'windows.json','37fc4e88143cdf2efca8036e44026f415b1f66edc316faabcc89171e66d8298a')
        oracle = ackclock.observed(g,w)
        refs = gro.read(gro.SOURCE)['observer']['delivery']
        series = [(*gro.decode_row(r,ref), a['acks'])
                  for r,ref,a in zip(g['reads'],refs,w['reads'],strict=True)]
        with patch.object(gro,'split',side_effect=AssertionError('refit')):
            report = clock.project(series,self.cfg)
        fixed = report['fixed']
        self.assertEqual((fixed['groups'],fixed['all_median_ns']), (2358,191967))
        self.assertEqual((fixed['full_16_periods'],fixed['full_16_median_ns']),(1466,192592))
        self.assertEqual((fixed['exact_ack'][16],fixed['size'][16]), (1436,1467))
        self.assertTrue(fixed['matched'])
        for n in (14,15,16):
            parts = [oracle[k][str(n)] for k in ('1-24','25-49 except 47','47')]
            self.assertEqual(fixed['size'][n],sum(p['groups'] for p in parts))
            self.assertEqual(fixed['exact_ack'][n],sum(p['same_span'] for p in parts))
        self.assertEqual(report['reads'][46],dict(read=47,groups=51,n16=26,exact16=20))

    def test_cuts(self):
        unit = gro.MSS
        spans = [(i*unit,(i+1)*unit) for i in range(4)]
        times = [1,13000,25057,38000]
        prior = [(0,unit)]
        one = prior+[(25057,3*unit),(38000,4*unit)]
        self.assertEqual(clock.groups(times,spans,one,12057),[(2,25000,True,True)])
        for other in (prior,prior+[(25056,3*unit)],prior+[(25057,2*unit)],
                      prior+[(25057,3*unit),(37999,3*unit)]):
            self.assertFalse(clock.groups(times,spans,other,12057)[0][2])
        with self.assertRaises(ValueError):
            clock.groups(times,spans,one[1:],12057)
        with self.assertRaises(ValueError):
            clock.groups([1,13000,13000,38000],spans,one,12057)

    def test_timing_and_holes(self):
        m = gro.MSS
        ts = [0,15000,16000,17000,40000]
        spans = [(k*m,(k+1)*m) for k in (0,1,3,2,4)]
        row, = clock.groups(ts,spans,[(-1,m),(20000,4*m)],12057)
        self.assertEqual(row,(3,25000,False,True))

    def test_prior_edges(self):
        def score(n=30,k=27,t=190000):
            return clock.evaluate([(16,t,i<k,True) for i in range(n)],self.cfg)
        self.assertIsNone(score(29)['matched'])
        self.assertIsNone(score(0)['matched'])
        self.assertTrue(score()['matched'])
        self.assertTrue(score(t=194000)['matched'])
        self.assertFalse(score(t=194001)['matched'])
        self.assertFalse(score(k=26)['matched'])
        self.assertFalse(clock.evaluate([(15,192000,True,True)]*35+
                                       [(16,192000,True,True)]*30,self.cfg)['matched'])

    def test_nested_manifest(self):
        plan = dict(offload_snapshot_sha256='features', gro='on')
        obs = dict(id='child', mode='on', status='pass', observer=True, application_pass=True,
                   child_gate_sha256='gate', manifest_sha256='seal', observer_reaped=True,
                   offloads_before={'sha256':'features'},offloads_after={'sha256':'features'})
        control = dict(status='pass', application_pass=True, observer=False)
        index = {'child/manifest.json':'seal','child/gate.json':'gate',
                 'on-ethtool-before.txt':'features','on-ethtool-after.txt':'features'}
        result = dict(status='complete', windows=[dict(control,mode='off-before'),
                                                  obs,dict(control,mode='off-after')])
        def verify(witness):
            clock.check_binding(witness,result,plan,obs,'child','seal','gate',False)
        verify(index)
        for key in index:
            with self.assertRaises(ValueError):
                verify(index | {key:'wrong child'})
        result['windows'][2]['status']='hold'
        with self.assertRaises(ValueError):
            verify(index)

    def test_no_loss_gate(self):
        from qk01.eth06.peer92.decode import decode
        from hashlib import sha256
        frame = bytes(96)
        meta = dict(ready=dict(record_size=96),
                    stopped=dict(client_port=9,tuple_bound=True,reason='stop',bytes=96,
                                 sha256=sha256(frame).hexdigest(),drop_count=1,invalid=False))
        with self.assertRaises(ValueError):
            decode(frame,meta,9)


if __name__ == '__main__':
    unittest.main()
