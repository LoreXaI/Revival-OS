# SPDX-License-Identifier: GPL-2.0-or-later
"""Small synthetic archive following the passive 96 sampler and OPT-01 wire."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

import plateau as p


def frame(i):
    active = 0 <= i <= 8
    j = min(8, max(0, i))

    def member(k):
        stat = [0]*17
        stat[0], stat[1], stat[2], stat[3] = 640*j, 120*j, 163840*j, 2400*j
        stat[8], stat[9], stat[10] = int(i == 1), 2000*j, 2400*j
        stat[15], stat[16] = int(i > 1), 20*int(i > 1)
        return dict(name=f'd{k}', diskseq=k, stat=stat, temperature_c=28, fresh=True, state='in_sync')

    return dict(uptime=60+5*i-40*(i < 0), uptime_end=60+5*i-40*(i < 0)+.05, boot_sha256='same', discarded_passive_rc=0,
                array_diskseq=3, array_stat=[0]*17, members=[member(1), member(2)],
                cpu=[0, 0, (i+2)*200, (i+2)*300, 0, 0, 0, 0],
                processes=[dict(pid=10, start=1, comm='md0_raid1', user=0, system=(i+2)*125)],
                irq=dict(storage=1280*j, eth=9, total=1300*j), mem_available_kib=400000-8192*active,
                sync_action='check' if active else 'idle', sync_min=0, sync_max='max',
                sync_speed_max=p.NATIVE[3], sync_speed_min=p.NATIVE[2],
                sync_speed=16000, done_kib=j*81920, total_kib=2000000,
                coherent=True, guard_verified=True, smb_nfs_connections=[0, 0], forced_shutdown=0,
                ext4_errors=0, degraded=0, mismatch_cnt=0)


class PlateauTest(unittest.TestCase):
    def setUp(self):
        self.rows = [frame(i) for i in range(-2, 11)]
        self.plan = dict(campaign='RAID1-OPT-02', variant='REF', samples=[2, 9, 2], identity='same',
                         live_note=p.RAID_NOTES['REF'], concurrent_client=False, limits_change=False,
                         clean_republication_limit_per_passive_snapshot=1, campaign_plan_sha256=p.FREEZE)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'raid1-opt-02-ref-solo-01'
        self.root.mkdir()

    def archive(self):
        gate = dict(plan=self.plan, id=self.root.name, authorizes_load=True, authorization=True,
                    bench_stop_confirmed=True, a_freeze_sha256=p.FREEZE)
        ctrl = dict(verified=True, final='cancelled_verified', status=0, issues=[], stop_reasons=['STOP'],
                    measurement=dict(mdstat_MiB_s=16, global_busy_ms_per_check_MiB=25))
        result = dict(remote_cleanup_verified=True, timing_eligible=True, state='released')
        for name, obj in [('gate', gate), ('controller', ctrl), ('result', result)]:
            (self.root/(name+'.json')).write_text(json.dumps(obj))
        for name, frames in [('idle-before', self.rows[:2]), ('idle-after', self.rows[-2:]),
                             ('check', self.rows[2:-2])]:
            (self.root/(name+'.jsonl')).write_text(''.join(json.dumps(f)+'\n' for f in frames))
        wire = ('ARMED 16000\nGO 16000\nACK 17000\nREADY 59000\nSTOP 101000\nCANCEL 101000\n'
                'RELEASE 102000\nFINAL 103000 cancelled_verified\n')
        (self.root/'events').write_text(wire)
        (self.root/'events.pc').write_text(''.join('1 '+s for s in wire.splitlines(True)))
        (self.root/'hooks.log').write_text('')
        manifest = self.root/'manifest.json'
        files = {f.name: sha256(f.read_bytes()).hexdigest() for f in self.root.iterdir() if f != manifest}
        manifest.write_text(json.dumps(files))
        return sha256(manifest.read_bytes()).hexdigest()

    def test_one_proven_turnover(self):
        plan = dict(opening_publication_recovery=p.opening.POLICY,
                    source_sha256={'opening-passive96.py': p.opening.SAMPLER_PIN})
        codes = [0]*13
        codes[5] = 52
        p.validate_discards(plan, 'LDMIA-U', codes)
        for tag, scope in [('REF', plan), ('LDMIA-U', {}), ('LDMIA-U', dict(plan, source_sha256={}))]:
            with self.assertRaises(ValueError):
                p.validate_discards(scope, tag, codes)
        for idx, rc in ((0, 52), (2, 52), (12, 52), (5, 117), (6, 74), (8, 114), (9, 52)):
            invalid = codes.copy() if idx >= 3 else [0]*13
            invalid[idx] = rc
            with self.assertRaises(ValueError):
                p.validate_discards(plan, 'LDMIA-U', invalid)

    def test_summary(self):
        pin = self.archive()
        out = p.summary(self.root, pin, 'REF')
        t = out['total']
        self.assertEqual(t['dose_MiB'], 640)
        self.assertEqual(t['storage_irq_s'], 256)
        self.assertEqual(t['members'][0]['flushes'], 1)
        self.assertEqual(t['members'][1]['mean_queue'], .48)
        self.assertEqual(t['worker_ticks']['md0_raid1']['system'], 1000)
        self.assertIsNone(t['worker_ticks']['md0_resync'])
        self.assertEqual(out['mem_available_KiB']['active_min'], 391808)
        self.assertEqual(out['mem_available_KiB']['post_minus_pre'], 0)
        self.assertIsNone(out['deviation_from_cap_pct'])
        with self.assertRaises(ValueError):
            p.summary(self.root, pin, 'C4')
        (self.root/'hooks.log').write_text('changed')
        with self.assertRaises(ValueError):
            p.summary(self.root, pin, 'REF')

    def test_cap(self):
        self.plan.update(limits_change=True, cap_kib_s=32768)
        for f in self.rows[2:-2]:
            f['sync_speed_max'] = '32768 (local)'
        pin = self.archive()
        out = p.summary(self.root, pin, 'REF', 32768)
        self.assertEqual(out['deviation_from_cap_pct'], -50)
        self.assertEqual(out['total']['rate_MiB_s'], 16)
        for cap in (None, 16384):
            with self.assertRaises(ValueError):
                p.summary(self.root, pin, 'REF', cap)

    def test_limits(self):
        for index in (0, 4, -1):
            rows = [dict(f) for f in self.rows]
            rows[index]['sync_speed_max'] = '200000 (local)'
            with self.assertRaises(ValueError):
                p.validate_limits(rows[:2], rows[2:-2], rows[-2:], None)

    def test_pair(self):
        for tag in p.TAGS:
            algo, *extras = tag.split('-')
            plan = dict(live_notes=dict(raid1=p.RAID_NOTES['U' if 'U' in extras else algo],
                                        md_mod=p.MD_R if 'R' in extras else p.MD_REF))
            p.module_notes(plan, tag)
            for other in set(p.TAGS)-{tag}:
                with self.subTest(tag=tag, other=other), self.assertRaises(ValueError):
                    p.module_notes(plan, other)

    def test_missing(self):
        self.rows[4]['processes'][0]['start'] += 10
        del self.rows[5]['mem_available_kib']
        out = p.summary(self.root, self.archive(), 'REF')
        self.assertIsNone(out['total']['worker_ticks']['md0_raid1'])
        self.assertIsNone(out['mem_available_KiB']['active_min'])

    def test_counter_and_guard_veto(self):
        for k, v in [('mismatch_cnt', 1), ('guard_verified', False), ('done_kib', 0),
                     ('smb_nfs_connections', [1, 0]), ('irq', dict(storage=0, eth=1, total=50000))]:
            rows = [dict(f) for f in self.rows[2:-2]]
            rows[5][k] = v
            with self.subTest(field=k), self.assertRaises(ValueError):
                p.reduce_frames(rows)


if __name__ == '__main__':
    unittest.main()
