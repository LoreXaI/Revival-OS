from collections import Counter
import io
import unittest

from adapters import physical
from adapters.k5_ethernet import (
    HERE, add_physical, additions, check_tables, plan, session, tables,
)
from adapters.k5_ethernet.validate import evaluation
from adapters.physical.calibrate import tsv
from dataset import Campaign, audit, decode


class EthernetAcquisitions(unittest.TestCase):
    def setUp(self):
        self.rows = physical.observations() + additions()
        self.links = decode((HERE/'sources.json').read_bytes())['intervals']

    def test_acquisitions(self):
        joined = check_tables(tables(), self.rows, self.links)
        self.assertEqual(joined, dict(native=18, coalescence=42, tcp=84,
                                     duplicate_windows=42, new_complete=18))
        groups = plan()['series']
        self.assertEqual(groups['1'][2:], groups['7'][2:])
        self.assertNotEqual(groups['1'][0], groups['7'][0])
        self.assertTrue(all('cpu_ms_MiB' not in x['window']['metrics']
                            for x in additions()))

    def test_deduplicate_by_session_and_interval(self):
        data = tables()
        data['coalescence'][0] = data['coalescence'][-6]
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            check_tables(data, self.rows, self.links)
        sid = session(plan()['series']['1'][0])
        self.links[sid][0]['duration_ns'] += 1
        with self.assertRaisesRegex(ValueError, 'interval'):
            check_tables(tables(), self.rows, self.links)

    def test_socket_mismatch(self):
        data = tables()
        data['tcp'][0]['bytes_sent'] = '0'
        with self.assertRaisesRegex(ValueError, 'TCP delta'):
            check_tables(data, self.rows, self.links)
        data = tables()
        data['tcp'].pop()
        with self.assertRaisesRegex(ValueError, 'TCP pair'):
            check_tables(data, self.rows, self.links)

    def test_additive_migration_and_stops(self):
        original, extended = Campaign(), Campaign()
        physical.add_physical(original)
        add_physical(extended)
        audit(extended.data)
        extended.freeze()
        for table, rows in original.data.items():
            self.assertEqual(rows, extended.data[table][:len(rows)])
        self.assertEqual(len(extended.data['decisions']), 0)
        self.assertEqual(Counter(x['status'] for x in extended.data['runs']),
                         Counter(success=95, guard_stop=4))
        for x in extended.data['runs'][76:]:
            self.assertEqual(x['split'], 'validation')
        stop = [x for x in additions() if x['status'] == 'guard_stop']
        self.assertEqual([x['stop_reason'] for x in stop],
                         ['unhandled-increased', 'unhandled-cleared'])
        self.assertEqual([x['context']['session_unhandled_states'] for x in stop],
                         [[0, 45], [45, 0]])
        for x in stop:
            self.assertNotIn('useful_bytes', x['outcome'])
            self.assertTrue(x['outcome']['censored'])

    def test_external(self):
        rows = list(evaluation())
        self.assertEqual(len(rows), 54)
        self.assertEqual(set(x['series'] for x in rows), set(plan()['external_validation']))
        for x in rows:
            self.assertEqual(x['n'], 2 if x['series']=='6' and x['load'].endswith('-8') else 3)
            if x['metric']=='throughput_Bps':
                self.assertEqual(x['pairs_vs_first'], x['predicted_ties'])
        result = io.StringIO()
        tsv(iter(rows), result)
        self.assertEqual((HERE/'validation.tsv').read_text(), result.getvalue())
