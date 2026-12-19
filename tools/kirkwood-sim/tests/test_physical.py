"""Public snapshot, split isolation and aggregate regression tests. No raw archive needed."""
import unittest
from collections import Counter
import json
from hashlib import sha256

from adapters.physical import HERE, NS, add_physical, observations, sessions
from adapters.physical.calibrate import fit, replicas, validate
from adapters.physical.extract import differences, unique


class Physical(unittest.TestCase):
    def setUp(self):
        self.rows = observations()

    def test_coverage(self):
        by_family = Counter(sessions()[x['session']][1] for x in self.rows)
        self.assertEqual(by_family, dict(observer=14, mac=18, tcp=26, daily=1, md=15, samba=2))
        stopped = [x for x in self.rows if x['status'] != 'success']
        self.assertEqual([x['stop_reason'] for x in stopped], ['heartbeat-expired']*2)
        for x in stopped:
            self.assertLess(x['coverage_ns'], 9*NS)
            self.assertNotIn('useful_bytes', x['outcome'])
            self.assertTrue(x['outcome']['censored'])
        tcp = [x for x in self.rows if sessions()[x['session']][1] == 'tcp']
        self.assertEqual(Counter(x['config']['tx_usec'] for x in tcp), {0:6, 32:6, 64:6, 128:8})
        self.assertTrue(all(x['config']['rx_usec'] == 250 for x in tcp))

    def test_endpoints(self):
        unmatched = regressions = 0
        for x in self.rows:
            w = x['window']
            if 'unmatched_intervals' in w['flags']:
                unmatched += 1
                den = w['denominators']
                self.assertGreater(den['counter_ns'], den['client_ns'])
                self.assertNotIn('cpu_ms_MiB', w['metrics'])
                self.assertNotIn('cpu_ns', x['outcome'])
            if 'tx_bytes_regression' in w['flags']:
                regressions += 1
                self.assertNotIn('tx_bytes', w['raw_deltas'])
        self.assertEqual((unmatched, regressions), (56, 12))
        self.assertEqual(differences({'unhandled':12}, {'unhandled':2}), {})
        with self.assertRaises(ValueError):
            differences({'irq':12}, {'irq':2})
        with self.assertRaises(ValueError):
            unique([('irq',1), ('irq',2)])

    def test_fit_isolation(self):
        model = fit(self.rows)
        valid = list(validate(self.rows, model))
        self.assertEqual(len(valid), 72)
        self.assertAlmostEqual(valid[0]['mape_pct'], 13.2010525, places=5)
        self.assertFalse(any('231138' in r['session'] for r in valid))
        self.assertTrue(any(r['inversions'] for r in replicas(self.rows)))
        for x in self.rows:
            if sessions()[x['session']][0] != 'train' or x['context'].get('session_aborted'):
                x['window'] = {}
        self.assertEqual(model, fit(self.rows))

    def test_storage_and_software(self):
        samples = []
        for x in self.rows:
            if x['session'].startswith('md-'):
                raw = x['window']['raw_deltas']
                self.assertEqual(x['config']['sata_count'], 0)
                self.assertEqual(raw['check_kib'] > 0, x['load'].startswith('check'))
                self.assertLess(x['coverage_ns'], x['duration_ns'])
            elif x['session'].startswith('gnutls-'):
                samples.append(x['window']['metrics']['thread_median_ns'])
        profile = json.loads((HERE.parents[1]/'profiles/costs.json').read_text())
        self.assertEqual(set(samples), set(profile['software']['cpu_ns_per_8MiB']))

    def test_public_inputs(self):
        self.assertEqual(sha256((HERE/'sources.json').read_bytes()).hexdigest(),
                         '4321a10213ba85226b470da988faa0845543ecb5f84c541b4205e00405a7b382')
        from dataset import Campaign, audit
        c = Campaign()
        add_physical(c)
        audit(c.data)
        self.assertFalse(c.data['decisions'])
        self.assertEqual(len(c.data['runs']), len(self.rows))
