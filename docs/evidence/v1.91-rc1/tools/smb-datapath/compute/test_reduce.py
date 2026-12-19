from reduce import series, provider
import unittest

def task(pid, start, ut, cut=0):
    return dict(pid=pid,ppid=1 if pid==2 else 2,start=start,ut=ut,st=1,cut=cut,cst=0,
                stable=1,alias=1,minflt=5,majflt=1,threads=1,VmRSS=2048)

def rows():
    return [dict(sample=i,master=2,hz=100,begin_ns=i*10**9,end_ns=i*10**9+1000,groups=g,
                 observer_cpu_ns=2000*i,missed=0,cesa_irq=i*4) for i,g in enumerate([
                   [task(2,1,1),task(3,2,2)],
                   [task(2,1,1),task(3,2,7)],
                   [task(2,1,2,10),task(3,3,3)]])]

class Tests(unittest.TestCase):
    def test_partial(self):
        report=series(rows())
        self.assertEqual(report['global_cesa_irq'],8)
        self.assertIsNone(report['runqueue_delay_ms'])
        self.assertEqual(report['paired_group_cpu_ms'],60)
        self.assertEqual(report['endpoint_master_and_direct_children_estimate_ms'],120)
        self.assertEqual([r['user_ms'] for r in report['processes']],[10,50,None])
        self.assertIsNone(report['processes'][1]['leader_voluntary'])
    def test_counter(self):
        r=rows()
        r[1]['cesa_irq']=None
        self.assertIsNone(series(r)['global_cesa_irq'])
        r[1]['groups'][1]['ut']=1
        self.assertRaises(ValueError,series,r)
    def test_identity(self):
        r=rows()
        r[1]['groups'][0]['start']=12
        self.assertRaises(ValueError,series,r)
    def test_trace(self):
        out=provider(b'encrypt 65616\nencrypt 65616\nshape-fallback 8388688\n')
        self.assertEqual(out['events'][0]['count'],2)
        for bad in [b'',b'unknown 43\n',b'encrypt 8388688\n',b'decrypt 3',b'missing-driver 2\n',b'encrypt 2 data\n']:
            self.assertRaises(ValueError,provider,bad)
if __name__ == '__main__':
    unittest.main()
