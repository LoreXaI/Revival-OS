import unittest
from eth06.f3 import blocks, fixture_digest, read_pair, F1, LENGTH, CHECKS, MATCH


def specimen(protocol):
    return dict({k:'same' for k in MATCH}, **{k:True for k in CHECKS},
                protocol=protocol, object_id='inode-'+protocol, window_id='window-'+protocol,
                status='complete', origin='physical', direction='read', backend='tmpfs',
                source_sha256=F1, sink_sha256=F1, source_B=LENGTH, received_B=LENGTH,
                allocated_B=LENGTH, links=1, sectors_read=[0]*3, sectors_written=[0]*3,
                inflight_before=[0]*3, inflight_after=[0]*3)


class F3(unittest.TestCase):
    def test_digest(self):
        self.assertEqual(fixture_digest(), F1)
        for i,b in enumerate(blocks(),1):
            self.assertEqual(int.from_bytes(b[:4],'big'), i)
            self.assertEqual(int.from_bytes(b[-4:],'big'), 0xffffffff-i)
        self.assertEqual(i,512)

    def test_distinct(self):
        result=read_pair(specimen('https'),specimen('smb'))
        self.assertTrue(result['controls_match'])
        self.assertFalse(result['live_allowed'] or result['fit_allowed'] or result['promotion'])
        self.assertIsNone(result['ranking'])

    def test_missing(self):
        for k in specimen('smb'):
            row=specimen('smb')
            del row[k]
            self.assertIn('right.'+k, read_pair(specimen('https'),row)['exclusions'])

    def test_no_alias_or_confounded_cost(self):
        for k,v in dict(origin='guest',direction='write',links=True,object_id='inode-https',
                        window_id='window-https',backend='p1',sink_sha256='0'*64,
                        cache_profile='cold',protection='other',received_B=LENGTH-1,
                        guard_verified=1,teardown_verified=False,sectors_read=[0,0,1],
                        sectors_written=[0],inflight_after=[True,0,0]).items():
            result=read_pair(specimen('https'),dict(specimen('smb'),**{k:v}))
            self.assertFalse(result['controls_match'],k)
