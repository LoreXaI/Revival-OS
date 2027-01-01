"""Run here with python3 -B ata_test.py. Offline. No device or guest access."""
import unittest

import ata


class Ledger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = ata.replay()
        cls.rows = cls.report['one_role']

    def test_pins_and_guest(self):
        rows = self.report['guest']['rows']
        self.assertEqual(len(rows),20)
        for bad in (rows[:-1], rows+[rows[0]], [r.replace('d400000002','d400000001') for r in rows],
                    [r.replace('standby trial 90','standby trial 0') for r in rows],
                    [r.replace('85062c','85060c') if 'power builtin' in r else r for r in rows]):
            with self.assertRaises(ValueError):
                ata.guest(bad)
        with self.assertRaises(ValueError):
            ata.checked('ata-sat16.json',b'{}')

    def test_migration(self):
        turns = self.report['migration']
        self.assertEqual(len(turns),6)
        self.assertEqual(sum(r['calls'] for r in turns.values()),27)
        self.assertEqual(turns['start']['synthetic_weight'],dict(cdb=46,d0=9))
        self.assertEqual(turns['lost']['synthetic_weight'],dict(cdb=51,d0=10))
        probes = turns['lost']['probes']
        for bad in (probes[:-1], probes+probes, [s.replace('-t long','-t short') for s in probes],
                    [s.replace('sdc','sdb') for s in probes]):
            with self.assertRaises(ValueError):
                ata.turn_budget('lost',bad)

    def test_timing_is_not_a_command_count(self):
        physical = self.report['physical_h3']
        self.assertIsNone(physical['cdb'])
        self.assertIsNone(physical['d0'])
        self.assertEqual(physical['running']['windows'],10)
        self.assertEqual(physical['running']['ticks']['power_probe_ticks'],3602)
        self.assertEqual([r['power_probes'] for r in physical['running']['counters']],[95,95])
        self.assertEqual([r['smart_attempts'] for r in physical['transition']['counters']],[1,0])
        with self.assertRaises(ValueError):
            ata.h3(dict(p1='wrong'))

    def test_boundary_and_running(self):
        self.assertEqual(ata.budget(power=4, admit=5, before=1,start=1,
                                    terminal=1,after=1),dict(cdb=46,d0=9))
        self.assertEqual(ata.budget(standby=1),dict(cdb=1,d0=0))
        for bad in [dict(power=-1),dict(start=True),dict(timeout=1)]:
            with self.assertRaises(ValueError):
                ata.budget(**bad)
        self.assertEqual(len(self.rows),90)
        for mode, cdb, d0 in [('C120',216,17),('AB',231,20),('REF',189,14)]:
            row=self.rows['30-steady-'+mode]
            self.assertEqual(row['cdb'],[cdb,cdb+2])
            self.assertEqual(row['d0'],[d0,d0])
            self.assertEqual(row['peer_d0'],[2,2])
            self.assertEqual(row['edge_defer_phases'],0)

    def test_joint_outages_and_finish(self):
        for period, stale in [(30,14),(32,20),(33,23)]:
            row=self.rows[f'{period}-stop2-C120']
            self.assertEqual(row['publication_expired_s'],[stale,stale])
            self.assertEqual(row['thermal_expired_s'],[0,0])
            self.assertEqual(self.rows[f'{period}-skip3-C120']['thermal_expired_s'],[0,0])
            self.assertGreater(self.rows[f'{period}-both14-C120']['thermal_expired_s'][0],0)
        row=self.rows['30-skip3-C120']
        self.assertEqual(row['edge_defer_phases'],30)
        self.assertEqual(row['eligible_edge_cdb'],[247,249])
        self.assertEqual(row['eligible_edge_d0'],[18,18])
        self.assertEqual(row['eligible_edge_finish_s'],[2100,2100])
        # Do not multiply independent minima/maxima.
        self.assertEqual(self.rows['33-skip3-C120']['edge_defer_phases'],15)


if __name__ == '__main__':
    unittest.main()
