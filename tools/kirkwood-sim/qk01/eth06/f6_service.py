# SPDX-License-Identifier: GPL-3.0-or-later
"""F6 development-only SMB and TX counterfactuals. No fitted timing."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from statistics import median

from .f5_84 import services
from .sustained import MIB, NS, require, review84
from . import txcost, segmentation

ROOT = Path(__file__).resolve().parents[4] / 'wiki/docs/testing/evidence/eth06'
INPUTS = {k: services.SOURCES[k] for k in (
    'turn83-v1/limits', 'turn83-v1/qd83', 'turn84-v1/qd84', 'stock-h3-v1/results')}
PATCH = {1024:'fc98e1ea6fbe5a4a2c9a13636c1686ef55bb4f2f6054461c1fbe3f233de71dae',
         256:'eb8dcff07b14e9298cb2aa9e176cfecdf8b4f21b162f752bce824ffda4ca7af8'}
CAPS = (256, 512, 832, 960, 1024, 1792, 1920, 2048, 4096, 8192)


def read(name):
    data = (ROOT / (name+'.json')).read_bytes()
    require(sha256(data).hexdigest() == INPUTS[name], 'development input')
    return json.loads(data)


def replay():
    for k, expected in PATCH.items():
        data = (ROOT/'turn84-v1'/f'read-{k}.patch').read_bytes()
        require(sha256(data).hexdigest() == expected and
                f'+    smb2 max read = {1024*k}\n'.encode() in data, 'cap delta')
    arms = [read(k) for k in INPUTS]
    checked = services._guest(*arms[:3])
    # Serial service floor from GET start to last receive callback in offset
    # order. A hole cannot be delivered until all earlier offsets are ready.
    # This measures reordering, not when the peer or NIC sent the data.
    summaries = []
    for group in arms[1:3]:
        for case in group['results']:
            mark = delay = holes = 0
            for submit, recv, sink in case['rows']:
                require(0 < submit <= recv <= sink <= case['duration_ns'], 'timestamps')
                if recv < mark:
                    holes += 1
                    delay = max(delay, mark-recv)
                mark = max(mark, recv)
                require(mark <= sink, 'out of order destination')
            summaries.append(dict(id=case['id'], held_reads=holes,
                                  max_predecessor_wait_ns=delay))
    return dict(guest=checked, callback_order=summaries, stock=services._stock(arms[3]))


def delivery(size, cap, rate, group, per_read_us, stall_us):
    """Ideal serial stream, ordered publications, one optional service blackout.

    Place the blackout immediately before the first full delivery to expose
    the long initial gap. Never use T0 lags as a transfer-time coefficient.
    """
    require(all(type(v) is int and v > 0 for v in (size,cap,rate,group))
            and all(type(v) is int and v >= 0 for v in (per_read_us,stall_us)), 'scenario')
    width = group*cap
    ends = list(range(0,size,width)) + [size]
    times = [0] + [(n*NS+rate-1)//rate + ((n+cap-1)//cap*per_read_us+stall_us)*1000
                   for n in ends[1:]]
    gaps = sorted(b-a for a,b in zip(times,times[1:]))
    return dict(duration_ns=times[-1], events=len(gaps),
                max_gap_ns=gaps[-1], p99_gap_ns=gaps[(99*len(gaps)-1)//100],
                **review84.windows(times,ends,times[-1]))


def smb():
    out = []
    for cap in CAPS:
        for size in (49,4097):
            geometry = services.geometry(size*MIB,cap*1024)
            require(not geometry['outside_s1'], 'partial S1 coverage')
            for rate, group, per, stall in product((4,8,12,16), (1,2,4), (0,250,1000), (0,100000)):
                row = delivery(size*MIB,cap*1024,rate*MIB,group,per,stall)
                out.append(dict(cap_KiB=cap, size_MiB=size, rate_MiB_s=rate,
                                publish_reads=group, per_read_us=per, stall_us=stall, **row))
    return out


def mapping(write_B, mss, batch, span, first_B):
    """Split at skb, payload span and MSS boundaries, counting streaming maps.

    Optimistic alternative retains one mapping per immutable input span until
    its last descriptor. It must still provide all the original descriptors.
    Aligned spans, no short unaligned copies, retries, or partial failures.
    """
    require(0 < batch <= segmentation.MAX_TSO_SEGS and
            0 < first_B <= span and write_B > 0 and mss > 0, 'TSO geometry')
    maps = shared = frames = skbs = 0
    for start in range(0,write_B,batch*mss):
        length = min(batch*mss,write_B-start)
        # Each skb has its own first span. A final short skb may be non-TSO.
        data = set(range(first_B,length,span))
        cuts = set(range(mss,length,mss))
        require(len(data) <= segmentation.MAX_SKB_FRAGS, 'skb fragment limit')
        skbs += 1
        frames += len(cuts)+1
        shared += len(data)+1
        maps += len(data | cuts)+1
    counts = txcost.layout('driver',frames,maps-frames)
    require(counts['map_single'] == maps and maps >= shared, 'map conservation')
    return dict(write_B=write_B,mss=mss,batch=batch,span_B=span,first_B=first_B,
                skbs=skbs,frames=frames,old_maps=maps,optimistic_maps=shared,
                avoided=maps-shared,descriptors=counts['descriptors'],
                descriptors_saved=0, price_ns=None)


def run():
    replayed = replay()
    rows = smb()
    tx = [mapping(65536,1448,batch,span,first)
          for batch,span in product((8,16,32,46),(2048,4096,8192))
          for first in (128,1448,span) if (batch*1448-first+span-1)//span <= segmentation.MAX_SKB_FRAGS]
    summary = []
    for cap in CAPS:
        for size in (49,4097):
            shape = services.geometry(size*MIB,cap*1024)
            cells = [r for r in rows if r['cap_KiB']==cap and r['size_MiB']==size]
            summary.append(dict(cap_KiB=cap,size_MiB=size,reads=shape['reads'],
                 calls_stock=shape['stock_calls'],calls_reuse=shape['message_calls'],
                 cells=len(cells), below_500ms=sum(r['max_gap_ns'] < NS//2 for r in cells),
                 median_max_gap_ns=median(r['max_gap_ns'] for r in cells),
                 worst_gap_ns=max(r['max_gap_ns'] for r in cells)))
    return dict(schema='eth06-f6-service-v1', inputs=INPUTS, patches=PATCH, fit_allowed=False,
                promotion=False, evidence=replayed, synthetic_cells=len(rows), grid=summary,
                rates_MiB_s=[4,8,12,16], group_reads=[1,2,4],
                per_read_us=[0,250,1000], initial_stall_us=[0,100000],
                ordered_example=[r for r in rows if r['size_MiB']==49 and r['rate_MiB_s']==12
                                 and not r['per_read_us'] and not r['stall_us']],
                tx_sensitivity=tx)
