# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-validation local observations only. No wire time or peer clock."""
from pathlib import Path
import sys

from ..f25.clock import decode_v2
from ..f5_84.freeze import pack
from .capture import manual_rx
from .reduce85 import load, require, read, SEAL


def boundaries(events, dose, block):
    """Match exact block endings to cumulative ACKs in a contiguous stream.

    Reject gaps and partial overlaps rather than infer an unobserved event.
    Repeated whole segments must never move the first-arrival timestamp.
    """
    require(dose > 0 and block > 0 and dose % block == 0, 'block geometry')
    received = acknowledged = last_ns = 0
    seen, tails, repeats, delays = {}, {}, [], []
    for e in events:
        now = e['ns']
        require(now >= last_ns, 'local time order')
        last_ns = now
        if e['kind'] == 'rx' and e['payload_B']:
            first, size = e['seq'], e['payload_B']
            end = first + size
            if (first, size) in seen:
                t, poll = seen[first, size]
                repeats.append(dict(end_B=end, length_B=size, elapsed_ns=now-t,
                                    other_poll=poll != e['begin_id'],
                                    covered_before_repeat=acknowledged >= end))
                continue
            require(first == received and end <= dose and
                    first // block == (end-1) // block, 'gap, overlap or crossed boundary')
            seen[first, size] = now, e['begin_id']
            received = end
            if end % block == 0:
                tails[end] = now
        elif e['kind'] == 'tx':
            ack = e['ack']
            require(not e['payload_B'] and acknowledged <= ack <= received, 'local ACK')
            if ack // block > acknowledged // block:
                require(ack % block == 0 and ack == (len(delays)+1)*block, 'no exact ACK')
                delays.append(now-tails[ack])
            acknowledged = ack
    require(acknowledged == received == dose and len(delays)*block == dose, 'open stream')
    ordered = sorted(delays)
    return dict(block_B=block, first_tail_to_ack_ns=delays,
                maximum_at_block_1based=delays.index(ordered[-1])+1,
                nearest_rank_ns={str(p): ordered[(len(delays)*p+99)//100-1]
                                 for p in (50, 95, 99, 100)}, repeats=repeats)


def derive(root):
    close, origins, _ = load(root)
    w = close['windows'][6]
    require((w['index'],w['case'],w['phase'],w['status']) ==
            (7,'rx-single','t0-f25','complete'), 'mixed case')
    alias, manifest, _ = origins[w['id']]
    require(alias == w['alias'], 'origin')
    def part(name):
        key = w['id']+'/capture/'+name
        return read(root/alias/key, manifest[key])
    page, raw = part('events.txt'), part('bank2.bin')
    proof = manual_rx(page,raw)
    events = decode_v2.decode(raw, proof['metadata'])['events']
    result = boundaries(events, 32 << 20, 65536)
    require(sum(e['length_B'] for e in result['repeats']) ==
            proof['coverage']['repeated_B'], 'repeated dose')
    return dict(schema='eth06-local-ack-85-v1', source_sha256=SEAL, index=7,
                stream_sha256=proof['stream_sha256'], fit_allowed=False,
                clock='NAS monotonic, driver RX before GRO to driver TX entry. No peer or wire time.',
                **result)


if __name__ == '__main__':
    with Path(sys.argv[2]).open('xb') as f:
        f.write(pack(derive(Path(sys.argv[1]))))
