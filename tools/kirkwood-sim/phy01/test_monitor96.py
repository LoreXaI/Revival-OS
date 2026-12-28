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


class Plateau(unittest.TestCase):
    def setUp(self):
        self.data = [fixture() for _ in range(3)]
        for idx,w in enumerate(self.data):
            for f in w:
                f["uptime"] += 30*idx
                f["uptime_end"] += 30*idx
                if idx != 1:
                    f.update(sync_action="idle",sync_speed=None,sync_completed="none",done_kib=None,total_kib=None)

    def test_isolated(self):
        from .plateau import isolated
        result = isolated(*self.data)
        self.assertFalse(result["above_ten"])
        self.assertEqual(result["background_sensitivity_ms_per_MiB"],[0,0])
        lo,hi=result["solo"]["endpoint_bounds_MiB_s"]
        self.assertLess(lo,1)
        self.assertGreater(hi,1)
        self.assertEqual(result["solo"]["first_half_MiB_s"],1)
        self.assertFalse(result["solo"]["target_40s"])

    def test_drift(self):
        from .plateau import isolated
        for key,bad in (("array_diskseq",12),("boot_sha256","b"*64),("sync_speed_max","200000 (local)")):
            data=copy.deepcopy(self.data)
            for s in data[-1]:
                s[key]=bad
            with self.assertRaises(ValueError):
                isolated(*data)

    def test_net(self):
        from .plateau import epoch
        samples = self.data[1]
        for i,s in enumerate(samples):
            s.update(smb_nfs_connections=[0,0], eth0_net_dev=[i]*16)
            s["irq"]["storage"]=10*i
        row = epoch(samples)
        self.assertEqual(row["net_dev_delta"],[2]*16)
        self.assertEqual(row["irq_groups"]["storage"],20)
        self.assertIsNone(row["softirq_groups"]["cesa"])
        samples[1]["smb_nfs_connections"]=[0,1]
        with self.assertRaises(ValueError):
            epoch(samples)

    def test_primary(self):
        from .plateau import screen
        before,solo,after = [],[],[]
        for n, w in enumerate([before]*2+[solo]*9+[after]*2):
            s=copy.deepcopy(self.data[1 if w is solo else 0][1])
            s.update(uptime=n*5.1,uptime_end=n*5.1+.05,smb_nfs_connections=[0,0],eth0_net_dev=[n]*16)
            if w is solo:
                s.update(done_kib=n*5000)
            for d in s["members"]:
                d["stat"][2]=n*10000
            s["cpu"]=[n*t for t in s["cpu"]]
            w.append(s)
        self.assertTrue(screen(before,solo,after)["primary_metrics_complete"])
        self.assertFalse(screen(before,solo[:1]+solo[-2:],after)["primary_metrics_complete"])
        solo[-1]["uptime"]=solo[0]["uptime"]+40
        self.assertFalse(screen(before,solo,after)["primary_metrics_complete"])
        after[0]["cpu"][0]=0
        with self.assertRaises(ValueError):
            screen(before,solo,after)


class Increments(unittest.TestCase):
    def test_logical_vs_physical(self):
        from .plateau import timeline
        data = fixture()
        for i, row in enumerate(data):
            row["eth0_net_dev"] = [100*i] + [0]*7 + [300*i] + [0]*7
        first, last = timeline(data)
        self.assertEqual(first["network_bytes"], [100, 300])
        self.assertEqual(first["start_s"], 0)
        self.assertEqual(last["end_s"], 20)
        self.assertEqual(last["logical_MiB_s"], 1)
        self.assertEqual(last["kernel_endpoint_KiB_s"], 2048)
        self.assertEqual(first["members"][0]["read_sectors"], 20500)
        data[1]["eth0_net_dev"][0] = 900
        with self.assertRaises(ValueError):
            timeline(data)

    def test_zero_progress_in_one_interval(self):
        from .plateau import timeline
        data = fixture()
        data[1]["done_kib"] = 0
        self.assertEqual([x["logical_MiB_s"] for x in timeline(data)], [0,2])

    def test_inter_window_writes(self):
        from .plateau import transition
        a, b, _ = fixture()
        b["members"][0]["stat"][4:7] = [2,0,4]
        delta = transition(a,b)
        self.assertEqual(delta["members"][0]["write_sectors"],4)
        self.assertEqual(delta["array"]["write_sectors"],0)
        self.assertIsNone(delta["members"][0]["flush_ios"])
        with self.assertRaises(ValueError):
            transition(b,a)
