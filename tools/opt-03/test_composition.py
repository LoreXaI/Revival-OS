# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject an incomplete or mismatched OPT-03 root qualification."""
import json
from pathlib import Path
import unittest

import composition


class Composition(unittest.TestCase):
    def setUp(self):
        record = (Path(__file__).resolve().parents[2] /
                  'wiki/docs/testing/evidence/opt-03/composition-v1/composition.json')
        self.d = json.loads(record.read_bytes())

    def test_pair(self):
        composition.verify(self.d)

    def test_other_root(self):
        self.d['p1'] = self.d['source']
        with self.assertRaisesRegex(ValueError, 'pair'):
            composition.verify(self.d)

    def test_unexpected_content(self):
        self.d['files']['/usr/sbin/revival-supervise'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'changed inputs'):
            composition.verify(self.d)

    def test_wrong_direction(self):
        self.d['roundtrips'][1]['route'] = self.d['roundtrips'][0]['route']
        with self.assertRaisesRegex(ValueError, 'rescue'):
            composition.verify(self.d)

    def test_missing_refusal(self):
        self.d['roundtrips'][0]['rejected_mounted_p2'] = 1
        with self.assertRaisesRegex(ValueError, 'rescue'):
            composition.verify(self.d)

    def test_diagnostics(self):
        self.d['build']['trace'] = True
        with self.assertRaisesRegex(ValueError, 'root format'):
            composition.verify(self.d)

    def test_empty_production(self):
        self.d['production']['files'].clear()
        with self.assertRaisesRegex(ValueError, 'boot test'):
            composition.verify(self.d)

    def test_equal_block_count_tamper(self):
        self.d['build']['changed_blocks_count'] = self.d['trials']['restored_blocks'] = 401
        with self.assertRaisesRegex(ValueError, 'ext4 allocation'):
            composition.verify(self.d)

    def test_wrong_raid1(self):
        self.d['modules']['raid1'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'root inventory'):
            composition.verify(self.d)

    def test_same_unknown_file_both_images(self):
        for key in ('source_files', 'files'):
            self.d[key]['/unexpected'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'root inventory'):
            composition.verify(self.d)
