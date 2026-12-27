# SPDX-License-Identifier: GPL-3.0-or-later
"""Derived diagnostics, deliberately separate from the locked scoring code."""
from collections import Counter
import json
from pathlib import Path
import sys

from ..f25.clock import decode_v2
from ..f5_84.freeze import pack
from .reduce85 import load, require, read, SEAL, MOTHER

REVIEW = '6127652626aa9b1be0051e677461ea1dc16ead52c3ac6243ea338142d4a928ea'


def detail(meta, raw):
    events = decode_v2.decode(raw,meta)['events']
    polls = {e['id']:e for e in events if e['kind']=='poll_begin'}
    ends = [e for e in events if e['kind']=='poll_end']
    rx = [e for e in events if e['kind']=='rx' and e['payload_B']]
    require(len(polls)==len(ends) and all(e['begin_id'] in polls for e in ends), 'open poll')
    sizes = Counter(e['payload_B'] for e in rx)
    per_poll = Counter(e['begin_id'] for e in rx)
    durations = sorted(e['ns']-polls[e['begin_id']]['ns'] for e in ends)
    require(set(per_poll) <= set(polls) and all(per_poll[e['begin_id']]<=e['work_done']
            for e in ends), 'RX accounting')
    def pct(p):
        return durations[(len(durations)*p+99)//100-1]
    return dict(polls=len(polls), polls_with_target_data=len(per_poll),
                rx_data_packets_by_size_B=dict(sizes),
                target_packets_per_poll=dict(Counter(per_poll[i] for i in polls)),
                work_done_histogram=dict(Counter(e['work_done'] for e in ends)),
                budget_histogram=dict(Counter(e['budget'] for e in polls.values())),
                at_budget=sum(e['work_done']==polls[e['begin_id']]['budget'] for e in ends),
                poll_elapsed_ns=dict(median=pct(50), p95=pct(95), p99=pct(99), maximum=durations[-1]),
                clock='H3 elapsed inside marked poll, includes other traffic and instrumentation',
                distribution='nearest rank', gro_aggregation=None)


def report(root, private):
    close, _, _ = load(root)
    review = json.loads(read(private/'review-private.json',REVIEW))
    session, = review['sessions']
    require(session['receipt_sha256']==SEAL and session['parent']==MOTHER and
            review['fit_allowed'] is False and review['promotion'] is False, 'score binding')
    public = {k:v for k,v in review.items() if k not in ('sessions','seen')}
    public['sessions'] = [{k:v for k,v in session.items() if k!='boot_sha256'}]
    public['schema'] = 'eth06-85-score-anonymous-v1'
    w = close['windows'][6]
    require(w['case']=='rx-single' and w['phase']=='t0-f25' and w['status']=='complete','mixed')
    path = root/w['alias']/w['id']/'capture'
    meta, = decode_v2.headers((path/'events.txt').read_bytes())
    summary = detail(meta,(path/'bank2.bin').read_bytes())
    return public, summary


if __name__ == '__main__':
    score, poll = report(Path(sys.argv[1]),Path(sys.argv[2]))
    for name,obj in [('score',score),('poll',poll)]:
        with (Path(sys.argv[2])/(name+'.json')).open('xb') as f:
            f.write(pack(obj))
