from copy import deepcopy
import json
from pathlib import Path
import unittest

from .check_events import check


class TestEvents(unittest.TestCase):
    def test_guest(self):
        path = Path(__file__).resolve().parents[6] / 'wiki/docs/testing/evidence/eth06/smb-custody-v1/events.json'
        rows = json.loads(path.read_bytes())
        check(rows)
        for key, field, invalid in [('positive', 'frames', rows['positive']['frames'][:-1]),
                                    ('loss', 'confirmed', 2), ('loss', 'client_complete', True),
                                    ('positive', 'fit_allowed', True), ('loss', 'recovery', {})]:
            changed = deepcopy(rows)
            changed[key][field] = invalid
            with self.subTest(field=field), self.assertRaises(ValueError):
                check(changed)
