"""Physical GETs and synthetic boundaries for tree worker identity."""
import unittest

import timed as t
import matched


class Scheduled(unittest.TestCase):
    def test_paired_work(self):
        data = matched.validate(t.PROBE.parent / matched.RUNS[12])
        self.assertEqual(len(data['windows']), 6)
        self.assertEqual(len(data['tcp']), 12)
        for w in data['windows']:
            self.assertEqual(w['status'], 'success')
            self.assertEqual(w['smb_verified_bytes'], 48*t.k.MIB)
            self.assertEqual(w['nfs_offer_Bps'], 8*t.k.MIB)
            x = w['cesa_trial']
            self.assertIsNone(x['nfs_target_bytes'])
            self.assertEqual(x['completed_gets'], 3)
            self.assertTrue(x['worker']['same_tree_worker'])
            self.assertEqual(w['worker_cpu_ns'], x['worker']['worker_cpu_ns'])
            self.assertEqual(x['worker']['guaranteed_application_ns'], 60*t.k.NS)
            self.assertTrue(all(a['digest_match'] for a in x['actions']))

    def test_worker_brackets(self):
        a = matched.point(dict(user=17, system=3, minflt=1, majflt=0, rss_kib=None,
                               clk_tck=100, send_ns=12, reply_ns=15, uptime_ns=200, uptime_end_ns=211))
        b = dict(a, user=43, system=4, minflt=6, rss_kib=120, uptime_ns=400, uptime_end_ns=401,
                 send_ns=60*t.k.NS+30, reply_ns=60*t.k.NS+40)
        row = dict(start_ns=19, useful_ns=60*t.k.NS)
        w = matched.worker(a, matched.point(b), row)
        self.assertEqual(w['worker_cpu_ns'], 270_000_000)
        self.assertEqual((w['minor_faults'], w['major_faults']), (5, 0))
        self.assertIsNone(w['first']['rss_kib'])
        self.assertEqual(w['last']['rss_kib'], 120)
        self.assertIsNone(matched.worker(a, None, row)['worker_cpu_ns'])
        with self.assertRaises(ValueError):
            matched.worker(dict(a, reply_ns=20), b, row)
        with self.assertRaises(ValueError):
            matched.worker(a, dict(b, user=1), row)

    def test_complete_gets(self):
        plan = matched.schedule()[1]
        actions = []
        for i, t0 in enumerate(plan['get_offsets_s'], 1):
            sent = t0*t.k.NS
            actions.append(dict(slot=i, planned_ns=sent, decision='submit', sent_ns=sent,
                                flushed_ns=sent+1, lateness_ns=0, pull_begin_ns=sent+2,
                                first_submit_ns=sent+3, first_recv_ns=sent+4, first_sink_ns=sent+5,
                                last_sink_ns=sent+6, pull_end_ns=sent+7, get_duration_ns=7,
                                verified_ns=sent+8, max_active_sink_gap_us=1, peak_outstanding_bytes=122880,
                                credit_blocked_checks=0, local_bytes=matched.SIZE, digest_match=True,
                                read_lengths={'122880':136, '65536':1}))
        row = dict(start_ns=0, status='success', censored=False, smb_verified_bytes=48*t.k.MIB)
        ev = dict(read_full_completions_in_window=408,
                  operations=[dict(event='encrypt', bytes=122960, count=408),
                              dict(event='encrypt', bytes=65616, count=3)])
        x = matched.trial(plan, 1, row, ev, actions, dict(worker_cpu_ns=10), None)
        self.assertTrue(x['schedule_met'])
        self.assertEqual(x['completed_gets'], 3)
        ev['operations'][-1]['count'] = 2
        with self.assertRaises(ValueError):
            matched.trial(plan, 1, row, ev, actions, dict(worker_cpu_ns=10), None)

    def test_missed_slot(self):
        plan = matched.schedule(pilot=True)[0]
        self.assertEqual(plan['planned_bytes'], 48*t.k.MIB)
        self.assertEqual(matched.schedule(reduced=True)[0]['planned_bytes'], 32*t.k.MIB)
        given = dict(slot=1, planned_ns=2*t.k.NS, decision='dispatch_late')
        row = dict(start_ns=0, status='incomplete')
        x = matched.trial(plan, 1, row, None, [given], {}, None)
        self.assertIsNone(x['nfs_target_bytes'])
        self.assertFalse(x['schedule_met'])
        self.assertIsNone(x['actions'][0]['local_bytes'])
        with self.assertRaises(ValueError):
            matched.trial(plan, 1, dict(row, status='success'), None, [given], {}, None)


if __name__ == '__main__':
    unittest.main()
