import unittest
from retrospective import trace, MIB


def fixture():
    rows = []
    def add(event, i=0, seq=0, n=MIB):
        t = 10*len(rows)
        rows.append(dict(event=event, seq=seq, offset=i*MIB, length=n, status=0,
                         file_bytes=(i+1)*MIB if event=='sink' else n,
                         result=n, start_ns=t, end_ns=t+1, max_read=MIB,
                         credit_pre=32, cipher_id=1))
    add('begin', n=49*MIB)
    for i in range(49):
        add('eligible')
        add('submit',i,i+1)
        add('recv',i,i+1)
        add('sink',i)
    add('end',n=49*MIB)
    return rows


class TestTrace(unittest.TestCase):
    def test_delivery(self):
        result, lo, hi = trace(fixture())
        self.assertEqual((lo,hi), (0,1971))
        self.assertEqual(result['phases']['internal']['n'],48)
        self.assertIsNone(result['p99_ms'])
        self.assertNotIn('payload_sha256',result)
        self.assertEqual(result['phases']['internal']['total_ns'],48*40)

    def test_reject(self):
        for i,k,v in ((1,'cipher_id',0),(2,'max_read',4096),(2,'seq',2),(3,'offset',11),
                      (4,'file_bytes',0),(3,'result',32768),(2,'status',1),(3,'start_ns',1),
                      (-1,'result',1),(4,'event','recv')):
            with self.subTest(field=k), self.assertRaises(ValueError):
                data = fixture()
                data[i][k] = v
                trace(data)
        with self.assertRaises(ValueError):
            trace(fixture()[:-1])
