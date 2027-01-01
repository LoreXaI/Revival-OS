# SPDX-License-Identifier: GPL-2.0
"""Check archived summaries and reject missing trace boundaries, without launching a binary."""
import json
from pathlib import Path
import statistics
import unittest

import check


class Startup(unittest.TestCase):
    def test_summary(self):
        data = json.loads(Path(__file__).with_name('observed.json').read_text())
        self.assertEqual((data['p1'],data['emu']), (check.IMAGE,check.QEMU))
        for i in range(6):
            order=list(check.OPTIONS)
            self.assertEqual([r['profile'] for r in data['rounds'] if r['round']==i],
                             order[::-1] if i%2 else order)
        for k in check.OPTIONS:
            witness=data['observed'][k]
            self.assertEqual(witness['sg_io_enotty'],3)
            self.assertEqual(set(witness['database_bytes']),set(check.EXPECTED[k]))
            matches=[r for r in data['rounds'] if r['profile']==k]
            self.assertEqual(statistics.median(r['to_target_us'] for r in matches),
                             data['medians'][k]['to_target_us'])
            self.assertEqual(statistics.median(sum(r['database_open_to_close_us'].values()) for r in matches),
                             data['medians'][k]['database_us'])
            for row in matches:
                self.assertLess(sum(row['database_open_to_close_us'].values()),row['to_target_us'])

    def test_bad_syscalls(self):
        good='2 openat(AT_FDCWD,"/disk",O_RDONLY) = 3\n' + 3*'2 ioctl(3,0x2285,0) = -1 errno=25 (Inappropriate ioctl for device)\n'
        check.witness(good,'builtin')
        for bad in (good.replace('/disk','/dev/sda'), good.replace('errno=25','errno=5'),
                    good.replace('O_RDONLY','O_RDWR'), good.split('ioctl')[0]):
            with self.assertRaises(ValueError):
                check.witness(bad,'builtin')
        with self.assertRaises(ValueError):
            check.witness(good,'original')

    def test_timing(self):
        elf='[pid 101] 123.000012 openat(AT_FDCWD, "/usr/sbin/smartctl", O_RDONLY) = 3\n'
        disk='[pid 101] 123.001013 openat(AT_FDCWD, "/disk", O_RDONLY|O_NONBLOCK) = 3\n'
        self.assertEqual(check.timing(elf+disk,'builtin')['to_target_us'],1001)
        for bad in (elf,elf+disk*2,elf+disk.replace('101]', '102]')):
            with self.assertRaises(ValueError):
                check.timing(bad,'builtin')


if __name__=='__main__':
    unittest.main()
