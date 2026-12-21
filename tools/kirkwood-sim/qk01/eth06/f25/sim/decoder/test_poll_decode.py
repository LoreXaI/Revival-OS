"""Independent offsets, synthetic pages and corruption checks for ARM32 LE."""
from struct import pack_into
import unittest

from poll_decode import capture


def fixture(seen=2, stride=1, capacity=256, circular=False):
    selected = (seen+stride-1)//stride
    saved = min(selected, capacity)
    lost = selected-saved
    totals = [('tx', 14), ('poll', 12), ('dma', 12), ('fill', 8), ('drain', 8),
              ('ie', 8), ('irq', 17), ('napi', 17)]
    lines = [f't0-h3-v4 0 2 {stride} {seen} {saved} {lost} 0 0 0']
    for tag, count in totals:
        vals = [0]*count
        if tag == 'poll':
            vals[:2] = [seen, seen]
        lines.append(tag+' '+' '.join(map(str, vals)))
    data = bytearray(saved*184)
    for j in range(saved):
        i = 1+stride*(j+(lost if circular else 0))
        off = j*184
        pack_into('<QQ', data, off, i, 10*i)
        pack_into('<Q', data, off+40, 10*i+1)
        pack_into('<I', data, off+92, 1)
        pack_into('<Q', data, off+176, 10*i+2)
        if j < 2:
            lines.append(f'{i} 0 0 0 0 0 0 zero 0 {10*i} 0 0 0 {10*i+1} 0 0 0 0 0 0 {10*i+2}')
    return '\n'.join(lines)+'\n', bytes(data)


def odd():
    # Chronological reads: one omitted RX, EXT_TX in physical slot 1, empty in slot 0.
    meta, buf = fixture(1)
    meta = meta.replace('poll 1 1 0 0 0', 'poll 1 0 0 1 1').replace(
        'napi 0 0 0 0 0', 'napi 1 0 1 0 1')
    meta = meta[:meta.index('\n1 0 0 ')+1] + (
        '1 64 0 0 0 0 0 write 0 10 16 17 18 19 0 3 12 2 2 13 1 15 0 0 0 0 0 0 0 0 20\n')
    data = bytearray(buf)
    pack_into('<4Q', data, 16, 16, 17, 18, 19)
    pack_into('<QI', data, 56, 3, 64)
    pack_into('<I', data, 92, 6)
    pack_into('<Q', data, 96, 15)
    pack_into('<QQIII', data, 128, 12, 13, 2, 2, 1)
    pack_into('<Q', data, 176, 20)
    return meta, bytes(data)


class TestPoll(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(capture(*fixture(0), 256, False)['polls'], [])

    def test_saturated(self):
        for cap, wrap in ((256, False), (4096, True), (4096, False)):
            case = fixture(cap*5+13, 5, cap, wrap)
            a = capture(*case, cap, wrap)
            self.assertEqual(a['saved'], cap)
            self.assertEqual(a['lost'], 3)
            self.assertEqual(a['polls'][0]['poll_id'], 16 if wrap else 1)
            self.assertEqual(a['retained'], 'tail' if wrap else 'head')
            self.assertEqual(a['overwritten'], 3 if wrap else 0)
            if cap == 4096:
                with self.assertRaises(ValueError):
                    capture(*case, cap, not wrap)

    def test_odd(self):
        a = capture(*odd(), 256, False)['polls'][0]
        self.assertEqual(a['omitted_reads'], 1)
        self.assertEqual([r['main_ns'] for r in a['reads']], [12, 15])
        self.assertIs(a['complete_done'], False)
        self.assertEqual(a['rearm_ns'], 18)

    def test_wrong_bytes(self):
        page, blob = odd()
        for index, value in ((124, 1), (156, 2), (92, 0), (92, 7), (92, 255), (56, 1),
                             (104, 22), (148, 1), (128, 24), (176, 17)):
            b = bytearray(blob)
            b[index] = value
            with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                capture(page, b, 256, False)
        for data in (blob[:-1], blob+b'0', b''):
            with self.assertRaises(ValueError):
                capture(page, data, 256, False)

    def test_late_row(self):
        meta, blob = fixture(3)
        for off in (0, 40, 92, 96, 127, 159, 176):
            data = bytearray(blob)
            data[2*184+off] = 0 if off in (0, 40, 92, 176) else 7
            with self.subTest(off=off), self.assertRaises(ValueError):
                capture(meta, data, 256, False)

    def test_page(self):
        page, blob = odd()
        for bad in (page[:-1], page+'x\n', page.replace('v4', 'v3'), page.replace('write', 'zero'),
                    page.replace('napi 1', 'napi 2'), page.replace('poll 1', 'poll 2'),
                    page.replace('1 1 0 0 0 0\n', '1 1 1 0 0 0\n'), page.replace('12 2 2', '12 2 0'),
                    page.replace(' 0 0 0 0\ntx', ' 0 1 0 0\ntx')):
            self.assertNotEqual(bad, page)
            with self.assertRaises(ValueError):
                capture(bad, blob, 256, False)
        for cap, wrap in ((0, True), (256, True), (65537, False), (4096, 0)):
            with self.assertRaises(ValueError):
                capture(page, blob, cap, wrap)
