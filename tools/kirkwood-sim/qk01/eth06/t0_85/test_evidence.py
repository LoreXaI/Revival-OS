# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic evidence only. No parent from the physical F5 split is used."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import evidence, physical
from .test_turn import page


def store(path, body):
    path.write_bytes(body)
    return sha256(body).hexdigest()


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_hash_and_mode(self):
        blobs = dict(zip(('t0.txt','poll.bin'), page(0)))
        items = {name:dict(bytes=len(data), sha256=store(self.root/name, data))
                 for name,data in blobs.items()}
        meta = dict(schema='f5-frozen-banks-v1', mode='t0', files=items)
        pin = store(self.root/'capture.json', json.dumps(meta).encode())
        self.assertEqual(evidence.banks(self.root, pin, 't0')['poll'], page(0))
        for mode in ('mixed','off'):
            with self.assertRaises(ValueError):
                evidence.banks(self.root, pin, mode)
        store(self.root/'poll.bin', page(0, 2)[1])
        with self.assertRaises(ValueError):
            evidence.banks(self.root, pin, 't0')

    def test_pair(self):
        pairs = []
        rows = []
        for i in range(1,3):
            name = f'example-{i:02}'
            spec = dict(id=name, source='ryzen', target='ge0', direction='RX',
                        MiB=16, rate_MiB_s=2)
            fields = dict.fromkeys(evidence.repeats.COUNTERS[:-1], 0)
            fields.update(bytes_acked=16 << 20, data_segs_out=11776)
            result = dict(spec, tx=dict(tcp=fields), rx=dict(hz=100, tcp=dict(
                rcv_ooopack=0, bytes_received=16 << 20, data_segs_in=11776)))
            def edge(n):
                return {'tcp':dict(snd_mss=1448), 'global':dict(processed=n)}
            edges = dict(before=edge(10+i), after=edge(100+i))
            body = dict(spec=spec, result=result, details=dict(tx=edges,rx=edges),
                        status='complete', unconfirmed=[])
            (self.root/name).mkdir()
            pairs.append(store(self.root/name/'pair.json', json.dumps(body).encode()))
            rows.append(result)
        group = dict(id='example', direction='RX', arm='B', slot=1, eligible=True,
                     integrity=True, matched=True, fit_allowed=False, aggregate_B=32 << 20,
                     overlap_verified=True, flows=rows, pair_sha256=pairs,
                     hosts=dict(ge0=dict(body_intervals_ns=[[1,801],[2,802]])))
        def load():
            pin = store(self.root/'group.json', json.dumps(group).encode())
            return evidence.endpoint(self.root, pin, 'example', 'rx-pair',
                                     dict(cpu_ticks=[1,0,1,7,0,0,1,0,0,0], irq=90))
        row, proxy = load()
        self.assertEqual((row['busy_ticks'], row['all_ticks'], row['ge0_irq']), (3,10,90))
        self.assertEqual([v['begin'] for v in proxy], [11,12])
        self.released(group, row)
        pairs.reverse()
        with self.assertRaises(ValueError):
            load()
        pairs.reverse()
        group['hosts']['ge0']['body_intervals_ns'][1][0] = 500
        with self.assertRaises(ValueError):
            load()

    def released(self, group, row):
        from .window import window
        name = 'eth06-t0-85-val-off-released-rx-pair'
        folder = self.root/name
        folder.mkdir()
        group = json.loads(json.dumps(group))
        group['id'] = name
        for i, f in enumerate(group['flows']):
            pair = json.loads((self.root/f['id']/'pair.json').read_bytes())
            f['id'] = name + f'-{i+1:02}'
            pair['result'] = f
            pair['spec']['id'] = f['id']
            (folder/f['id']).mkdir()
            group['pair_sha256'][i] = store(folder/f['id']/'pair.json', json.dumps(pair).encode())
        guard = dict(delta=dict(cpu_ticks=[1,0,1,7,0,0,1,0,0,0], irq=90),
                     coverage={r:dict(samples=3, post_sample=True, max_reply_gap_ns=100,
                             silence_limit_ns=limit*10**9) for r,limit in [('health',9),('irq',3)]},
                     cleanup_verified=True, integrity=True,
                     postflight_verified=True,zero_io_wake=True,two_post=True,fit_allowed=False)
        objects = {'group.json':group, 'guard.json':guard,
                   'hook-connected.json':dict(phase='connected',hook_begin_pc_ns=1,hook_end_pc_ns=2),
                   'hook-drained.json':dict(phase='drained',hook_begin_pc_ns=3,hook_end_pc_ns=4)}
        pins = {name+'/'+k:store(folder/k,json.dumps(v).encode()) for k,v in objects.items()}
        pins[name+'/control-owner-return.txt'] = store(folder/'control-owner-return.txt', b'verified\n')
        item = dict(id=name, case='rx-pair', phase='off-released', status='complete',
                    hooks=dict(group_sha256=pins[name+'/group.json']),
                    samples={k:v for k,v in row.items() if k != 'h3_ns'})
        args = (self.root,pins,item,'synthetic',2,'fixture')
        with self.assertRaises(ValueError):
            window(*args, externally_attested=False)
        data, _, timing = window(*args, externally_attested=True)
        self.assertEqual((data['allocated_B'], timing['start_skew_h3_ns']), (0, 1))
        item['samples']['ge0_irq'] += 1
        with self.assertRaises(ValueError):
            window(*args, externally_attested=True)

    @patch.object(physical.boot, 'loader', return_value={})
    @patch.object(physical.boot, 'direct')
    def test_protected_boundaries(self, direct, loader):
        initial = bytes(16 << 20)
        root = bytes(9 << 20)
        final = bytearray(initial)
        final[0x200000] = 1
        def verify():
            return physical.verify_write(initial, final, b'\1', root, 'forward')
        self.assertTrue(verify()['protected_bytes_equal'])
        for index in (0x1fffff, 0x3bffff, 0x3c0000, 0x3fffff, 0x400000, 0xd00000):
            final[index] = 1
            with self.assertRaises(ValueError):
                verify()
            final[index] = 0


