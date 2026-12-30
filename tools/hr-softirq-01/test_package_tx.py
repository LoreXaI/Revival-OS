"""Public checks using a toy legacy payload and an empty temporary directory."""
from pathlib import Path
import runpy
import tempfile
import unittest
import zlib

TX = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                        'kernel/hr-softirq-01/package_tx.py'))
NOR = TX['NOR']


class HeaderTest(unittest.TestCase):
    def setUp(self):
        self.payload = bytes(range(256)) * 4
        self.image = NOR['legacy'](self.payload, 2, 0, NOR['Z_ENTRY'],
                                   b'Revival HR-SOFTIRQ-01 DIAG v2')

    def test_only_header_changes(self):
        result = TX['identify'](self.image)
        self.assertEqual(len(result), len(self.image))
        self.assertEqual(result[32:64].rstrip(b'\0'), b'Revival 1.91 DIAG v3-TX')
        self.assertEqual(result[:4] + result[8:32], self.image[:4] + self.image[8:32])
        self.assertEqual(result[64:], self.payload)
        self.assertEqual(int.from_bytes(result[4:8], 'big'),
                         zlib.crc32(result[:4] + bytes(4) + result[8:64]))

    def test_bad_image(self):
        for bad in (self.image[:63], self.image[:-1], self.image + b'\0',
                    self.image[:32] + b'x' + self.image[33:],
                    self.image[:-1] + b'x', TX['identify'](self.image),
                    NOR['legacy'](self.payload, 2, 0, NOR['Z_ENTRY'], b'H3')):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                TX['identify'](bad)

    def test_unrelated_manifest(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder/'diag.json').write_text('{}')
            with self.assertRaises(ValueError):
                TX['package'](folder, folder/'output')
            self.assertFalse((folder/'output').exists())
