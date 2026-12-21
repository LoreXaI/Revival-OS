# SPDX-License-Identifier: GPL-3.0-or-later
from collections import Counter
import unittest
from eth06.rx_score import mixtures, review
from eth06.rx_plan import MODELS, MSS, TOTAL, forecast


def fixture(model='last'):
    plan=forecast()
    rows=[]
    for spec,n in zip(plan['rows'], (3,1,2,2,0,1), strict=True):
        arm=plan['arms'][spec['arm']]
        rows.append(dict(spec, status='complete', verified=True, rate_match=True, headroom=True,
                         releases=512, send_calls=1024, pair_gap_max_ns=35000,
                         writes_B=arm['writes_B'], mss_B=[MSS,MSS], acked_B=TOTAL, received_B=TOTAL,
                         data_segs_out=23552+n, total_retrans=n,
                         bytes_retrans=n*arm['predicted_mean_B'][model], dsack_dups=n,
                         total_rto=0, host_loss_probes=n))
    return dict(session_id=plan['session_id'], source_manifest_sha256='0'*64, fit_allowed=False,rows=rows)


class TestScore(unittest.TestCase):
    def test_exact(self):
        for model in MODELS:
            result=review(fixture(model))
            self.assertEqual(result['conditional_geometry'],model)
            self.assertEqual(result['informative_pairs'],2)
            self.assertIsNone(result['pairs'][2])
            self.assertFalse(result['promotion'] or result['fit_allowed'])

    def test_zero(self):
        d=fixture()
        for row in d['rows']:
            row.update(total_retrans=0,bytes_retrans=0,data_segs_out=23552)
        result=review(d)
        self.assertEqual(result['conditional_geometry'],'insufficient')
        self.assertEqual(result['informative'],0)
        self.assertIsNone(result['by_arm']['A'])

    def test_orphan(self):
        d=fixture()
        d['rows'][-1]['bytes_retrans']-=1
        self.assertEqual(review(d)['conditional_geometry'],'mixed')

    def test_equal_frequency(self):
        d=fixture()
        for row in d['rows']:
            row.update(total_retrans=2,bytes_retrans=1824,data_segs_out=23554)
        result=review(d)
        self.assertEqual(result['conditional_geometry'],'mixed')
        self.assertTrue(all(p['models']['last']['rank']=='observed_tie' for p in result['pairs']))

    def test_incomplete(self):
        for how in ({'verified':False},{'rate_match':False},{'headroom':False},
                    {'mss_B':[1448,1452]}, {'writes_B':[49152,16384]}, {'send_calls':1025},
                    {'received_B':None},{'total_retrans':None},{'bytes_retrans':None}):
            d=fixture()
            d['rows'][-1].update(how)
            self.assertEqual(review(d)['conditional_geometry'],'insufficient')
        d=fixture()
        d['rows'][-1]=dict(forecast()['rows'][-1],status='interrupted')
        self.assertEqual(review(d)['conditional_geometry'],'insufficient')

    def test_strict(self):
        for how in ({'extra':0},{'total_retrans':False},{'bytes_retrans':-1},{'id':'wrong'},
                    {'verified':1},{'data_segs_out':0},{'total_retrans':0},{'mss_B':[1.0,2.0]}):
            d=fixture()
            d['rows'][0].update(how)
            with self.assertRaises(ValueError):
                review(d)
        for how in ({'rows':fixture()['rows'][:-1]},{'session_id':'old'},{'fit_allowed':True}):
            d=fixture()
            d.update(how)
            with self.assertRaises(ValueError):
                review(d)

    def test_separate(self):
        d=fixture()
        d['rows'][0].update(data_segs_out=23552,dsack_dups=2,host_loss_probes=15,total_rto=None)
        r=review(d)
        diag=r['rows'][0]['diagnostic_errors']
        self.assertEqual(diag['socket_dsack']['signed'],1)
        self.assertEqual(diag['host_loss_probes']['signed'],-12)
        self.assertIsNone(diag['socket_rto'])
        self.assertEqual(diag['segments']['signed'],3)
        self.assertEqual(r['conditional_geometry'],'last')

    def test_mixtures(self):
        for n in (1,2,4,10,61,62,70):
            expected=Counter(376*n+80*x+992*y+1072*z for x in range(n+1)
                             for y in range(n+1-x) for z in range(n+1-x-y))
            for size,count in expected.items():
                self.assertEqual(mixtures(n,size),count)
            for size in (0,376*n+1,1448*n+16):
                self.assertEqual(mixtures(n,size),0)
        self.assertEqual(mixtures(2,1824),2)
        for size in (456,1368):
            self.assertEqual(mixtures(61,size*61),1)
            self.assertEqual(mixtures(62,size*62),2)


if __name__ == '__main__':
    print(json.dumps(fixture(),indent=2,sort_keys=True))
