# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import unittest

import nfs_service as nfs

DATA = Path(__file__).resolve().parents[2] / 'wiki/docs/testing/evidence/hr-softirq-01/nfs-v1'
RAW = (DATA / 'samples.json').read_bytes()


class ServiceTest(unittest.TestCase):
    def test_exact(self):
        text = nfs.render(RAW)
        self.assertEqual(text.encode(), (DATA / 'report.json').read_bytes())
        result = json.loads(text)
        self.assertFalse(result['01']['qualified'])
        self.assertIsNone(result['01']['server_window'])
        good = result['02']
        self.assertTrue(good['qualified'])
        self.assertEqual(good['read']['wall_ns'], 578225958)
        write = good['write']
        self.assertEqual(write['wall_ns'], 5487578 + 3831 + 958466839)
        self.assertEqual(write['mountstats']['commit']['operations'], 1)
        self.assertEqual(write['mountstats']['commit']['execute_ms'], 0)

    def test_tail_excluded(self):
        sample = json.loads(RAW)
        sample['02']['read']['delivery_ns'] = list(range(1, 65)) + [1000]
        read = nfs.replay(sample)['02']['read']
        self.assertEqual(read['tail_37B_ns'], 936)
        self.assertEqual(read['full_1MiB_ns']['max'], 1)

    def test_reject(self):
        cases = [('01.server_post_match', True), ('02.server_post_match', None),
                 ('02.restored', 1), ('02.stage_rc', [0, False, 0, 0]),
                 ('02.same_inode', False), ('01.stderr_lf', False), ('02.retired', False),
                 ('02.server_window.READ', 257), ('02.read.payload_B', float(nfs.DOSE)),
                 ('02.read.client_match', False), ('02.write.fsync_offsets_ns', [1, 2]),
                 ('02.write.delivery_ns', [1]*65), ('02.write.verification_data_rpc', 1),
                 ('02.read.rpc.READ.operations', 256), ('02.write.rpc.COMMIT.operations', 0),
                 ('02.write.rpc.WRITE.errors', True), ('02.write.fsync_completed', False),
                 ('02.read.rpc.READ.extra_transmissions', 1), ('02.write.private', 'x')]
        for path, replacement in cases:
            with self.subTest(path=path), self.assertRaises(ValueError):
                data = json.loads(RAW)
                parent = data
                *steps, key = path.split('.')
                for step in steps:
                    parent = parent[step]
                parent[key] = replacement
                nfs.replay(data)
        with self.assertRaises(ValueError):
            nfs.render('{"01": {}, "01": {}, "02": {}}')


if __name__ == '__main__':
    unittest.main()
