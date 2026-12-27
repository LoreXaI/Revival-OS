# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic monotone-counter bounds only, never a replacement for F5."""
import json
from pathlib import Path
import sys

from . import gro
from .f6_ack import ROOT, PINS
from .t0_85.ack85 import load, read, require, pack, SEAL


def ends(text):
    lines = [line for line in text.splitlines() if line.startswith(('Ip:', 'IpExt:'))]
    require([line.partition(' ')[0] for line in lines] == ['Ip:']*2+['IpExt:']*2+['Ip:']*2,
            'SNMP sandwich')
    require(lines[0].split() == lines[4].split(), 'SNMP column drift')
    # Use the same IpExt table for both ends. These are inequalities on
    # InReceives during the read, not two coherent SNMP/IpExt snapshots.
    return [gro.snapshot('\n'.join(lines[i:i+2]+lines[2:4])) for i in (0,4)]


def bounds(before, after, data):
    a,b = ends(before)
    c,d = ends(after)
    for k in a:
        require(a[k] <= b[k] <= c[k] <= d[k] < 2**64, 'counter reversal')
    require(all(a[k] == d[k] for k in gro.ERRORS), 'error or reassembly')
    ecn = {k:c[k]-b[k] for k in gro.ECN}
    total = sum(ecn.values())
    low, high = c['InReceives']-b['InReceives'], d['InReceives']-a['InReceives']
    require(0 < low <= high <= total and 0 < data <= total, 'counter bounds')
    return dict(ecn=ecn, weighted=total, tcp_data_segments=data, excess=total-data,
                denominator_min=low, denominator_max=high, low=total/high, high=total/low,
                flow_gro=None)


def derive(root):
    close, origins, _ = load(root)
    name = 't0-85-v1/observed.json'
    obs = json.loads(read(ROOT/name, PINS[name]))['windows']
    out = []
    for w, row in zip(close['windows'], obs, strict=True):
        if 'proxy' not in row:
            continue
        require(w['status']=='complete' and w['index']==row['index']
                and row['ipv4_missing'] and row['proxy']['segments_per_ipv4_skb'] is None, 'scope')
        alias, manifest, _ = origins[w['id']]
        keys = [w['id']+'/'+edge+'.ipv4-namespace.raw' for edge in ('before','after')]
        texts = [read(root/alias/key, manifest[key]).decode('ascii') for key in keys]
        out.append(dict(index=w['index'], pins=[manifest[k] for k in keys],
                        **bounds(*texts, row['proxy']['tcp_data_segments'])))
    require(len(out)==8, 'RX denominator coverage')
    return dict(schema='eth06-f6-envelope-v1', parent_sha256=SEAL, rows=out,
                scope='Post-hoc init_net. Assume coherent monotone counters inside the two SNMP reads. '
                      'Control included. Not a flow ratio, confidence interval or F5 observation.',
                fit_allowed=False, post_hoc=True)


if __name__ == '__main__':
    sys.stdout.buffer.write(pack(derive(Path(sys.argv[1]))))
