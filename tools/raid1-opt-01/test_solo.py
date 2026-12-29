import copy
import unittest
from solo import reduce_frames


class SoloTest(unittest.TestCase):
    def setUp(self):
        self.rows=[]
        for i in range(9):
            member=dict(fresh=True, temperature_c=28, state='in_sync',
                        stat=[600*i,0,204800*i,0,0,0,0,0,0,1000*i,2000*i])
            self.rows.append(dict(uptime=i*5,uptime_end=i*5+.05, cpu=[0,0,450*i,50*i,0,0,0,0],
                                  done_kib=i*102400, total_kib=2000000,
                                  coherent=True, guard_verified=True, sync_action='check',
                                  smb_nfs_connections=[0,0], forced_shutdown=0, ext4_errors=0,
                                  degraded=0, mismatch_cnt=0, members=[member,copy.deepcopy(member)],
                                  array_stat=[0]*11, irq=dict(storage=1200*i,eth=1,total=1300*i)))

    def test_cost(self):
        data=reduce_frames(self.rows)['total']
        self.assertEqual(data['dose_MiB'],800)
        self.assertEqual(data['cpu_ms_MiB'],45)
        self.assertEqual(data['storage_irq_MiB'],12)
        self.assertEqual(data['balance_pct'],0)

    def test_reject(self):
        for key,value in [('total_kib',5),('mismatch_cnt',1),('guard_verified',False),
                          ('smb_nfs_connections',[1,0]),('done_kib',0),('uptime',15),
                          ('cpu',[0]*8),('array_stat',[1]*11)]:
            data=copy.deepcopy(self.rows)
            data[4][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                reduce_frames(data)

    def test_member(self):
        for i in (0,2,6):
            data=copy.deepcopy(self.rows)
            data[-1]['members'][1]['stat'][i]=1
            with self.subTest(index=i),self.assertRaises(ValueError):
                reduce_frames(data)
