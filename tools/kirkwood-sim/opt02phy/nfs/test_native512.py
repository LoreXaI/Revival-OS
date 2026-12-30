"""Offline checks for the two captured runs. No new measurements."""
import hashlib
import json
import subprocess
import sys
import unittest

import replay

class Replay(unittest.TestCase):
    def setUp(self):
        self.raw=json.loads((replay.HERE/'records.json').read_text())

    def test_digest(self):
        result=subprocess.check_output([sys.executable,'-B',str(replay.HERE/'replay.py')])
        self.assertEqual(hashlib.sha256(result).hexdigest(),
                         '26a64ec485b400289e8534b6ecd43c5b1efe1a4290601b2afff197c0b560b269')

    def test_geometries(self):
        for order,raw in self.raw.items():
            for case in replay.replay(raw,order):
                r=case['runs']
                size=case['negotiated_B']
                read=128 if size==65536 else 64
                if case['mode']=='ro':
                    for label in ('RX','RH'):
                        self.assertEqual(r[label]['rpc'],[read,0,0])
                    self.assertEqual(r['RX']['members_sectors'],16384)
                    self.assertEqual(r['RH']['members_sectors'],0)
                else:
                    self.assertGreater(case['overlap_ms'],0)
                    self.assertEqual(case['pair_rpc'],[read,8388608//size,1])
                    self.assertEqual(r['WX']['rpc'],[0,8388608//size,1])

    def test_reject(self):
        for old,new in (('WRITE-OK 512','WRITE-OK failure'),
                        ('RA-RESTORED 128','RA-RESTORED 256'),
                        ('MOUNT 524288 524288','MOUNT 65536 65536'),
                        ('RESTORED 32768','RESTORED 1024')):
            points=self.raw['fw']['records'][:]
            points[points.index(old)]=new
            with self.assertRaises(ValueError):
                replay.replay({'records':points},'fw')

if __name__=='__main__':
    unittest.main()
