# SPDX-License-Identifier: GPL-3.0-or-later
"""Check archived F6 joins independently of the synthetic study or live guests."""
from collections import Counter
import json

from .f6_guest_check import check, PIN
from .f6 import ROOT, VERSION
from .sustained import require
from .t0_85.reduce85 import SEAL


def verify(folder):
    from . import f6_native_check, f6_batches
    f6_native_check.check((folder/'native.json').read_bytes())
    require(f6_batches.join(folder) == json.loads((folder/'batches.json').read_bytes()), 'batch replay')

    def get(name):
        return json.loads((folder/(name+'.json')).read_bytes())

    raw, polls, env = map(get, ('ack-counters', 'block189', 'envelope'))
    require(raw['source_sha256'] == polls['parent_sha256'] == env['parent_sha256'] == SEAL,
            'turn mismatch')
    rows = {r['index']:r for r in raw['windows'] if r['status']=='complete'}
    history = get('history')['per_window_85']
    require(len(rows) == len(history) == 14, 'coverage')
    rx, tx = Counter(), Counter()
    for item in history:
        w = rows[item['name']]
        peer = w['sender']
        global_ = w['global_delta'][peer]
        n = item['retrans']
        require(sum(f[peer]['delta']['total_retrans'] for f in w['flows']) ==
                global_['RetransSegs'] == n and not item['rto'], 'TCP counts')
        if item['direction'] == 'rx':
            d = w['nas_tcp_ext']['delta']
            require(d['DelayedACKLost'] == d['TCPDSACKOldSent'] == n ==
                    global_['TCPLossProbes'] == item['dsack'] and
                    d['DelayedACKLocked'] == d['TCPDSACKOfoSent'] == 0 and
                    item['matches_tail_only'], 'RX signature')
            rx.update(d)
        else:
            require(w['nas_tcp_ext']['delta'] is None, 'missing field silently inferred')
            tx.update(global_)
    require(rx['DelayedACKs']==194 and tx['TCPFastRetrans']==264 and
            tx['TCPLossProbes']==7, 'namespace sums')
    require([r['index'] for r in env['rows']] == [5,6,7,9,10,11,12,13] and
            all(r['flow_gro'] is None and r['low'] < r['high'] for r in env['rows']),
            'GRO scope')
    f = rows[7]['flows'][0]
    require(polls['driver_tx'] == f['nas']['delta']['segs_out'] ==
            f['pc']['delta']['segs_in'] == 1004 and polls['repeat_poll_blocks']==[189],
            'ACK coverage')
    require(polls['sample']['advance_B'] == 41*1448+376 and
            polls['contexts'] == dict(original_poll=3,other_poll=1,outside=508),
            'ACK context')
    check((folder/'guest.json').read_bytes())
    require(get('guest-history')['series'][-1]['json_sha256']==PIN, 'guest series')
    cases = get('guest')['rows']
    x,y = cases[2], cases[8]
    require(x['counters']==y['counters'] and x['covering_acks'][0]['exact_tail_dsack']
            and not y['covering_acks'][0]['exact_tail_dsack']
            and y['covering_acks'][0]['ns'] < y['injected_ns'], 'counter ambiguity')


if __name__ == '__main__':
    verify(ROOT/VERSION)
    print('F6: archived observations and guest cases consistent')
