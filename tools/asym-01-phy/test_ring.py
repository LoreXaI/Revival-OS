import unittest
from ring import cadence

class Rings(unittest.TestCase):
    def test_batch(self):
        starts=[i*10000000 for i in range(512)]
        tx=dict(position=1,profile='burst',planned_ring=128,status='ok',mib=256,
                block_bytes=65536,bytes_enqueued=2**28,begin_ns=0,batch_start_ns=starts,
                blocks_done_ns=[s+d for s in starts for d in range(8)],
                tcp_info_before=None,tcp_info_after_receiver=None,half_close_ns=5120000000)
        self.assertEqual(cadence(tx,1)['batch_ms']['99'],10)
        for k,v in [('position',3),('planned_ring',256),('status','timeout'),
                    ('batch_start_ns',starts[1:]),('batch_start_ns',[0,9999999]+starts[2:])]:
            with self.assertRaises(ValueError):
                cadence(tx|{k:v},1)
