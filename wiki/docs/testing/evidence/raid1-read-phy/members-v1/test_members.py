from members import members
import unittest

def sample(n,ms=10,inflight=0):
    return [int(bool(n)),0,n,ms if n else 0,0,0,0,0,inflight,ms if n else 0,ms if n else 0]+[0]*6

def pair(n,m):
    return dict(rd0=sample(n),rd1=sample(m))

class TestMembers(unittest.TestCase):
    def test_one(self):
        r=members(pair(0,0),pair(16,0),pair(16,0))
        self.assertFalse(r['both_read'])
        self.assertEqual(r['members']['rd0']['share_pct'],100)
        self.assertIsNone(r['members']['rd1']['mean_KiB'])
    def test_indeterminate(self):
        r=members(pair(0,0),pair(16,48),pair(16,48))
        self.assertEqual(r['overlap'],'indeterminate')
        self.assertEqual(r['members']['rd0']['share_pct'],25)
    def test_tail(self):
        e=pair(32,0)
        e['rd1'][8]=1
        r=members(pair(0,0),e,pair(32,16))
        self.assertEqual(r['members']['rd1']['late_sectors'],16)
        self.assertTrue(r['both_read'])
    def test_invalid(self):
        for i in [4,6,8,11,15]:
            d=pair(16,0)
            d['rd0'][i]=1
            self.assertRaises(ValueError,members,pair(0,0),pair(16,0),d)
        self.assertRaises(ValueError,members,pair(0,0),pair(16,0),pair(8,0))
        self.assertRaises(ValueError,members,pair(0,0),pair(0,0),pair(0,0))

if __name__=='__main__':unittest.main()
