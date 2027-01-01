"""Portable replay of the archived evidence. No VM or storage access."""
import gzip
from pathlib import Path
import unittest
import json
from contrast import compare
from report import NAMES, KERNEL, summarize

E=Path(__file__).resolve().parents[2]/'wiki/docs/testing/evidence/raid1-read-03/opportunity-v1'
DATA=json.loads((E/'guest.json').read_text())
RUNS=DATA['runs']

class Replay(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(len(RUNS),7)
        self.assertEqual(sum(len(x['doses']) for x in RUNS.values()),36)
        self.assertEqual(DATA['rc_edges'],['kib']+NAMES)
        for r in RUNS.values():
            self.assertEqual(r['boot']['kernel'],KERNEL)
            self.assertEqual(r['boot']['root_md'],'464d73db847e8dc7cf052d7cfb195f2ac49827eff6c28b15b79bf20a881fdd4a')
            for d in r['doses']:
                s=d['rc']
                self.assertEqual(d['rc_edges'][-1][1:],[s[k] for k in NAMES])
                self.assertEqual(s['lost'],0)
                self.assertLessEqual(s['used']+s['recycled'],s['added'])
                if d['mode']==8:
                    self.assertEqual(s['no_direct'],0)
                else:
                    self.assertGreaterEqual(s['no_direct'],s['added'])
                    self.assertEqual(s['direct_insert']+s['direct_extra'],0)
                if d['service']=='nfs':
                    self.assertEqual(d['time_us']['calls'],2112)
                    self.assertGreater(d['final']['last'],262144+263*256)
                    self.assertEqual(s['injected'],0)

    def test_recovery(self):
        a,b,c,d,_=RUNS['fault']['doses']
        for r in [a,b,c,d]:
            self.assertEqual(r['rc']['injected'],1)
            self.assertEqual(r['rc']['partial'],1)
            self.assertGreater(r['final']['last'],262144+42*256)
        self.assertEqual([r['rc']['before'] for r in (a,b,c,d)],[1,1,0,1])
        self.assertEqual(c['rc']['after'],1)
        self.assertEqual(d['rc']['add_fail'],1)
        r,=RUNS['resident']['doses']
        self.assertEqual((r['rc']['resident'],r['rc']['mark_resident']),(2,1))
        self.assertGreater(r['final']['last'],262144+42*256)
        for key in ('stock','guard','lean'):
            md,p,err=RUNS[key]['doses']
            self.assertEqual(md['checks'],['PASS-MD'])
            self.assertEqual(md['states'][0][4],0)
            self.assertGreater(p['states'][-1][4],p['states'][0][4])
            self.assertEqual(err['checks'],['PASS-EIO'])
            self.assertEqual(err['states'][0][4],0)
            self.assertGreater(err['states'][-1][4],0)

    def test_table(self):
        table=(E/'doses.tsv').read_text().splitlines()[1:]
        lines=[]
        for suite in 'fault cross resident guard lean reverse stock'.split():
            for d in RUNS[suite]['doses']:
                lines.append('\t'.join('-' if x is None else str(x) for x in summarize(suite,d)))
        self.assertEqual(table,lines)
        comp=compare(RUNS)
        self.assertEqual(comp,json.loads((E/'contrast.json').read_text()))
        self.assertEqual(comp['nfs']['8']['sum_extra_direct'],269)
        self.assertEqual(sum(b['delta']['9']['p99'] < 0 for b in comp['blocks']),4)
        self.assertEqual(sum(b['delta']['9']['p99'] < -b['spread']['p99'] for b in comp['blocks']),1)
        self.assertTrue(all(b['delta']['9']['reads']>0 for b in comp['blocks']))

    def test_isolation(self):
        for name in ('guarded','allocator'):
            delta=gzip.decompress((E/(name+'.patch.gz')).read_bytes()).decode()
            self.assertEqual([l for l in delta.splitlines() if l.startswith('+++ ')],
                             ['+++ b/mm/readahead.c','+++ b/include/linux/fs.h'])
            self.assertEqual(delta.count('gfp_mask &= ~__GFP_DIRECT_RECLAIM'),1)
            self.assertIn('if (opportunistic && i >= 32)',delta)
            self.assertEqual('nr_free_pages()' in delta,name=='guarded')
            for key in ['rr_observe','rr_scope','rc.injected','v3_mode']:
                self.assertNotIn(key,delta)

if __name__=='__main__':
    unittest.main()
