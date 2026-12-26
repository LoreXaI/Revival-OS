# SPDX-License-Identifier: GPL-3.0-or-later
"""Map previously verified F1 rows and T0-v4 captures to the frozen units."""
from .. import gro, repeats
from .freeze import PROFILE


def sampling(polls):
    """Include the first poll. A poll skipped by design is not a dropped record."""
    repeats.count(polls)
    cfg = PROFILE['classic_bank']
    selected = len(range(cfg['first'], polls + 1, cfg['stride']))
    saved = min(selected, cfg['capacity'])
    return dict(selected=selected, skipped=polls-selected, saved=saved, lost=selected-saved)


def project(case, row, bank, ifindex, *, rx_flows=None, ipv4_edges=None):
    """Use output from decode_h3.capture, after external attestation by B.

    The caller checks clocks, matched flows, guards, admission, provenance,
    undisturbed edges and closure. An absent ratio stays missing.
    """
    gro.require(case in PROFILE['order'], 'case')
    side, layout = case.split('-')
    n = 1 if layout == 'single' else 2
    gro.require(row['direction'] == side.upper() and row['arm'] == ('C' if n == 1 else 'B'), 'F1 arm')
    r = repeats.window(row)
    gro.require(bank['schema'] == 't0-h3-v4' and bank['bank'] == 0 and
                bank['source'] == 'physical' and bank['ifindex'] == ifindex > 0 and
                bank['stride'] == PROFILE['classic_bank']['stride'], 'T0 binding')
    t = bank['totals']
    sample = sampling(t['polls'])
    gro.require(bank['seen'] == t['polls'] > 0 and sample['saved'] == bank['saved']
                and sample['lost'] == bank['lost'] == 0, 'T0 coverage')
    gro.require(not any(t[name] for name in (
        'forced','drop','map_head_fail','map_frag_fail','map_tso_fail','refill_fail')),
        'forced reclaim, drop or DMA failure')
    # TX descriptors produced differ from tx_desc (reclaimed in NAPI).
    values = dict(net_segments=r['data_segs_out']-r['total_retrans'],
                  busy_ms_mib=r['cpu_ns_per_MiB']/1e6, irq_mib=r['irq_per_MiB'],
                  polls=t['polls'], repoll=t['repoll'])
    if side == 'tx':
        gro.require(rx_flows is None and ipv4_edges is None, 'RX on TX')
        values.update(tx_skb=t['xmit']-t['busy']-t['drop'],
                      tx_desc=t['descriptors'], tso_segments=t['segments'])
    else:
        values.update(rx_desc=t['rx_desc'], tcp_per_processed=None, ipv4_ratio=None)
        if rx_flows is not None:
            gro.require(len(rx_flows) == n and all(f['port']=='ge0' for f in rx_flows),
                        'RX source')
            values['tcp_per_processed'] = gro.proxy(rx_flows)['data_per_processed']
        if ipv4_edges is not None:
            values['ipv4_ratio'] = gro.ipv4(*ipv4_edges)['segments_per_ipv4_skb']
    return dict(values=values, sampling=sample, tcp=r, t0_irq=bank['irq_entries'])
