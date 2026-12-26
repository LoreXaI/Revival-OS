# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic regressions. None of these windows are observations."""
import ast
from pathlib import Path
import struct
import unittest
from unittest.mock import patch
import zlib

from ..f25.clock.example import row
from . import boot, capture, controls, history


def page(n, start=1):
    # One selected zero-budget poll. The unselected polls account for RX.
    text = ['t0-h3-v4 0 2 97 2 1 0 0 0 0', 'tx' + ' 0'*14,
            f'poll 2 1 1 0 0 0 {n} 0 0 0 0 0', f'dma 0 0 0 0 0 0 {n} 0 0 0 0 0',
            'fill'+' 0'*8, 'drain'+' 0'*8, 'ie'+' 0'*8, 'irq'+' 0'*17,
            'napi'+' 0'*17, f'1 0 0 0 0 0 0 zero 0 {start} 0 0 0 {start} 0 0 0 0 0 0 {start}']
    data = bytearray(184)
    for pos, k in [(0, 1), (8, start), (40, start), (92, 1), (176, start)]:
        struct.pack_into('<Q' if pos != 92 else '<I', data, pos, k)
    return ('\n'.join(text)+'\n').encode(), bytes(data)


def events(size):
    records = []
    poll = 0
    for i, seq in enumerate(range(0, size, 1448)):
        if i % 64 == 0:
            poll += 1
            records.append(row(len(records), 2, poll, length=64))
        length = min(1448, size-seq)
        records.append(row(len(records), 4, poll, seq=seq, length=length, flags=16, segments=1))
        if i % 64 == 63 or seq+length == size:
            records.append(row(len(records), 3, poll, length=i%64+1))
    records.append(row(len(records), 5, poll, ack=size, flags=16, segments=1))
    n = len(records)
    return f'f25-v2 0 262144 {n} {n} 0 0 0 0 0 0 0\n'.encode(), b''.join(records)


def blocks(pair=False):
    for i, phase in enumerate(controls.PHASES):
        if pair and phase == 'mixed':
            continue
        n = 2 if pair else 1
        item = dict(phase=phase, boot='example', ifindex=2, profile_id='mock',
                    direction='RX', arm='B' if pair else 'C', busy_ticks=100+i, all_ticks=800,
                    ge0_irq=500, profile_ok=True, digest_ok=True, clocks_ok=True,
                    guard_ok=True, return_ok=True, allocated_B=0 if i == 4 else 8 << 20,
                    t0_on=i in (1, 2), f25_on=i == 2,
                    h3_ns=[(i*10**10, i*10**10+8*10**9)]*n,
                    flows=[dict.fromkeys(controls.repeats.COUNTERS, 0) |
                           dict(bytes_acked=(32 << 20)//n, data_segs_out=23552//n)]*n)
        if item['t0_on']:
            item['poll'] = page(23552, i)
        if item['f25_on']:
            item['events'] = events(32 << 20)
        yield item


class Turn(unittest.TestCase):
    def test_column_names(self):
        tree = ast.parse((Path(__file__).parents[1]/'t0/decode_h3.py').read_text())
        for key, names in capture.FIELDS.items():
            val, = [node.value for node in tree.body if isinstance(node, ast.Assign)
                    and getattr(node.targets[0], 'id', '') == key.upper()]
            self.assertEqual(ast.literal_eval(val), names)

    def test_decode(self):
        p, raw = page(12)
        self.assertEqual(capture.classic(p, raw, 2)['totals']['rx_desc'], 12)
        for label, blob, idx in [(p, raw, 3), (p, raw[:-1], 2), (p.replace(b'97', b'98'), raw, 2)]:
            with self.assertRaises(ValueError):
                capture.classic(label, blob, idx)

    def test_full_controls(self):
        out = controls.contrast('rx-single', list(blocks()))
        self.assertEqual(out['minus_off']['t0']['off_before']['busy_ms_mib'], 10/32)
        self.assertEqual(out['minus_off']['t0']['off_after']['busy_ms_mib'], -20/32)
        self.assertEqual(out['mixed_minus_t0']['duration_ns'], 0)
        self.assertEqual(out['banks']['mixed']['f25']['coverage']['unique_B'], 32 << 20)
        self.assertEqual(out['banks']['t0']['source'], 'unattested')
        self.assertFalse(out['fit_allowed'])

    def test_pairs(self):
        out = controls.contrast('rx-pair', list(blocks(True)))
        self.assertEqual(out['values']['off_before']['busy_ms_mib'], 1000/32)
        self.assertIsNone(out['mixed_minus_t0'])
        for change in (dict(boot='other'), dict(guard_ok=False), dict(allocated_B=0),
                       dict(f25_on=True), dict(h3_ns=[(10,20),(11,20)]), dict(digest_ok=False)):
            rows = list(blocks(True))
            rows[0].update(change)
            with self.assertRaises(ValueError):
                controls.contrast('rx-pair', rows)

    def test_local_coverage(self):
        def rx(start, length):
            return dict(kind='rx', seq=start, payload_B=length)
        ack = dict(kind='tx', ack=12, payload_B=0)
        d = [rx(0, 4), rx(7, 5), rx(3, 5)]
        self.assertEqual(capture.rx_coverage(d+[ack],12)['repeated_B'], 2)
        for case in [d, d[:-1]+[ack], [ack]+d, d+[rx(12,1),ack], d+[ack | dict(payload_B=1)]]:
            with self.assertRaises(ValueError):
                capture.rx_coverage(case,12)

    def test_header(self):
        ctrl, raw = events(1448)
        for head, data in [(ctrl, raw[:-1]), (ctrl, raw+raw),
                           (ctrl[:-2]+b'1\n',raw), (ctrl.replace(b'262144',b'131072'),raw)]:
            with self.assertRaises(ValueError):
                capture.manual_rx(head, data, 1448)

    def test_config(self):
        def make(n):
            return {k:int.from_bytes(n[i:i+size], 'little') for k,(i,size) in history.OFFSETS.items()}
        a = bytes(10000)
        with patch.object(history, 'fields', make):
            b = bytearray(a)
            b[0x434] = b[0x2588] = 1
            self.assertEqual(history.summary(a,[bytes(b)])['mount_increments'], {'1':1})
            b[0x258c] = 1
            with self.assertRaises(ValueError):
                history.summary(a,[bytes(b)])

    def test_loader(self):
        env = b'bootcmd=uart1;cp.l f8200000 800000 80000;cp.l f8400000 a00000 240000;bootm 800000'
        for change in (env, env.replace(b'80000;', b'80001;')):
            data = (change+b'\0\0').ljust(4092,b'\0')
            blob = bytes(0x80000) + struct.pack('<I', zlib.crc32(data)) + data
            if env == change:
                self.assertEqual(boot.loader(blob)['root_copy_B'], 9 << 20)
            else:
                with self.assertRaises(ValueError):
                    boot.loader(blob)
            with self.assertRaises(ValueError):
                boot.loader(blob[:-1]+b'X')
