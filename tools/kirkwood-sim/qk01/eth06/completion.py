# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed-offer TX timing sensitivity on QK-01's existing GE0 calendar.

An added cost is paid once per descriptor either at submission (task) or
reclamation (NAPI). No additional CPU charge is made for DMA elapsed time.
Multiple producers share one port, queue and CPU. No congestion control.
"""
from collections import Counter
from dataclasses import replace
from functools import partial
from types import SimpleNamespace

from . import ports as p, segmentation as seg


def work_key(tx, rx, refill):
    return '+'.join(k for k, count in zip(('tx', 'rx', 'refill'), (tx, rx, refill))
                    if count) or 'empty'


def run(rate, offset_ns, limit, stage, price_ns, horizon=125_000_000):
    """Second periodic producer at offset_ns, None for a single producer."""
    p.require(type(rate) is int and rate in (2, 4, 8) and type(limit) is int
              and limit in (1, 8, 32), 'offer')
    period = seg.BURST * p.SECOND // (rate * p.MIB)
    p.require(type(horizon) is int and 0 < horizon <= p.SECOND and not horizon % period,
              'whole periods')
    p.require(offset_ns is None or type(offset_ns) is int and 0 <= offset_ns < period,
              'phase')
    p.require(stage in ('submit', 'reclaim') and type(price_ns) is int
              and 0 <= price_ns <= 4000, 'synthetic cost')
    profile = replace(seg.BASE, skb_segments=limit,
                      submit_ns_desc=seg.BASE.submit_ns_desc +
                      (price_ns if stage == 'submit' else 0))
    clock = p.Timeline()
    clock.memory = p.Memory(clock, profile.bus_MiB_s)
    clock.storage = SimpleNamespace(queues=(), media_active=0)
    bank = p._Bank(clock, profile)
    offsets = (0,) if offset_ns is None else (0, offset_ns)
    port = p._Port(bank, 'GE0', 'tx', rate * len(offsets), profile)
    if stage == 'reclaim':
        port.cost['tx_desc'] += price_ns
    for start in range(0, horizon, period):
        for delay in offsets:
            clock.at(start + delay, 'release', partial(port.offer, seg.BURST))
    clock.snapshot = lambda: dict(GE0=port.snapshot_port())
    clock.pending_detail = clock.snapshot
    clock.run(horizon)
    observed = clock.pending_at_end['GE0']
    end = port.result(observed)['drained']
    wall, bus = clock.snapshot_times(), clock.memory.summary()
    p.require(not (bank.active or bank.pending or bank.busy or bank.raw or bank.visible
                   or clock.now != horizon or end['rx_drops'] or end['stops'])
              and end['tx_peak_desc'] < seg.STOP and end['delivered_B'] ==
              observed['delivered_B'] == seg.BURST * (horizon // period) * len(offsets),
              'outside screening domain')
    p.require(bus['busy_ns'] == wall['dma_ns'] and bus['bytes'] ==
              end['tx_mac_B'] + end['rx_mac_B'] - 4 * (end['tx_frames'] + end['rx_frames']),
              'DMA ledger')
    ctx = wall['cpu_by_context_ns']
    slots = port.decisions
    joint = Counter(work_key(d['delta']['tx'], d['delta']['rx'], d['delta']['attempts'])
                    for d in slots)
    p.require(sum(joint.values()) == end['polls']
              and sum(d['cpu_ns'] for d in slots) == ctx['napi']
              and sum(d['delta']['tx'] for d in slots) == end['tx_desc']
              and sum(d['delta']['rx'] for d in slots) == end['rx_desc']
              and ctx['irq'] + ctx['task'] + ctx['napi'] == wall['cpu_busy_ns'],
              'non-exclusive CPU or work ledger')
    return dict(payload_B=end['delivered_B'], frames=end['tx_frames'],
                descriptors=end['tx_desc'], interrupt_requests=end['tx_skb'],
                peak=end['tx_peak_desc'], irq=end['irq'], polls=end['polls'],
                reclaim_calls=sum(d['delta']['tx_calls'] for d in slots),
                joint=joint, charge_ns=price_ns*end['tx_desc'],
                task_ns=ctx['task'], napi_ns=ctx['napi'], irq_ns=ctx['irq'],
                busy_ns=wall['cpu_busy_ns'], dma_ns=wall['dma_ns'],
                overlap_ns=wall['cpu_dma_overlap_ns'], p95_data_ns=end['data_p95_ns'],
                p95_poll_ns=end['poll_p95_ns'])


def contrast(rate, offset_ns, limit, price_ns):
    a,b = (run(rate, offset_ns, limit, stage, price_ns)
           for stage in ('submit', 'reclaim'))
    keys = ('payload_B', 'frames', 'descriptors', 'charge_ns', 'interrupt_requests')
    p.require(all(a[k] == b[k] for k in keys) and a['task_ns'] - b['task_ns'] ==
              a['charge_ns'], 'unequal work')
    changes = {k:b[k]-a[k] for k in ('irq','polls','peak','reclaim_calls',
                                     'busy_ns','p95_data_ns','p95_poll_ns','overlap_ns')}
    return dict(rate_MiB_s=rate, offset_ns=offset_ns, limit=limit, price_ns=price_ns,
                paired={k:a[k] for k in keys}, reclaim_minus_submit=changes)


def screen():
    # 2 MiB/s per source. Aligned, displaced by the RX coalescing setting,
    # and evenly staggered releases. The last equals 1 x 4 MiB/s by construction.
    offers = ((2,None), (4,None), (8,None), (2,0), (2,250_000), (2,15_625_000))
    return dict(schema='eth06-stage-v1', fit_allowed=False, source='sensitivity',
                horizon_ns=125_000_000, profile=seg.configuration(),
                baseline=[dict(rate_MiB_s=r, offset_ns=o, limit=n,
                               result=run(r,o,n,'submit',0))
                          for r,o in offers for n in (1,8,32)],
                pairs=[contrast(r,o,n,t) for r,o in offers
                       for n in (1,8,32) for t in (250,1000,4000)])


if __name__ == '__main__':
    print(p.canonical(screen()).decode())
