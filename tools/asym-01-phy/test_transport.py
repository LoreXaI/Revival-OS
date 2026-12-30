import unittest
from transport import fields,pair,segments

def raw(n=248,acked=0,repeated=0):
    b=bytearray(n)
    b[0]=1
    for p,w,v in [(100,4,repeated),(120,8,acked),(208,8,repeated*376),(240,2,2)]:
        if p+w<=n:
            b[p:p+w]=v.to_bytes(w,'little')
    return {'raw_hex':b.hex()}

class Tcp(unittest.TestCase):
    def test_tail(self):
        for size in (104,216,240,241,242,248,280):
            self.assertEqual('total_rto' in fields(raw(size)),size>=242)
            self.assertEqual('bytes_retrans' in fields(raw(size)),size>=216)
        self.assertIsNone(pair(None,raw()))
        self.assertIsNone(pair(raw(),raw(103)))
    def test_limits(self):
        x=pair(raw(),raw(280,268435457,4),sender=True)
        self.assertEqual(x['retrans_per_GiB'],16)
        self.assertTrue(x['drained'])
        self.assertEqual(x['delta']['bytes_retrans'],1504)
        self.assertFalse(pair(raw(),raw(acked=200),sender=True)['drained'])
        self.assertNotIn('total_retrans',pair(raw(repeated=3),raw())['delta'])
    def test_absence(self):
        self.assertIsNone(segments({'tcp_info_before':raw(),'tcp_info_after':raw()}, {})['sender'])
