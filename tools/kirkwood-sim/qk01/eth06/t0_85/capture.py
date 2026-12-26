# SPDX-License-Identifier: GPL-3.0-or-later
"""Read frozen banks without touching any device or opening the forecast."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import sys

from ..sequence import _insert
from ..f25.clock import decode_v2
from ..f25.sim.decoder import poll_decode
from ..f25.clock.decode import require

# Field order from t0/decode_h3.py. Keep the two original decoders pinned.
FIELDS = {
    'tx': 'xmit busy drop linear tso segments small descriptors map_tso_fail map_head_fail map_frag_fail stops wakes peak',
    'poll': 'polls zero repoll complete denied tx_desc rx_desc refill_ok refill_fail rx_alloc_fail rx_map_fail kicks',
    'dma': 'map_tso_ok map_head_ok map_frag_ok rx_map_ok unmap_single unmap_page unmap_rx coherent_reclaim linear_ok wake_locks reclaim_locks forced',
    'ie': 'ie_head ie_frag ie_tso ie_normal ie_forced ie_missing_skb reclaim_owned reclaim_empty',
}


def classic(page, raw, ifindex):
    """Project poll0 into v4 units, keeping source unattested until external review."""
    b = poll_decode.capture(page.decode('ascii'), raw, 256, False)
    require(b['bank'] == 0 and type(ifindex) is int and b['ifindex'] == ifindex
            and b['stride'] == 97 and b['seen'] and not b['lost'], 'GE0 poll coverage')
    h = b['metadata']
    totals = {k: v for key, names in FIELDS.items()
              for k, v in zip(names.split(), h[key], strict=True)}
    require(not any(totals[k] for k in ('drop', 'forced', 'map_head_fail',
                'map_frag_fail', 'map_tso_fail', 'refill_fail')), 'driver anomaly')
    return dict(schema='t0-h3-v4', source=b['source'], bank=0, ifindex=ifindex,
                stride=97, seen=b['seen'], selected=b['saved'], saved=b['saved'],
                skipped=b['skipped'], lost=0, irq_entries=h['t0-h3-v4'][-1],
                totals=totals, sample_reasons=dict(Counter(p['reason'] for p in b['polls'])),
                page_sha256=b['page_sha256'], stream_sha256=b['stream_sha256'],
                fit_allowed=False)


def rx_coverage(events, dose):
    """Union relative to first data/ACK anchor. Count duplicate bytes only once."""
    require(type(dose) is int and 0 < dose < 2**31, 'ambiguous sequence space')
    # A missing initial interval or initial reordering before the first
    # observed sequence cannot be repaired without an external anchor.
    intervals = []
    packets = repeated = 0
    acknowledged = False
    for e in events:
        if e['kind'] == 'rx' and e['payload_B']:
            start = e['seq']
            end = start + e['payload_B']
            require(end <= dose, 'RX outside anchored dose')
            repeated += _insert(intervals, start, end)
            packets += 1
        elif e['kind'] == 'tx':
            require(not e['payload_B'] and e['ack'] <= dose, 'unexpected TX')
            if e['ack']:
                require(intervals and intervals[0][0] == 0 and
                        intervals[0][1] >= e['ack'], 'ACK before covered data')
            acknowledged |= e['ack'] == dose
    require(acknowledged, 'missing final ACK')
    return dict(unique_B=dose, repeated_B=repeated, rx_data_packets=packets)


def manual_rx(page, raw, dose=32 << 20):
    banks = decode_v2.headers(page)
    m = banks[0]
    require(len(banks) == 1 and m['capacity'] == 262144 and not any(
        m[k] for k in ('circular', 'lost', 'stop_on_retransmit', 'unanchored')),
        'manual GE0 bank')
    decoded = decode_v2.decode(raw, m)
    require(all((v == 0 if k in ("lost_before", "lost_after", "rx_without_begin") else v is None)
                for k, v in decoded['edges'].items()), 'open edge')
    events = decoded['events']
    return dict(source='unattested', fit_allowed=False, counts=dict(Counter(
        e['kind'] for e in events)), metadata=m, coverage=rx_coverage(events, dose),
        stream_sha256=decoded['sha256'], page_sha256=sha256(page).hexdigest())


def fixture(folder):
    """Only for the synthetic arm/exercise.h run. Never a physical receipt."""
    d = Path(folder)
    t = classic((d/'t0.txt').read_bytes(), (d/'poll.bin').read_bytes(), 2)
    f = manual_rx((d/'events.txt').read_bytes(), (d/'bank2.bin').read_bytes(), 8192*1448)
    require(t['seen'] == 8192 and t['saved'] == 85 and t['totals']['zero'] == 8192
            and f['counts'] == dict.fromkeys(('irq','rx','tx','poll_begin','poll_end'),8192)
            and not f['coverage']['repeated_B'], 'fixture shape')
    return dict(schema='eth06-arm926-cycle-v1', origin='synthetic', t0=t, f25=f,
                physical=False, fit_allowed=False, perturbation=None)


if __name__ == '__main__':
    print(json.dumps(fixture(sys.argv[1]), indent=2, sort_keys=True))
