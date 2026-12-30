"""Replay and adversarial checks on the frozen public records."""
import copy
import importlib
import json
from pathlib import Path
import sys
import unittest

HERE=Path(__file__).resolve().parent
PUBLIC=HERE.parents[3]/'wiki/docs/testing/evidence/diag-v3/v2'

def read(name):
    return json.loads((PUBLIC/name).read_bytes())

def module(name):
    sys.path.insert(0,str(HERE))
    try:
        return importlib.import_module(name)
    finally:
        sys.path.pop(0)

class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rev=module('review')
        cls.inter=module('interreview')
        cls.wide=module('wideaudit')
        cls.cost=module('order_model')
        cls.raw=read('sequence.json')
        cls.main=read('events.json')

    def test_native(self):
        sys.path.insert(0,str(HERE))
        try:
            self.assertEqual(self.rev.reduce_all(self.main),read('fronts.json'))
        finally:
            sys.path.pop(0)
        for group in self.main['orders']:
            for r in group['runs']:
                if r['id'] not in (2,4):
                    continue
                q=self.rev.reduce_arm(r,group['ext'])
                self.assertEqual(q['first']['lba'],40962)
                self.assertEqual(q['first']['pending'],[1,0])
                self.assertEqual(q['first']['why'],'idle')

    def test_replay(self):
        self.assertEqual(self.inter.reduce(self.raw),read('interleaved.json'))
        self.assertEqual(self.wide.summarize(read('wide-events.json')),read('wide.json'))
        self.assertEqual(json.loads(json.dumps(self.cost.model(self.raw))),read('service.json'))

    def test_bad_trace(self):
        group=self.raw['direct']
        for field in ('lost','counter','clock','member','status','partial','tail','busy','state'):
            with self.subTest(field=field):
                r=copy.deepcopy(group['runs'][3])
                events=r['events']
                if field=='lost':
                    events.pop(next(i for i,e in enumerate(events) if e[1]==5))
                elif field=='clock':
                    events[1][0]=events[0][0]-1
                elif field=='counter':
                    r['counts'][0][0]+=1
                elif field=='member':
                    events[0][4]^=1
                elif field=='status':
                    next(e for e in events if e[1]==3)[5]=1
                elif field=='partial':
                    r['consumed_resident']-=1
                elif field=='tail':
                    r['future']+=1
                elif field=='busy':
                    events[0][-2]=1
                elif field=='state':
                    events[0][7]=9001
                with self.assertRaises(ValueError):
                    self.rev.reduce_arm(r,group['ext'])

    def test_wrong_profile(self):
        for field in ('writes','head','grant','policy','order','latency'):
            d=copy.deepcopy(self.raw['direct'])
            r=d['runs'][0]
            if field=='writes':
                r['writes'][1]=1
            elif field=='head':
                r['events'][0][9]=0
            elif field=='policy':
                r['policy']=2
            elif field=='grant':
                r['growth'][0]=15
            elif field=='order':
                d['runs'].reverse()
            elif field=='latency':
                r['read_us'].pop()
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.inter.evaluate(d,'direct')

if __name__=='__main__':
    unittest.main()
