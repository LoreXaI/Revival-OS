"""Offline-only checks with invented values. No NAS or credential access."""
import copy
import unittest
from .monitor96 import reduce_window


def fixture():
    records = []
    for i in range(3):
        records.append(dict(
            uptime=10*i, uptime_end=10*i+.10, boot_sha256="a"*64,
            guard_verified=True, forced_shutdown=0, sync_min=0, sync_max="max",
            sync_action="check", coherent=True, done_kib=i*10240, total_kib=100000,
            sync_completed="0 / 200000", sync_speed=2048, sync_speed_min="1000 (system)",
            sync_speed_max="200000 (system)", degraded=0, mismatch_cnt=0, ext4_errors=0,
            cpu=[50*i,0,90*i,800*i,40*i,0,20*i,0], irq=dict(total=i*600),
            softirq=dict(total=i*700), array_diskseq=5,
            array_stat=[10*i,0,40*i,20*i,0,0,0,0,0,300*i,400*i],
            members=[dict(diskseq=n, state="in_sync", fresh=True,
                     stat=[100*i,0,(20480+20)*i,700*i,0,0,0,0,0,600*i,900*i])
                     for n in (2,3)]))
    return records


class TestReduction(unittest.TestCase):
    def test_check(self):
        r=reduce_window(fixture())
        self.assertEqual((r["mdstat_MiB_s"],r["kernel_median_MiB_s"],r["checkpoint_sectors"]),(1,2,0))
        self.assertEqual((r["busy_pct"],r["iowait_pct"],r["softirq_pct"]),(16,4,2))
        self.assertEqual((r["balance_error_pct"],r["global_busy_ms_per_check_MiB"]),(0,160))
        self.assertEqual(r["members"][1]["read_ms_per_io"],7)
        self.assertTrue(r['diagnostic_only'])

    def test_idle(self):
        frames=fixture()
        for f in frames:
            f.update(sync_action='idle',sync_speed=None,sync_completed='none',done_kib=None,total_kib=None)
        r=reduce_window(frames)
        self.assertIsNone(r["mdstat_MiB_s"])
        self.assertNotIn("global_busy_ms_per_check_MiB",r)

    def test_stalled(self):
        frames=fixture()
        for f in frames:
            f['done_kib']=0
            f['members'][0]['stat'][2]=0
        r=reduce_window(frames)
        self.assertTrue(r["member_stalled"])
        self.assertEqual(r["stalled_segments"],2)
        self.assertIsNone(r["global_busy_ms_per_check_MiB"])

    def test_veto(self):
        orig=fixture()
        for key,bad in dict(boot_sha256='b'*64,forced_shutdown=1,sync_min=1,sync_max='3',
                            sync_action='repair',guard_verified=False,coherent=False,
                            degraded=1,ext4_errors=1,mismatch_cnt=1,array_diskseq=12,
                            sync_speed_max='200000 (local)',sync_speed_min='200000 (system)',
                            uptime_end=21,uptime=.1,done_kib=30000,sync_completed='none',
                            cpu=[-1]*8,irq=dict(total=1700),softirq=dict(total=1700)).items():
            with self.subTest(field=key):
                frames=copy.deepcopy(orig)
                frames[1][key]=bad
                with self.assertRaises(ValueError):
                    reduce_window(frames)
        for key,bad in dict(diskseq=14,state='missing',fresh=False,stat=[-1]*11).items():
            with self.subTest(field=key):
                frames=copy.deepcopy(orig)
                frames[1]['members'][1][key]=bad
                with self.assertRaises(ValueError):
                    reduce_window(frames)
        with self.assertRaises(ValueError):
            reduce_window(orig[:1])
