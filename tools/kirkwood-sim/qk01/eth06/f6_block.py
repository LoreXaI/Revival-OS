# SPDX-License-Identifier: GPL-3.0-or-later
"""Private read-only replay of T0 #7. Export relative times without the tuple."""
from collections import Counter
import json
from pathlib import Path
import sys

from .f6_ack import ROOT, PINS
from .t0_85.ack85 import boundaries, manual_rx, decode_v2, load, read, require, pack, SEAL


def classify(events, block, dose):
    base = boundaries(events, dose, block)
    active = None
    tails, rows = {}, []
    high = ack_count = 0
    for e in events:
        k = e['kind']
        if k == 'poll_begin':
            require(active is None, 'nested poll')
            active = e['id']
        elif k == 'poll_end':
            require(active is not None and e['begin_id'] == active, 'unknown poll')
            active = None
        elif k == 'rx' and e['payload_B'] and e['end'] % block == 0:
            require(active is not None and active == e['begin_id'], 'RX poll')
            tails.setdefault(e['end'], []).append(e)
        elif k == 'tx':
            ack_count += 1
            if high < e['ack'] and e['ack'] % block == 0:
                t = tails[e['ack']]
                kind = ('outside' if active is None else 'original_poll'
                        if active == t[0]['begin_id'] else 'other_poll')
                rows.append(dict(block=e['ack']//block, advance_B=e['ack']-high,
                                 lag_ns=e['ns']-t[0]['ns'], context=kind,
                                 in_repeat_poll=any(active == u['begin_id'] for u in t[1:])))
            high = e['ack']
    require(active is None and [r['lag_ns'] for r in rows] == base['first_tail_to_ack_ns'],
            'incomplete stream')
    return rows, ack_count


def derive(root):
    close, origins, _ = load(root)
    w = close['windows'][6]
    require((w['index'], w['case'], w['phase'], w['status']) ==
            (7, 'rx-single', 't0-f25', 'complete'), 'window')
    alias, manifest, _ = origins[w['id']]

    def part(name):
        key = w['id']+'/capture/'+name
        return read(root/alias/key, manifest[key])

    raw = part('bank2.bin')
    proof = manual_rx(part('events.txt'), raw)
    stream = decode_v2.decode(raw, proof['metadata'])['events']
    rows, ack_count = classify(stream, 65536, 32 << 20)
    old = 't0-85-v1/ack.json'
    known = json.loads(read(ROOT/old, PINS[old]))
    require(known['stream_sha256'] == proof['stream_sha256'] and
            [r['lag_ns'] for r in rows] == known['first_tail_to_ack_ns'], 'trace drift')
    end = 189*65536
    first, repeat = [e for e in stream if e['kind']=='rx' and e['end']==end]
    ack = next(e for e in stream if e['kind']=='tx' and e['ack'] >= end)
    prev = next(e for e in reversed(stream[:ack['id']]) if e['kind']=='tx')
    require(first['seq'] == repeat['seq'] == end - 376 and
            first['flags'] == repeat['flags'] == 24 and ack['ack'] == end, 'tail')
    timeline = []
    for e in stream[prev['id']:]:
        if e['kind'] != 'rx' or e['end'] == end:
            timeline.append(dict(kind=e['kind'], offset_ns=e['ns']-first['ns'],
                                 poll_relative=e['poll_id']-first['poll_id'],
                                 ack_relative_B=e['ack']-end if e['kind']=='tx' else None,
                                 length_B=e.get('payload_B'), flags=e.get('flags')))
        if e['kind']=='poll_end' and e['id']>ack['id']:
            break
    return dict(schema='eth06-f6-tail-v1', parent_sha256=SEAL, stream=known['stream_sha256'],
                post_hoc=True, fit_allowed=False, window=7, covering_acks=len(rows),
                driver_tx=ack_count, contexts=dict(Counter(r['context'] for r in rows)),
                repeat_poll_blocks=[r['block'] for r in rows if r['in_repeat_poll']],
                ack_advance_B={str(k):v for k,v in Counter(r['advance_B'] for r in rows).items()},
                sample=rows[188], timeline=timeline,
                other_max_lag_ns=max(r['lag_ns'] for r in rows if r['block'] != 189),
                scope='One NAS clock. Timeline from previous ACK. RX rows only for the two tails. '
                      'Temporal containment in poll, no kernel stack trace, SACK option or sender timer.')


if __name__ == '__main__':
    sys.stdout.buffer.write(pack(derive(Path(sys.argv[1]))))
