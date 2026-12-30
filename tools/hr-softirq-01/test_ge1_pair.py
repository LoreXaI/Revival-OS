# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic invariants for the public 6+6 replay. No private input."""
from copy import deepcopy
from hashlib import sha256
import unittest

import ge1_pair as g
from test_ge1_replay import fixture


def dataset():
    source = fixture()
    data = dict(schema='hr-ge1-pair-v1', same_boot=True, separate_sessions=True, mode='REF',
                tx_ring=512, installed_sha256='623eb081e12c80a18577ae5ca07ad11791b0f1f29759e9ea2ebdcd34d049267f')
    for phase,rings in g.RINGS.items():
        pins = dict.fromkeys(('closure.json','nas-events','nas-hooks.log','plan','result'), phase*64)
        pins.update(dict.fromkeys(('receipts','relay','peer_return'),'c'*64))
        lot = data[phase] = dict(rows=[],mib=[],memory={},pins=pins,phase=phase,fields=g.FIELDS,
                                 keeper=g.EVENTS.copy(),restored=True)
        for i in range(20):
            vals = [0]*len(g.FIELDS)
            vals[-2] = i
            lot['mib'].append(dict(stage=g.STAGES[i//2], side=('before','after')[i%2], values=vals,
                                    bracket_cs=[1000*i,1000*i+2], stamp_sha256='d'*64,
                                    sha256=sha256(g.mib_bytes(vals)).hexdigest()))
        prev = 128
        for stage,cap in zip(g.STAGES[::3], (*rings,128), strict=True):
            kind = ('reopen_only' if stage=='0.transition' else 'restore_no_reopen') if prev==cap else 'resize'
            kib = dict(MemAvailable=90000, Slab=99, SUnreclaim=60)
            side = dict(status='ok',sha256='e'*64,kib=kib,buddy_free_blocks_by_order={'0-Normal':[1]*11})
            lot['memory'][stage] = dict(rx_from=prev,rx_to=cap,event=kind,before=side,
                                        after=deepcopy(side),delta_kib=dict.fromkeys(kib,0))
            prev = cap
        for i in range(6):
            row = deepcopy(source['rows'][i%2])
            row.update(index=i,cap=rings[i//2],health_rc=0,drained=True,readback=True,
                       sha256=[sha256(f'{phase}-{i}-{k}'.encode()).hexdigest() for k in range(4)])
            for times in row['frame']['bracket_cs']:
                times[:] = [n+6000*(i//2) for n in times]
            row['frame'].update(ge1=dict.fromkeys(g.FIELDS[:8]+['rx_missed_errors'],0),
                                softirq={'NET_RX':72},softnet={'drop':0},mem_kib=[300,301])
            row['frame']['TcpExt'] = {'TCPToZeroWindowAdv': 0}
            row['receiver']['delta']['rcv_ooopack'] = 0
            row['sender']['delta'].update(rwnd_limited_us=2500, sndbuf_limited_us=0)
            row['sender']['gauges']['snd_wnd'] = [1000, 1000]
            row['enqueue'] = deepcopy(row['sender'])
            row['enqueue']['drained'] = False
            lot['rows'].append(row)
    return data


class Pair(unittest.TestCase):
    def setUp(self):
        self.data = dataset()
        self.lot = self.data['b']

    def test_orders(self):
        result = g.report(self.data)
        self.assertEqual(len(result['comparison']),4)
        counts = result['b']['counts']
        self.assertEqual(counts['total']['rx_discard'],19)
        self.assertEqual([x['rx_discard'] for x in counts['by_window'].values()],[3,3,3,1,9])
        self.assertEqual(result['b']['memory'][-1]['event'],'restore_no_reopen')
        self.assertEqual(result['a']['memory'][0]['event'],'reopen_only')
        dose = result['b']['doses'][1]
        self.assertEqual(dose['receiver']['internal']['n'],3584)
        self.assertEqual(dose['receiver']['boundary']['n'],511)
        self.assertEqual(dose['excess2_ms_GiB'],16)
        self.assertFalse(any(c['repeatable_direction'] for p in result['comparison']
                             for c in p['metrics'].values()))
        self.assertIsNone(result['refill_failures'])
        self.assertIsNone(result['concurrent_service'])

    def test_warnings_do_not_erase_doses(self):
        self.lot['rows'][2]['frame']['ge1']['rx_errors'] = 1
        result = g.report(self.data)
        self.assertIsNone(result['comparison'])
        self.assertEqual(len(result['b']['doses']),6)

    def test_return(self):
        self.lot['keeper'].remove('DRAINED')
        self.assertRaises(ValueError,g.report,self.data)

    def test_bound(self):
        self.lot['rows'][5]['frame']['bracket_cs'][1][-1] += 2000
        self.assertRaises(ValueError,g.report,self.data)

    def test_cap(self):
        self.lot['rows'][0]['cap'] = 128
        self.assertRaises(ValueError,g.report,self.data)

    def test_pacing(self):
        self.lot['rows'][1]['starts'][10] -= 1
        self.assertRaises(ValueError,g.report,self.data)

    def test_reuse(self):
        self.lot['rows'][1]['sha256'] = self.data['a']['rows'][1]['sha256']
        self.assertRaises(ValueError,g.report,self.data)

    def test_ram(self):
        self.lot['memory']['restore.transition']['after']['kib']['Slab'] += 10
        self.assertRaises(ValueError,g.report,self.data)

    def test_wrap(self):
        s = self.lot['mib'][12]
        s['values'][-2] = 0
        s['sha256'] = sha256(g.mib_bytes(s['values'])).hexdigest()
        self.assertRaises(ValueError,g.report,self.data)

    def test_no_drain(self):
        self.lot['rows'][3]['sender']['gauges']['unacked'][1] = 1
        self.assertRaises(ValueError,g.report,self.data)

    def test_wait_for_window_without_inflight(self):
        x = self.lot['rows'][1]['enqueue']
        x['gauges'].update(snd_wnd=[1000, 0], notsent_bytes=[0, 1024])
        x['delta'].update(bytes_acked=2**28-1024, total_retrans=2)
        d = g.report(self.data)['b']['doses'][1]['sender_drain']
        self.assertEqual(d['at_enqueue'], dict(snd_wnd=0, notsent_bytes=1024, unacked=0))
        self.assertEqual(d['after_enqueue']['bytes_acked'], 1024)
        self.assertEqual(d['after_enqueue']['total_retrans'], 1)

    def test_reversed_drain(self):
        self.lot['rows'][0]['enqueue']['delta']['total_retrans'] = 4
        self.assertRaises(ValueError,g.report,self.data)

    def test_other_baseline(self):
        self.lot['rows'][1]['enqueue']['gauges']['snd_wnd'][0] = 123
        self.assertRaises(ValueError,g.report,self.data)


if __name__ == '__main__':
    unittest.main()
