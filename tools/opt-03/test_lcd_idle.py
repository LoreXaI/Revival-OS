# SPDX-License-Identifier: GPL-2.0
import json
from pathlib import Path
import unittest

import lcd_idle

PUBLIC = Path(__file__).resolve().parents[2] / 'wiki/docs/testing/evidence/opt-03/ram-v1'


class IdleLCD(unittest.TestCase):
    def setUp(self):
        self.input = json.loads((PUBLIC/'lcd.json').read_bytes())

    def test_matched(self):
        self.assertEqual(lcd_idle.replay(self.input), json.loads((PUBLIC/'lcd-report.json').read_bytes()))

    def test_replay_duplicate(self):
        self.input['event'][1] = self.input['reopen300'][0]
        with self.assertRaises(ValueError):
            lcd_idle.replay(self.input)

    def test_missing_role(self):
        self.input['event'][0]['tasks']['lcd'] = 0
        with self.assertRaises(ValueError):
            lcd_idle.replay(self.input)

    def test_missing_arm(self):
        self.input['reopen300'].pop()
        with self.assertRaises(ValueError):
            lcd_idle.replay(self.input)
