# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic coherency checks in addition to the ARM writer replay."""
import unittest
from .decode import capture


def one(active):
    # No selected work in the only poll. One preceding TX SKB and one RX
    # replacement counted here would be inconsistent, so witnesses stay zero.
    tags = [('tx',14), ('poll',12), ('dma',12), ('fill',8), ('drain',8),
            ('ie',8), ('irq',17), ('napi',17)]
    lines = ['t0-h3-v4 1 7 1 1 1 0 0 0 0']
    for name, count in tags:
        vals = [0]*count
        if name == 'poll':
            vals[:2] = [1,1]
        lines.append(' '.join([name, *map(str, vals)]))
    lines.append('1 0 0 0 0 0 0 zero 0 10 0 0 0 11 0 0 0 0 0 0 12')
    from struct import pack_into
    payload = bytearray(184)
    for pos, value in [(0,1), (8,10), (40,11), (92,1), (176,12)]:
        pack_into('<I', payload, pos, value)
    return ('\n'.join(lines)+'\n', bytes(payload), f'f6-v1 7 {active} 0 0 0 0\n', 7, f'{active:03b}')


class TestDecode(unittest.TestCase):
    def test_idle_arms(self):
        for bits in range(8):
            value = capture(*one(bits))
            self.assertEqual(value['mode'], f'{bits:03b}')
            self.assertEqual(value['bank'], 1)
            self.assertIsNone(value['polls'][0]['rearm_ns'])
            self.assertFalse(value['fit_allowed'])

    def test_witness(self):
        page, binary, stats, idx, mode = one(7)
        for bad in [stats.rstrip(), stats+'\n', stats.replace('v1', 'v2'),
                    stats.replace('7 7', '7 6'), stats.replace('7 7', '8 7'),
                    stats.replace('7 7', '7 07'), *[
                        f'f6-v1 7 7 {tail}\n' for tail in ('1 0 0 0', '1 1 0 0',
                        '0 1 0 0', '0 0 1 0', '0 0 0 1', '-1 0 0 0')]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                capture(page,binary,bad,idx,mode)


if __name__ == '__main__':
    unittest.main()