class Clocks(unittest.TestCase):
    def test_control_brackets(self):
        from .window import timing
        arm = dict(phase='connected', hook_begin_pc_ns=10, hook_end_pc_ns=20)
        stop = dict(phase='drained', hook_begin_pc_ns=40, hook_end_pc_ns=50)
        def anchor(pc, nas):
            return dict(pc_before_ns=pc, pc_after_ns=pc+1, h3_ns=nas)
        ctl = dict(stop_pc_before_ns=41, stop_pc_after_ns=43, anchors=dict(
            before_arm=anchor(13,1000), after_arm=anchor(16,1010), after_freeze=anchor(46,1110)))
        self.assertEqual(timing(arm, stop, [(1011,1090),(1012,1092)], ctl)['body_to_final_anchor_h3_ns'], 18)
        self.assertNotIn('anchor_span_h3_ns', timing(arm, stop, [(1011,1090)], None))
        for bad in ([(1009,1090)], [(1011,1111)]):
            with self.assertRaises(ValueError):
                timing(arm, stop, bad, ctl)
        ctl['stop_pc_before_ns'] = 35
        with self.assertRaises(ValueError):
            timing(arm, stop, [(1011,1090)], ctl)


class Analysis(unittest.TestCase):
    def test_lag_bound(self):
        from .reduce85 import lag
        # The next period is measured from the initial clock, not the last mark.
        sent = dict(rate_MiB_s=4, MiB=3, start_ns=1000000000,
                    progress_ns=[1235000000,1590000000,1735000000],
                    lag_ns=90008000, gap_ns=120000000, cpu_ns=10000000)
        out = lag(sent)
        self.assertEqual((out['after_MiB'],out['lower_bound_ns'],out['slack_to_max_ns']),
                         (2,90000000,8000))
        with self.assertRaises(ValueError):
            lag(dict(sent,lag_ns=1))

    def test_mixed_accounting(self):
        from .report85 import detail
        from ..f25.clock import decode_v2
        from .test_turn import events
        head,raw = events(65*1448)
        out = detail(decode_v2.header(head),raw)
        self.assertEqual((out['polls_with_target_data'],out['at_budget']),(2,1))
        self.assertIsNone(out['gro_aggregation'])

    def test_exact_ack_boundaries(self):
        from .ack85 import boundaries
        rx = dict(ns=1, kind='rx', payload_B=4, seq=0, begin_id=1)
        dup = dict(rx, ns=5, begin_id=2)
        ack = dict(ns=6, kind='tx', payload_B=0, ack=4)
        other = dict(rx, ns=7, seq=4)
        last = dict(ack, ns=8, ack=8)
        out = boundaries([rx,dup,ack,other,last], 8, 4)
        self.assertEqual(out['first_tail_to_ack_ns'], [5,1])
        self.assertEqual(out['repeats'], [dict(end_B=4, length_B=4, elapsed_ns=4,
                                              other_poll=True, covered_before_repeat=False)])
        self.assertTrue(boundaries([rx,ack,dict(dup,ns=7)],4,4)['repeats'][0]['covered_before_repeat'])
        for bad in ([rx,other,last], [rx,ack], [rx,ack,dup], [rx,dict(dup,seq=1)],
                    [rx,dict(ack,ack=5)], [dict(rx,payload_B=5),ack,other,last]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                boundaries(bad, 8, 4)
