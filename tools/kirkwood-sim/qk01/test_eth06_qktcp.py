# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck the descriptive QK-TCP dossiers, not a timing acceptance test."""
import gzip
import json
from pathlib import Path
import tempfile
import unittest

from eth06.retrospective import HERE, reduce_all
from eth06.qk_tcp import link, verify_window
from eth06.qk_tcp.run import command

ROOT = HERE.parent / 'qk-tcp-v1'


def load(stem):
    return json.loads((ROOT/(stem+'.json')).read_bytes())


class GuestEvidence(unittest.TestCase):
    def test_isolated_link(self):
        for side in range(2):
            opts = command(dict(qemu='qemu', kernel='image'), Path('temp'), 42, side)
            self.assertEqual(opts[opts.index('-netdev')+1], 'dgram,id=lab,local.type=fd,local.str=42')
            self.assertIn('snapshot=on', opts[opts.index('-drive')+1])
            self.assertNotIn('hostfwd', ' '.join(map(str,opts)))

    def test_geometry_and_accounting(self):
        for name,n in (('screen01',38), ('full01',9), ('condition01',27)):
            d = load(name)
            self.assertFalse(d['fit_allowed'])
            self.assertEqual(n,len(d['rows']))
            for case,row in zip(d['cases'],d['rows'],strict=True):
                self.assertEqual(case,row['case'])
                t = row['trace']
                tx = row['results'][case['source']]
                self.assertEqual((tx['mss_start'],tx['mss_end']),(1448,1448))
                self.assertEqual(t['unique_B'],case['count']*case['writes']*case['size'])
                total = lambda h: sum(int(k)*v for k,v in h.items())
                self.assertEqual(total(t['payload_hist']),t['unique_B']+tx['retrans_B'])
                self.assertEqual(total(t['repeated_hist']),tx['retrans_B'])
                self.assertEqual(sum(t['payload_hist'].values()),t['data_frames'])
                self.assertEqual(row['link']['dropped_frames'],int(case.get('mode')=='loss'))

    def test_fault_discrimination(self):
        events = []
        for r in load('condition01')['rows']:
            c = r['case']
            tx,rx = [r['results'][s] for s in (c['source'],1-c['source'])]
            self.assertEqual(rx['rx_missed'],0)
            if c['mode']=='native':
                self.assertEqual(tx['retrans'],0)
            if c['mode']=='loss':
                self.assertEqual((tx['retrans'],tx['dsack_dups']), (1,0))
            if c['mode']=='hold' and tx['retrans']:
                e, = r['trace']['overlap_sample']
                self.assertTrue(e['already_acked'])
                self.assertEqual(e['end'],r['link']['held_from_B'])
                self.assertEqual(e['end'],4*c['size'])
                self.assertEqual((tx['global_loss_probes'],tx['dsack_dups'],r['trace']['dsack_packets']), (1,1,1))
                events.append(tx['retrans_B'])
        self.assertEqual(sorted(events),[16,376,376,1384,1448,1448,1448])

    def test_smb(self):
        with tempfile.TemporaryDirectory() as work:
            for mtu in ('1488','1500'):
                folder = Path(work)
                (folder/'result.json').write_bytes((ROOT/('smb'+mtu+'.json')).read_bytes())
                raw = gzip.decompress((ROOT/('frames'+mtu+'.json.gz')).read_bytes())
                (folder/'geometry.json').write_bytes(raw)
                verify_window.verify(folder,Path(verify_window.__file__).with_name('probe_window.py'))
                if mtu=='1488':
                    rows=[r for r in load('smb1488')['reads'] if r['request_B']==122944]
                    self.assertEqual([r['tcp_payload_B'] for r in rows], [[1448]*45+[375]+[1448]*39+[1073]]*2)

    def test_c2_distribution(self):
        self.assertEqual(load('c2')['rx_completion_ns'],link.simulated())
        c2, = [r for r in load('screen01')['rows'] if r['case'].get('mode')=='c2']
        self.assertEqual(c2['link']['simulated_samples'],184)

    def test_census(self):
        d = reduce_all()
        self.assertEqual(d['population']['smb-122880']['short_64'],18)
        self.assertEqual(d['population']['smb-122880']['other'],0)
        self.assertEqual(d['population']['smb-8388608']['other'],1)
        self.assertFalse(d['prospective']['122944']['partial'])
