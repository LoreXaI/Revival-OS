import json
from unittest import TestCase
from . import check, matrix, network, score, tcp, offered


class TestReduction(TestCase):
    def test_guest_and_physical_are_distinct(self):
        report = score.report()
        self.assertFalse(report['fit_allowed'])
        a, b = report['independent_guest']
        self.assertTrue(a['passed'] and b['passed'])
        self.assertNotEqual(a['id'], b['id'])
        old = report['retrospective_only_92']
        self.assertEqual([x['id'] for x in old['windows']], ['a8','b1-r3','b2','a2'])
        self.assertEqual([x['time_pass'] for x in old['windows']], [True,True,False,False])
        self.assertTrue(all(x['directional'] for x in old['pairs']))
        self.assertEqual([x['sign_correct'] for x in old['pairs']], [True,False])

    def test_reject_inconsistent_receipt(self):
        for key, value in [('peak_reads',2), ('fit_allowed',True), ('max_gap_ns',1)]:
            rows = network._read('live-92-v1/physical')['admitted']
            rows[-1][key] = value
            with self.assertRaises(ValueError):
                score.compare(rows)

    def test_check_guest(self):
        actual = check.report(score.PUBLIC)
        self.assertTrue(all(x['passed'] for x in actual['continuity'].values()))
        self.assertTrue(all(x['slowdown'] and not x['within_005']
                            for x in actual['interference'].values()))
        for rate, parts in zip(actual['MiB_s'],actual['descriptive_client_ns'],strict=True):
            self.assertEqual(49e9/sum(parts.values()),rate)

    def test_tmpfs(self):
        tested = check.report(score.PUBLIC, True)
        self.assertEqual(tested['scope'],'tmpfs')
        self.assertTrue(all(x['passed'] for x in tested['continuity'].values()))
        self.assertTrue(all(x['slowdown'] and not x['within_005']
                            for x in tested['interference'].values()))

    def test_tcp(self):
        t = tcp.report()
        self.assertEqual(t['signatures85']['rx']['total_retrans'],66)
        self.assertEqual(t['signatures85']['tx']['receiver_ooo'],207)
        self.assertEqual(t['window7']['after_duplicate_ns'],45105)
        self.assertNotIn(t['igb']['peak']['read'],t['igb']['reads_with_holes'])
        self.assertEqual(t['b2']['repeat_mean_B'],1448)

    def test_offered(self):
        d = json.loads((score.PUBLIC/'offered.json').read_bytes())
        self.assertEqual(offered.contrast(d['rows']), d['sensitivity'])
        self.assertEqual(len(d['rows']), len(list(offered.points())))
        for x in d['sensitivity']:
            self.assertFalse(x['all_inversions'])
        p,q = d['posthoc_nfs_high'][1],d['posthoc_nfs_high'][-1]
        self.assertEqual((p['cap'],q['cap']), (41,None))
        for a,b in zip(p['windows'][-3:],q['windows'][-3:],strict=True):
            self.assertEqual(a['smb_B'],b['smb_B'])
            self.assertEqual(a['nfs_B']-b['nfs_B'],131072)
        # Inject a collapse and require detection only if every interval agrees.
        from copy import deepcopy
        rows = deepcopy(d['rows'])
        for w in rows[-1]['windows'][:2]:
            w['rival_B'] = 1
        self.assertFalse(offered.contrast(rows)[-1]['over_free'])
        rows[-1]['windows'][-1]['rival_B'] = 1
        self.assertTrue(offered.contrast(rows)[-1]['over_free'])
        with self.assertRaises(ValueError):
            offered.contrast(rows[:-1])

    def test_population(self):
        data = json.loads((score.PUBLIC/'matrix.json').read_bytes())
        rows = data['cases']
        self.assertEqual(len(rows), 125)
        self.assertEqual(len(rows), len(list(matrix.design())))
        pairs = matrix.compare(rows)
        self.assertEqual(len(pairs),36)
        self.assertEqual(pairs,data['contrasts_8_to_1'])
        for r in rows:
            self.assertEqual(sum(r['path_us'].values()),r['duration_us'])
            self.assertEqual(sum(r['cpu_by_context_us'].values()),r['duration_us'])
            self.assertEqual(sum(r['cpu_by_actor_us'].values())+r['cpu_by_context_us'].get('idle',0),
                             r['duration_us'])
