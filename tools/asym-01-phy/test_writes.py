import unittest
from writes import transfer,BLOCK,LONG,ORDER

def sample(case):
    size=BLOCK if case=='single' else LONG
    base=BLOCK if case=='extend' else 0
    ops=[]
    for i in range(0,size,BLOCK):
        q=min(BLOCK,size-i)
        ops.append(dict(start_ns=i,end_ns=i+1,requested=q,written=q,offset=base+i))
    return dict(case=case,offset=base,fsync_completed=True,verified=True,
                completed_bytes=size,write_size=size,expected_post_sha256='a'*64,post_sha256='a'*64,
                writes=ops,write_start_ns=0,write_end_ns=size,fsync_start_ns=size+1,
                fsync_end_ns=size+2,verification_start_ns=size+3)

class Cases(unittest.TestCase):
    def test_prefix(self):
        for h in (112,128):
            w=dict(operations=1,transmissions=1,major_timeouts=0,bytes_sent=BLOCK+4+h)
            for c in ORDER:
                row=transfer(sample(c),dict(WRITE=w),4)
                self.assertEqual(row.get('xdr_prefix_B'),h if c=='single' else None)
            for x in (dict(transmissions=2),dict(major_timeouts=1),dict(errors=1),dict(operations=2)):
                self.assertNotIn('xdr_prefix_B',transfer(sample('single'),dict(WRITE=w|x),4))
            self.assertNotIn('xdr_prefix_B',transfer(sample('single'),dict(WRITE=w)))
    def test_limits(self):
        for c in ORDER:
            for field,value in [('offset',1),('fsync_completed',False),('writes',[]),
                                ('post_sha256','x'*64),('fsync_end_ns',1)]:
                with self.assertRaises(ValueError):
                    transfer(sample(c)|{field:value},{})
