"""Negative controls for a frozen bridge3.csv.gz event stream."""
import gzip
from pathlib import Path
import sys
import unittest

from rca117 import reduce_events


class RCA117(unittest.TestCase):
    def test_reference(self):
        o = reduce_events(RAW)['observed']
        self.assertEqual(o['max_run_start_and_delta_pages'], [313548, 3424])
        self.assertEqual(o['runs_reaching_delta_pages']['4096'], 0)
        self.assertEqual(o['grants_at_returned_MiB']['117'], 202)

    def test_truncated(self):
        with self.assertRaisesRegex(ValueError, 'trace dimensions'):
            reduce_events(RAW[:RAW.rfind(RAW.splitlines()[-1])])

    def test_order_and_admission(self):
        for old, new, reason in [
            (b'1,0,292160,32', b'1,0,292161,32', 'noncontiguous request'),
            (b'3,0,292176,16,292144', b'3,0,292176,16,292176', 'state before visit'),
            (b'4,0,292176,16,292144', b'5,0,292176,16,292144', 'unexpected admission')
        ]:
            with self.subTest(reason=reason):
                self.assertEqual(RAW.count(old), 1)
                with self.assertRaisesRegex(ValueError, reason):
                    reduce_events(RAW.replace(old, new))


RAW = gzip.decompress((Path(sys.argv.pop(1)) if __name__ == '__main__' and len(sys.argv)>1
                       else Path(__file__).resolve().parents[2]/'wiki/docs/testing/evidence/raid1-read-03/v1/bridge3.csv.gz').read_bytes())
if __name__ == '__main__':
    unittest.main()
