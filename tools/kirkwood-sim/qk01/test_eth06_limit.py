# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the anonymous QK-W02 release without a guest or network."""
from contextlib import redirect_stdout
from copy import deepcopy
import gzip
import io
import json
from pathlib import Path
import unittest

try:
    from eth06.qk_tcp import verify_limit as mod
except ImportError:
    import verify_limit as mod

EVIDENCE = Path(__file__).parent
if not (EVIDENCE/'window.json.gz').is_file():
    EVIDENCE=EVIDENCE.parents[2]/'wiki/docs/testing/evidence/eth06/qk-window-v1'


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(gzip.decompress((EVIDENCE/'window.json.gz').read_bytes()))
        cls.plan=EVIDENCE/'plan.json'

    def replay(self, data):
        with redirect_stdout(io.StringIO()):
            return mod.review(self.plan, data)

    def test_release(self):
        result=self.replay(self.data)
        self.assertEqual(result,json.loads((EVIDENCE/'summary.json').read_bytes()))
        self.assertEqual(result['verdict'],'mixed')
        self.assertEqual([x['at_window'] for x in result['runs']],[9,9,0,9])
        self.assertEqual(result['runs'][2]['internal'][0]['ack_full_blocks'],22)

    def test_invalid(self):
        for field,value in [('client_acks',0),('min_window_B',65535),('all_contiguous',False)]:
            data=dict(self.data,b=deepcopy(self.data['b']))
            data['b']['result']['shape'][field]=value
            with self.assertRaises(ValueError):
                self.replay(data)

    def test_scale_and_seal(self):
        data=dict(self.data,a=deepcopy(self.data['a']))
        data['a']['result']['shape']['syn'][0]['scale']=1
        with self.assertRaises(ValueError):
            self.replay(data)
        data=dict(self.data,b=deepcopy(self.data['b']))
        data['b']['geometry'][0]['length']+=1
        with self.assertRaises(ValueError):
            self.replay(data)

    def test_verdict(self):
        control=dict(fixed=8,at_window=8)
        move=dict(fixed=0,at_window=8)
        fixed=dict(fixed=8,at_window=0)
        self.assertEqual(mod.decision([control,move,move,control]),'tracking')
        self.assertEqual(mod.decision([control,fixed,fixed,control]),'unchanged')
        self.assertEqual(mod.decision([move,move,move,control]),'controls_unstable')


if __name__=='__main__':
    unittest.main()
