from pathlib import Path
import runpy
import unittest

kit=runpy.run_path(str(Path(__file__).with_name('reduce_bidi.py')))


class Replay(unittest.TestCase):
    def test_cpu(self):
        r=kit['run']()['results']
        self.assertEqual([r[k]['inner_ms_MiB'] for k in ('single-tx','bi')],[39.375,49.375])
        self.assertEqual([r[k]['outer_ms_MiB'] for k in ('single-tx','bi')],[199.375,152.5])

    def test_overlap(self):
        r=kit['run']()['inputs']['bi']
        self.assertEqual(r['flows'][1]['bytes_retrans'],2256)
        r['overlap']['NAS'][0]=.94
        with self.assertRaises(ValueError):
            kit['reduce']('bi',r)


if __name__=='__main__':
    unittest.main()
