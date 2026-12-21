"""Public diagnostic receipt and negative controls. No access to the bench."""
import json
from pathlib import Path
import tempfile
import unittest

from .ram05 import replay

EVIDENCE = Path(__file__).resolve().parents[6] / 'wiki/docs/testing/evidence/eth06/ram05-v1'


class Replay05(unittest.TestCase):
    def test_completed_get(self):
        self.assertEqual(replay(EVIDENCE)['elapsed_ns'], 4_730_051_119)

    def test_altered_evidence(self):
        changes = [
            ('closure', 'stock.coverage.health.post_sample', False),
            ('closure', 'stock.control_ns.halt', 25_000_000_000),
            ('closure', 'stock.fd.release', [29, 19, 21]),
            ('closure', 'stock.fd.same_identities_and_sockets', False),
            ('ram05', 'score', 0),
            ('ram05', 'tcp.nas.total_retrans', 0),
            ('ram05', 'descriptive_only.central.gap45_ns.observed_minus_p50', 0),
            ('forecast', 'scored', True),
            ('plan', 'context.disk', 'standby'),
        ]
        for name, field, value in changes:
            with self.subTest(field=field), tempfile.TemporaryDirectory() as work:
                for f in EVIDENCE.glob('*.json'):
                    (Path(work) / f.name).write_bytes(f.read_bytes())
                file = Path(work) / (name + '.json')
                row = node = json.loads(file.read_text())
                *parents, key = field.split('.')
                for k in parents:
                    node = node[k]
                node[key] = value
                file.write_text(json.dumps(row))
                with self.assertRaises(ValueError):
                    replay(Path(work))
