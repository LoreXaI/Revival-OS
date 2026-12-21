# SPDX-License-Identifier: GPL-3.0-or-later
"""Only the four sealed QK-01 storage baselines use this task layout."""
import json
from unittest import TestCase
from .event_cost import PRICES, report


class EventPath(TestCase):
    def setUp(self):
        self.prices = json.loads(PRICES.read_bytes())
        self.data = json.loads((PRICES.parents[1] / 'fix-v1/event-trees.json').read_bytes())

    def replay(self):
        return report(self.data,self.prices)

    def test_calendar(self):
        summary = self.replay()
        for case, ages in {
            'stock': [60,60,60], 'reference': [59,119,61],
            'work-stock': [59,119,60], 'work-ref': [59,120,59],
        }.items():
            rows = summary['cases'][case]
            self.assertEqual([x['age_s'] for x in rows[2:]], ages)
            self.assertEqual([x['kernel_tasks'] for x in rows[2:]],
                             [34 if age>=60 else 0 for age in ages])
        for c in summary['contrasts'].values():
            self.assertEqual([c['events_exec_delta'], c['events_coverage_delta'],
                              c['remaining_delta']], [-4,-34,-24])

    def test_wrong_due(self):
        row=self.data['trees']['reference'][2][37]
        row[1]+=10**9
        row[2]+=10**9
        with self.assertRaisesRegex(ValueError, "observed versus due"):
            self.replay()

    def test_ambiguous_second(self):
        self.data['trees']['reference'][2][37][2]=168*10**9
        with self.assertRaisesRegex(ValueError, "ambiguous integer"):
            self.replay()

    def test_missing_rename(self):
        self.data['trees']['stock'][2][140][-1]="-"
        with self.assertRaisesRegex(ValueError, "kernel sequence"):
            self.replay()

    def test_wrong_ancestor(self):
        self.data['trees']['stock'][2][112][0]=0
        with self.assertRaisesRegex(ValueError, "ata_member"):
            self.replay()

    def test_clock(self):
        self.data['trees']['stock'][2][143][4]+=1
        with self.assertRaisesRegex(ValueError, "price reconciliation"):
            self.replay()

    def test_missing_submit(self):
        self.data['health']['reference'][0]['root']='sh,revival-storage-health'
        with self.assertRaisesRegex(ValueError, "submit in place"):
            self.replay()
