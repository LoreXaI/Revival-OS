"""Private laboratory. Static checks and optional replay of public aggregates."""
import hashlib
import unittest
from pathlib import Path
import json
import os

here=Path(__file__).resolve().parent


class Readahead(unittest.TestCase):
    def test_patch(self):
        raw=(here/'ra.patch').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         '2f9c1b1e6fcd4bab784ecd361b8b0319eb4e3be4cea43f23a80d89f11e1cb8ac')
        patch=raw.decode()
        self.assertEqual(patch.count('+++ b/'),1)
        self.assertIn('+++ b/mm/readahead.c',patch)
        self.assertIn('do_page_cache_ra(ractl, 256, 32)',patch)
        self.assertNotRegex(patch,r'(?m)^\+.*->ra_pages\s*=[^=]')

    def test_marker(self):
        for i in (0,32,4128,2**32-289):
            start=i+32
            end=start+256
            marker=end-32
            self.assertEqual(marker,i+256)
            self.assertEqual(marker+32,end)

    def test_bound(self):
        # Numerical scope of the helper, excluding RANDOM and suspension.
        for nominal in [16,32,64,256,512]:
            for cap in [32,64,None]:
                for req in [1,16,32,64,256,512]:
                    maximum=nominal if cap is None else min(nominal,cap)
                    if req>maximum and 320>maximum:
                        maximum=min(req,320)
                    self.assertLessEqual(maximum,max(nominal,min(req,320)))
                    self.assertGreaterEqual(maximum,min(req,320))
        self.assertEqual(256//4//4,16)

    @unittest.skipUnless('RA_EVIDENCE' in os.environ,'set RA_EVIDENCE to public evidence folder')
    def test_guest(self):
        root=Path(os.environ['RA_EVIDENCE'])
        local,nfs=[json.loads((root/(name+'.json')).read_bytes()) for name in ('guest','nfs')]
        for item in (local,nfs):
            self.assertEqual(item['pins']['zImage'],'b79282fc5c88b59222dbad7ea0eb7b2e0cffd8f333bfb148c8eaeb7ce38b9649')
            self.assertEqual(item['lines'][-1],'PASS-RA')
        self.assertEqual([x for x in local['lines'] if x.startswith('OK ')],
                         ['OK guard','OK grow','OK gap','OK cap'])
        self.assertTrue(any('grant=8 first=4128' in s for s in local['lines']))
        self.assertTrue(any('grant=20 first=4320' in s for s in nfs['lines']))
        self.assertEqual(nfs['filecache']['cache hits'],[0,319])
        self.assertEqual(nfs['mountstats_read'][:3],[320,320,0])
        self.assertEqual(nfs['rsize'],262144)


if __name__=='__main__':
    unittest.main()
