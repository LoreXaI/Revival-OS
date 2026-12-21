import unittest

from eth06.repeats import MIB, ORDERS, series


def examples():
    blocks = []
    for i, order in enumerate(ORDERS, 1):
        block = dict(manifest_sha256=f'{i:064x}', block=i, fit_allowed=False,
                     windows=[])
        for direction in (('TX','RX') if i % 2 else ('RX','TX')):
            letters = order if direction == 'TX' else order[::-1]
            for slot, arm in enumerate(letters, 1):
                flows = []
                for j in range(2 if arm == 'B' else 1):
                    n = 1 if j == 1 else 0
                    flows.append(dict(bytes_acked=(32 if arm == 'C' else 16)*MIB,
                                      total_retrans=n, bytes_retrans=376*n,
                                      data_segs_out=12000, dsack_dups=n,
                                      total_rto=0, peer_ooo=0))
                block['windows'].append(dict(direction=direction, arm=arm,
                                             slot=slot, flows=flows,
                                             busy_ticks=160, all_ticks=880, ge0_irq=500))
        blocks.append(block)
    return blocks


class Review(unittest.TestCase):
    def test_denominators(self):
        r = series(examples())
        self.assertIs(r['fit_allowed'], False)
        self.assertIs(r['promotion'], False)
        for d in ('TX','RX'):
            a = r['paired'][d]['B-A']
            self.assertEqual(a['segments_per_ack_MiB']['deltas'], [1/32]*4)
            self.assertEqual(a['cpu_ns_per_MiB']['median'], -50_000_000)
            self.assertEqual(r['paired'][d]['B-C']['cpu_ns_per_MiB']['ties'], 4)
            self.assertAlmostEqual(r['rows'][d][2]['B']['segments_per_10000'], 10000/24000)

    def test_each_connection_has_its_own_tail(self):
        blocks = examples()
        dual = blocks[0]['windows'][1]['flows']
        dual[0]['data_segs_out'] = 11776
        dual[1]['data_segs_out'] = 11777
        x, y = series(blocks)['rows']['TX'][0]['B']['by_socket']
        self.assertEqual((x['continuous'], x['burst']), (11587, 11776))
        self.assertEqual((x['sent_minus_burst'], y['sent_minus_burst']), (0, 1))
        self.assertEqual((x['net_minus_burst'], y['net_minus_burst']), (0, 0))

    def test_incomplete_or_reused(self):
        blocks = examples()
        with self.assertRaises(ValueError):
            series(blocks[:-1])
        blocks[-1]['manifest_sha256'] = blocks[0]['manifest_sha256']
        with self.assertRaises(ValueError):
            series(blocks)

    def test_mixed_schedule_or_invalid_counters(self):
        for k, v in [('direction','RX'), ('slot',3), ('arm','B'), ('busy_ticks',881),
                     ('ge0_irq',True), ('flows',[])]:
            blocks = examples()
            blocks[0]['windows'][0][k] = v
            with self.subTest(field=k), self.assertRaises(ValueError):
                series(blocks)
        for k, v in [('bytes_acked',17*MIB), ('total_retrans',-1), ('bytes_retrans',1448)]:
            blocks = examples()
            blocks[0]['windows'][0]['flows'][0][k] = v
            with self.subTest(field=k), self.assertRaises(ValueError):
                series(blocks)
