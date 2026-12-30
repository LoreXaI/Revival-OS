# SPDX-License-Identifier: GPL-2.0
"""OPT-03. Check synthetic activation, the historical shape and negative cases."""
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from supervision import fixture
import family


class Supervision(unittest.TestCase):
    def test_reference(self):
        rows = fixture.expected('ref')
        self.assertEqual(family.REFERENCE, fixture.shape('ref'))
        self.assertEqual(family.LABELS, tuple(r['proposed'] for r in rows))
        roots = {r['id']: r['branch'] for r in rows
                 if r['proposed'].endswith(('.recover', '.refresh'))}
        self.assertEqual(family.BRANCH, roots)

    def test_cycles(self):
        branches = ('control', 'smb', 'nfs', 'rtorrent', 'observer', 'discovery')
        counts = {
            'ref': (9, 7, 10, 10, 7, 27),
            'discovery': (9, 7, 10, 10, 7, 18),
            'recover': (9, 6, 7, 8, 6, 27),
            'combined': (9, 6, 7, 8, 6, 18),
        }
        self.assertEqual(set(counts), set(fixture.PROFILES))
        for profile in fixture.PROFILES:
            with self.subTest(profile=profile):
                observed = fixture.observed(profile)
                groups = Counter(r['branch'] for r in observed[1:])
                self.assertEqual(tuple(groups[k] for k in branches), counts[profile])
                self.assertEqual(len(observed), 1 + sum(counts[profile]))
                self.assertEqual(observed[0]['creator'], None)
                self.assertEqual(observed[-1]['proposed'], 'sleep 15')
                self.assertEqual(sum(r['status'] == 3 for r in observed), 4)
                self.assertEqual(sum(r['status'] == 1 for r in observed), 1)
                self.assertTrue(all('pid' not in r and 'tid' not in r for r in observed))
                # One trace is enough for the negative checks. Do not launch extra cycles.
                for field, value in [('id', 9), ('creator', 0), ('status', 0), ('execs', [])]:
                    bad = json.loads(json.dumps(observed))
                    bad[6][field] = value
                    with self.assertRaises(ValueError):
                        fixture.validate(profile, bad)
                with self.assertRaises(ValueError):
                    fixture.validate(profile, observed[:-1])

    def test_wrong_input(self):
        with self.assertRaises(ValueError):
            fixture.sources('unknown')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'changed').write_bytes(b'changed')
            with self.assertRaises(ValueError):
                fixture.pinned(root / 'changed', fixture.BASE['supervisor'][1])
            with self.assertRaises(ValueError):
                fixture.render(root, {})


if __name__ == '__main__':
    unittest.main()
